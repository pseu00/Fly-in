"""Simulazione turno per turno: applica i piani e verifica le regole."""

from __future__ import annotations

from dataclasses import dataclass, field

from models import Drone, Grafo, Mossa, Zona


class ErroreSimulazione(Exception):
    """Errore sollevato quando un turno viola una regola del soggetto."""


@dataclass
class Turno:
    """Tutto quello che succede in un turno della simulazione.

    Attributes:
        numero: Numero del turno (parte da 1).
        movimenti: Coppie (drone, mossa) dei droni che si muovono.
        occupazione: Droni presenti a fine turno nelle zone limitate.
        in_volo: Nomi dei droni ancora sulla connessione a fine turno.
        consegnati: Droni arrivati all'end fino a questo turno incluso.
    """

    numero: int
    movimenti: list[tuple[Drone, Mossa]] = field(default_factory=list)
    occupazione: dict[str, int] = field(default_factory=dict)
    in_volo: list[str] = field(default_factory=list)
    consegnati: int = 0

    def riga_output(self) -> str:
        """Riga nel formato richiesto: ``D1-zona D2-zona ...``.

        Returns:
            La riga di output del turno, senza colori.
        """
        return " ".join(
            f"{drone.nome}-{mossa.etichetta()}"
            for drone, mossa in self.movimenti
        )


@dataclass
class Statistiche:
    """Metriche secondarie della simulazione.

    Attributes:
        turni_totali: Numero di turni (il punteggio).
        numero_droni: Droni simulati.
        mosse_totali: Somma delle mosse di tutti i droni.
        costo_totale: Somma dei costi delle zone attraversate.
    """

    turni_totali: int
    numero_droni: int
    mosse_totali: int
    costo_totale: int
    turni_per_drone: list[int] = field(default_factory=list)

    @property
    def media_turni_per_drone(self) -> float:
        """float: Turno medio di arrivo dei droni."""
        if not self.turni_per_drone:
            return 0.0
        return sum(self.turni_per_drone) / len(self.turni_per_drone)

    @property
    def media_droni_per_turno(self) -> float:
        """float: Mosse medie per turno."""
        if self.turni_totali == 0:
            return 0.0
        return self.mosse_totali / self.turni_totali


