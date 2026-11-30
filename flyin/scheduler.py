"""Pianificazione dei droni nello spazio-tempo (prioritized planning)."""

from __future__ import annotations

import heapq
from itertools import count

from models import Connessione, Drone, Grafo, Mossa, Zona
from pathfinder import CercaPercorsi

# Uno stato della ricerca: (nome della zona, turno).
Stato = tuple[str, int]


class ErrorePianificazione(Exception):
    """Errore sollevato quando i droni non possono raggiungere l'arrivo."""


class TabellaPrenotazioni:
    """Registra quante risorse sono già occupate in ogni turno.

    Attributes:
        uso_zone: (nome zona, turno) -> droni presenti a fine turno.
        uso_connessioni: (nome connessione, turno) -> droni che la usano.
    """

    def __init__(self) -> None:
        """Crea una tabella vuota."""
        self.uso_zone: dict[tuple[str, int], int] = {}
        self.uso_connessioni: dict[tuple[str, int], int] = {}

    def zona_libera(self, zona: Zona, turno: int) -> bool:
        """Indica se ``zona`` ha ancora posto a fine ``turno``.

        Args:
            zona: Zona da controllare.
            turno: Turno da controllare.

        Returns:
            True se un altro drone può starci (start ed end sempre).
        """
        if zona.illimitata:
            return True
        return self.uso_zone.get((zona.nome, turno), 0) < zona.capienza

    def connessione_libera(self, connessione: Connessione, turno: int) -> bool:
        """Indica se ``connessione`` può essere usata durante ``turno``.

        Args:
            connessione: Connessione da controllare.
            turno: Turno da controllare.

        Returns:
            True se c'è ancora capienza.
        """
        uso = self.uso_connessioni.get((connessione.nome, turno), 0)
        return uso < connessione.capienza

    def prenota_drone(self, drone: Drone) -> None:
        """Prenota tutte le zone e connessioni usate dal piano di un drone.

        Args:
            drone: Drone con il piano già assegnato.
        """
        posizione: Zona = drone.partenza
        for turno in range(1, drone.turno_arrivo + 1):
            mossa = drone.mossa_al_turno(turno)
            if mossa is not None:
                chiave_c = (mossa.connessione.nome, turno)
                self.uso_connessioni[chiave_c] = (
                    self.uso_connessioni.get(chiave_c, 0) + 1
                )
                if mossa.in_volo:
                    continue
                posizione = mossa.destinazione
            if not posizione.illimitata:
                chiave_z = (posizione.nome, turno)
                self.uso_zone[chiave_z] = self.uso_zone.get(chiave_z, 0) + 1