class Simulazione:
    """Esegue i piani dei droni turno per turno controllando ogni regola.

    La simulazione non si fida del pianificatore: ricostruisce lo stato a
    ogni turno e solleva ``ErroreSimulazione`` alla prima violazione.
    """

    def __init__(self, grafo: Grafo, droni: list[Drone]) -> None:
        """Prepara la simulazione.

        Args:
            grafo: Il grafo della mappa.
            droni: I droni con i loro piani.
        """
        self._grafo: Grafo = grafo
        self._droni: list[Drone] = droni
        self.turni: list[Turno] = []

    def esegui(self) -> list[Turno]:
        """Simula tutti i turni fino alla consegna dell'ultimo drone.

        Returns:
            La lista dei turni simulati.

        Raises:
            ErroreSimulazione: Se un piano viola una regola.
        """
        posizioni: dict[int, Zona] = {
            drone.identificativo: drone.partenza for drone in self._droni
        }
        voli: dict[int, Mossa] = {}
        consegnati: set[int] = set()
        ultimo_turno = max(
            (drone.turno_arrivo for drone in self._droni), default=0
        )
        self.turni = []
        for numero in range(1, ultimo_turno + 1):
            turno = Turno(numero)
            uso_connessioni: dict[str, int] = {}
            for drone in self._droni:
                if drone.identificativo in consegnati:
                    continue
                mossa = drone.mossa_al_turno(numero)
                self._verifica_mossa(drone, mossa, posizioni, voli)
                if mossa is None:
                    continue
                turno.movimenti.append((drone, mossa))
                nome_c = mossa.connessione.nome
                uso_connessioni[nome_c] = uso_connessioni.get(nome_c, 0) + 1
                if mossa.in_volo:
                    voli[drone.identificativo] = mossa
                    turno.in_volo.append(drone.nome)
                    continue
                voli.pop(drone.identificativo, None)
                posizioni[drone.identificativo] = mossa.destinazione
                if mossa.destinazione.e_arrivo:
                    consegnati.add(drone.identificativo)
            self._verifica_capienze(
                turno, posizioni, voli, consegnati, uso_connessioni
            )
            turno.consegnati = len(consegnati)
            self.turni.append(turno)
        if len(consegnati) != len(self._droni):
            raise ErroreSimulazione("some drones never reach the end zone")
        return self.turni

    def _verifica_mossa(
        self, drone: Drone, mossa: Mossa | None,
        posizioni: dict[int, Zona], voli: dict[int, Mossa],
    ) -> None:
        """Controlla che una singola mossa sia lecita.

        Args:
            drone: Drone che si muove.
            mossa: Mossa del turno (None se il drone resta fermo).
            posizioni: Zona attuale di ogni drone.
            voli: Mossa in corso dei droni che sono in volo.
        """
        volo = voli.get(drone.identificativo)
        if volo is not None:
            if (
                mossa is None
                or mossa.connessione is not volo.connessione
                or mossa.destinazione is not volo.destinazione
                or mossa.passo != volo.passo + 1
            ):
                raise ErroreSimulazione(
                    f"{drone.nome} stopped on connection "
                    f"'{volo.connessione.nome}'"
                )
            return
        if mossa is None:
            return
        origine = posizioni[drone.identificativo]
        collegamento = self._grafo.trova_connessione(
            origine, mossa.destinazione
        )
        if collegamento is None or collegamento is not mossa.connessione:
            raise ErroreSimulazione(
                f"{drone.nome} moves from '{origine.nome}' to "
                f"'{mossa.destinazione.nome}' without a connection"
            )
        if not mossa.destinazione.accessibile():
            raise ErroreSimulazione(
                f"{drone.nome} enters blocked zone "
                f"'{mossa.destinazione.nome}'"
            )
        if (
            mossa.passo != 1
            or mossa.durata != mossa.destinazione.costo_ingresso()
        ):
            raise ErroreSimulazione(
                f"{drone.nome} has a wrong movement cost towards "
                f"'{mossa.destinazione.nome}'"
            )

    def _verifica_capienze(
        self, turno: Turno, posizioni: dict[int, Zona],
        voli: dict[int, Mossa], consegnati: set[int],
        uso_connessioni: dict[str, int],
    ) -> None:
        """Controlla le capienze di zone e connessioni a fine turno.

        Args:
            turno: Turno in costruzione (riceve l'occupazione).
            posizioni: Zona attuale di ogni drone.
            voli: Droni ancora in volo.
            consegnati: Droni già arrivati.
            uso_connessioni: Droni che hanno usato ogni connessione.
        """
        for identificativo, zona in posizioni.items():
            if identificativo in voli or identificativo in consegnati:
                continue
            if zona.illimitata:
                continue
            turno.occupazione[zona.nome] = (
                turno.occupazione.get(zona.nome, 0) + 1
            )
        for nome, presenti in turno.occupazione.items():
            capienza = self._grafo.zone[nome].capienza
            if presenti > capienza:
                raise ErroreSimulazione(
                    f"turn {turno.numero}: zone '{nome}' holds {presenti} "
                    f"drones (max_drones={capienza})"
                )
        capienze = {c.nome: c.capienza for c in self._grafo.connessioni}
        for nome, uso in uso_connessioni.items():
            if uso > capienze[nome]:
                raise ErroreSimulazione(
                    f"turn {turno.numero}: connection '{nome}' used by "
                    f"{uso} drones (max_link_capacity={capienze[nome]})"
                )

    def statistiche(self) -> Statistiche:
        """Calcola le metriche secondarie (dopo ``esegui``).

        Returns:
            Le statistiche della simulazione.
        """
        mosse_totali = sum(len(t.movimenti) for t in self.turni)
        costo_totale = sum(
            mossa.durata
            for drone in self._droni
            for mossa in drone.mosse
            if not mossa.in_volo
        )
        return Statistiche(
            turni_totali=len(self.turni),
            numero_droni=len(self._droni),
            mosse_totali=mosse_totali,
            costo_totale=costo_totale,
            turni_per_drone=[d.turno_arrivo for d in self._droni],
        )