class Pianificatore:
    """Pianifica un drone alla volta con una ricerca A* nello spazio-tempo.

    Ogni drone cerca il percorso che arriva prima all'end rispettando le
    prenotazioni dei droni pianificati prima di lui; poi prenota tutto
    quello che usa. Così capienze, attese, percorsi multipli e conflitti
    vengono gestiti da un solo meccanismo.
    """

    def __init__(
        self, grafo: Grafo, cerca_percorsi: CercaPercorsi,
        penalizza_attese: bool = True,
    ) -> None:
        """Prepara il pianificatore.

        Args:
            grafo: Il grafo della mappa.
            cerca_percorsi: Distanze minime verso l'arrivo (euristica).
            penalizza_attese: Se True, a parità di turno di arrivo il
                drone preferisce aspettare nello start invece che dentro
                la rete, dove occuperebbe posti utili agli altri.
        """
        self._grafo: Grafo = grafo
        self._penalizza_attese: bool = penalizza_attese
        self._cerca_percorsi: CercaPercorsi = cerca_percorsi
        self._tabella: TabellaPrenotazioni = TabellaPrenotazioni()
        self.stati_esplorati: int = 0

    def pianifica(self) -> list[Drone]:
        """Calcola il piano di volo di tutti i droni.

        Returns:
            I droni, ognuno con le sue mosse.

        Raises:
            ErrorePianificazione: Se l'arrivo non è raggiungibile.
        """
        partenza = self._grafo.partenza
        if not self._cerca_percorsi.raggiungibile(partenza):
            raise ErrorePianificazione(
                f"end zone '{self._grafo.arrivo.nome}' is not reachable "
                f"from start zone '{partenza.nome}'"
            )
        self._tabella = TabellaPrenotazioni()
        self.stati_esplorati = 0
        minimo = self._cerca_percorsi.turni_minimi(partenza)
        droni: list[Drone] = []
        ultimo_arrivo = 0
        for identificativo in range(1, self._grafo.numero_droni + 1):
            drone = Drone(identificativo, partenza)
            # Dopo l'arrivo dell'ultimo drone già pianificato la rete è
            # vuota: entro questo limite un percorso esiste sempre.
            limite = ultimo_arrivo + minimo
            drone.imposta_mosse(self._cerca_percorso(partenza, limite))
            self._tabella.prenota_drone(drone)
            ultimo_arrivo = max(ultimo_arrivo, drone.turno_arrivo)
            droni.append(drone)
        return droni

    def _cerca_percorso(self, partenza: Zona, limite: int) -> list[Mossa]:
        """Ricerca A* del percorso più veloce per un singolo drone.

        Lo stato è (zona, turno). La chiave di priorità è
        (turno + turni rimanenti, -zone priority, -turno): prima il tempo
        di arrivo stimato, poi la preferenza per le zone prioritarie.

        Args:
            partenza: Zona di partenza del drone.
            limite: Turno massimo entro cui cercare.

        Returns:
            Le mosse del drone, ordinate per turno.
        """
        distanze = self._cerca_percorsi.distanze
        contatore = count()
        inizio: Stato = (partenza.nome, 0)
        coda: list[tuple[int, int, int, int, int, str, int]] = []
        # Costo secondario di ogni stato: (attese dentro la rete, -bonus
        # priority). Più piccolo è meglio, a parità di turno di arrivo.
        costi: dict[Stato, tuple[int, int]] = {}
        genitori: dict[Stato, tuple[Stato, list[Mossa]]] = {}
        visitati: set[Stato] = set()

        def inserisci(
            stato: Stato, padre: Stato | None, mosse: list[Mossa]
        ) -> None:
            """Aggiunge uno stato alla coda se migliora quelli già visti."""
            nome, turno = stato
            if stato in visitati:
                return
            stima = turno + distanze[nome][0]
            if stima > limite:
                return
            attese, bonus = costi[padre] if padre is not None else (0, 0)
            if mosse and mosse[-1].destinazione.e_prioritaria():
                bonus -= 1
            if padre is not None and not mosse and self._penalizza_attese:
                if not self._grafo.zone[nome].illimitata:
                    attese += 1
            nuovo = (attese, bonus)
            vecchio = costi.get(stato)
            if vecchio is not None and vecchio <= nuovo:
                return
            costi[stato] = nuovo
            if padre is not None:
                genitori[stato] = (padre, mosse)
            heapq.heappush(
                coda,
                (stima, attese, bonus + distanze[nome][1], -turno,
                 next(contatore), nome, turno),
            )

        inserisci(inizio, None, [])
        while coda:
            *_, nome, turno = heapq.heappop(coda)
            stato: Stato = (nome, turno)
            if stato in visitati:
                continue
            visitati.add(stato)
            self.stati_esplorati += 1
            zona = self._grafo.zone[nome]
            if zona.e_arrivo:
                return self._ricostruisci(stato, genitori)
            if turno >= limite:
                continue
            if self._tabella.zona_libera(zona, turno + 1):
                inserisci((nome, turno + 1), stato, [])
            for vicino, connessione in self._grafo.vicini(zona):
                if not vicino.accessibile() or vicino.nome not in distanze:
                    continue
                mosse = self._prova_spostamento(
                    zona, vicino, connessione, turno
                )
                if mosse is not None:
                    inserisci((vicino.nome, mosse[-1].turno), stato, mosse)
        raise ErrorePianificazione(
            "no valid schedule found within the turn limit"
        )

    def _prova_spostamento(
        self, origine: Zona, destinazione: Zona,
        connessione: Connessione, turno: int,
    ) -> list[Mossa] | None:
        """Verifica se un drone può partire da ``origine`` al turno dato.

        Per una zona di costo N il drone occupa la connessione nei turni
        da ``turno+1`` a ``turno+N`` e deve trovare posto nella
        destinazione al turno ``turno+N`` (non può aspettare in volo).

        Args:
            origine: Zona in cui si trova il drone.
            destinazione: Zona vicina in cui vuole entrare.
            connessione: Connessione tra le due zone.
            turno: Turno attuale (la mossa inizia al turno successivo).

        Returns:
            Le mosse dello spostamento, oppure None se non è possibile.
        """
        durata = destinazione.costo_ingresso()
        for passo in range(1, durata + 1):
            if not self._tabella.connessione_libera(
                connessione, turno + passo
            ):
                return None
        if not self._tabella.zona_libera(destinazione, turno + durata):
            return None
        return [
            Mossa(turno + passo, origine, destinazione, connessione,
                  passo, durata)
            for passo in range(1, durata + 1)
        ]

    @staticmethod
    def _ricostruisci(
        finale: Stato, genitori: dict[Stato, tuple[Stato, list[Mossa]]]
    ) -> list[Mossa]:
        """Ricostruisce la lista di mosse risalendo i genitori.

        Args:
            finale: Stato di arrivo.
            genitori: Mappa stato -> (stato precedente, mosse del passo).

        Returns:
            Le mosse ordinate per turno.
        """
        blocchi: list[list[Mossa]] = []
        stato = finale
        while stato in genitori:
            padre, mosse = genitori[stato]
            blocchi.append(mosse)
            stato = padre
        risultato: list[Mossa] = []
        for blocco in reversed(blocchi):
            risultato.extend(blocco)
        return risultato


class Ottimizzatore:
    """Prova più strategie di pianificazione e tiene la migliore.

    Mappe diverse possono richiedere strategie diverse: si confrontano i
    piani per numero di turni totali e, a parità, per somma dei turni di
    arrivo di tutti i droni.
    """

    STRATEGIE: tuple[bool, ...] = (True, False)

    def __init__(self, grafo: Grafo) -> None:
        """Prepara l'ottimizzatore.

        Args:
            grafo: Il grafo della mappa.
        """
        self._grafo: Grafo = grafo
        self._cerca_percorsi: CercaPercorsi = CercaPercorsi(grafo)

    def migliore_piano(self) -> list[Drone]:
        """Restituisce i droni pianificati con la strategia migliore.

        Returns:
            I droni con i loro piani.

        Raises:
            ErrorePianificazione: Se l'arrivo non è raggiungibile.
        """
        migliore: list[Drone] = []
        punteggio_migliore: tuple[int, int] | None = None
        for penalizza_attese in self.STRATEGIE:
            droni = Pianificatore(
                self._grafo, self._cerca_percorsi, penalizza_attese
            ).pianifica()
            arrivi = [drone.turno_arrivo for drone in droni]
            punteggio = (max(arrivi, default=0), sum(arrivi))
            if punteggio_migliore is None or punteggio < punteggio_migliore:
                migliore = droni
                punteggio_migliore = punteggio
        return migliore
