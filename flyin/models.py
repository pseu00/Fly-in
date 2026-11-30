"""Modello dati di Fly-in: tipi di zona, zone, connessioni, grafo, droni."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class TipoZona(Enum):
    """Tipi di zona ammessi nel file mappa.

    Il valore di ogni membro è la stringa usata nel file (``zone=...``).
    """

    NORMALE = "normal"
    BLOCCATA = "blocked"
    RISTRETTA = "restricted"
    PRIORITARIA = "priority"

    def costo(self) -> int:
        """Restituisce i turni necessari per entrare in una zona di questo tipo.

        Returns:
            2 per le zone ristrette, 1 per tutte le altre.
        """
        if self is TipoZona.RISTRETTA:
            return 2
        return 1


class Zona:
    """Un nodo del grafo: una zona in cui i droni possono sostare.

    Attributes:
        nome: Nome univoco della zona (senza trattini né spazi).
        x: Coordinata orizzontale (serve solo per disegnare).
        y: Coordinata verticale (serve solo per disegnare).
        tipo: Tipo della zona, determina costo e accessibilità.
        colore: Colore opzionale per la visualizzazione.
        capienza: Numero massimo di droni presenti nello stesso turno.
        e_partenza: True se è la zona ``start_hub``.
        e_arrivo: True se è la zona ``end_hub``.
    """

    def __init__(
        self,
        nome: str,
        x: int,
        y: int,
        tipo: TipoZona = TipoZona.NORMALE,
        colore: str | None = None,
        capienza: int = 1,
    ) -> None:
        """Crea una zona.

        Args:
            nome: Nome univoco della zona.
            x: Coordinata x.
            y: Coordinata y.
            tipo: Tipo di zona (default normale).
            colore: Colore opzionale.
            capienza: Valore di ``max_drones`` (default 1).
        """
        self.nome: str = nome
        self.x: int = x
        self.y: int = y
        self.tipo: TipoZona = tipo
        self.colore: str | None = colore
        self.capienza: int = capienza
        self.e_partenza: bool = False
        self.e_arrivo: bool = False

    @property
    def illimitata(self) -> bool:
        """bool: True se la zona non ha limite di capienza (start o end)."""
        return self.e_partenza or self.e_arrivo

    def accessibile(self) -> bool:
        """Indica se un drone può entrare in questa zona.

        Returns:
            False solo per le zone bloccate.
        """
        return self.tipo is not TipoZona.BLOCCATA

    def costo_ingresso(self) -> int:
        """Restituisce i turni necessari per entrare in questa zona.

        Returns:
            Il costo del tipo di zona (1 o 2).
        """
        return self.tipo.costo()

    def e_prioritaria(self) -> bool:
        """Indica se la zona va preferita dal pathfinding.

        Returns:
            True per le zone di tipo priority.
        """
        return self.tipo is TipoZona.PRIORITARIA

    def __repr__(self) -> str:
        """Rappresentazione leggibile per il debug.

        Returns:
            Una stringa con nome e tipo della zona.
        """
        return f"Zona({self.nome}, {self.tipo.value})"


class Connessione:
    """Un arco bidirezionale tra due zone.

    Attributes:
        zona_a: Prima zona (come scritta nel file).
        zona_b: Seconda zona (come scritta nel file).
        capienza: Valore di ``max_link_capacity``: droni che possono
            attraversarla nello stesso turno.
    """

    def __init__(self, zona_a: Zona, zona_b: Zona, capienza: int = 1) -> None:
        """Crea una connessione.

        Args:
            zona_a: Prima estremità.
            zona_b: Seconda estremità.
            capienza: Valore di ``max_link_capacity`` (default 1).
        """
        self.zona_a: Zona = zona_a
        self.zona_b: Zona = zona_b
        self.capienza: int = capienza

    @property
    def nome(self) -> str:
        """str: Nome canonico della connessione, come scritto nel file."""
        return f"{self.zona_a.nome}-{self.zona_b.nome}"

    @property
    def chiave(self) -> frozenset[str]:
        """frozenset[str]: Chiave indipendente dal verso (a-b == b-a)."""
        return frozenset((self.zona_a.nome, self.zona_b.nome))

    def altra(self, zona: Zona) -> Zona:
        """Restituisce l'estremità opposta a ``zona``.

        Args:
            zona: Una delle due estremità.

        Returns:
            L'altra estremità della connessione.
        """
        if zona is self.zona_a:
            return self.zona_b
        return self.zona_a

    def __repr__(self) -> str:
        """Rappresentazione leggibile per il debug.

        Returns:
            Una stringa con il nome della connessione.
        """
        return f"Connessione({self.nome})"


class Grafo:
    """La rete di zone e connessioni, con lista di adiacenza.

    Attributes:
        numero_droni: Numero di droni letto da ``nb_drones``.
        zone: Zone indicizzate per nome.
        connessioni: Tutte le connessioni nell'ordine del file.
        adiacenza: Per ogni nome di zona, le connessioni che la toccano.
    """

    def __init__(self) -> None:
        """Crea un grafo vuoto."""
        self.numero_droni: int = 0
        self.zone: dict[str, Zona] = {}
        self.connessioni: list[Connessione] = []
        self.adiacenza: dict[str, list[Connessione]] = {}
        self._chiavi_connessioni: set[frozenset[str]] = set()
        self._partenza: Zona | None = None
        self._arrivo: Zona | None = None

    @property
    def partenza(self) -> Zona:
        """Zona: La zona di partenza (start_hub)."""
        if self._partenza is None:
            raise RuntimeError("zona di partenza non definita")
        return self._partenza

    @property
    def arrivo(self) -> Zona:
        """Zona: La zona di arrivo (end_hub)."""
        if self._arrivo is None:
            raise RuntimeError("zona di arrivo non definita")
        return self._arrivo

    def ha_partenza(self) -> bool:
        """Indica se lo start_hub è già stato definito.

        Returns:
            True se esiste una zona di partenza.
        """
        return self._partenza is not None

    def ha_arrivo(self) -> bool:
        """Indica se l'end_hub è già stato definito.

        Returns:
            True se esiste una zona di arrivo.
        """
        return self._arrivo is not None

    def aggiungi_zona(self, zona: Zona) -> None:
        """Aggiunge una zona al grafo.

        Args:
            zona: La zona da aggiungere (il nome deve essere nuovo).
        """
        self.zone[zona.nome] = zona
        self.adiacenza[zona.nome] = []
        if zona.e_partenza:
            self._partenza = zona
        if zona.e_arrivo:
            self._arrivo = zona

    def contiene_zona(self, nome: str) -> bool:
        """Indica se esiste una zona con questo nome.

        Args:
            nome: Nome da cercare.

        Returns:
            True se la zona esiste.
        """
        return nome in self.zone

    def contiene_connessione(self, nome_a: str, nome_b: str) -> bool:
        """Indica se esiste già una connessione tra due zone (in ogni verso).

        Args:
            nome_a: Nome della prima zona.
            nome_b: Nome della seconda zona.

        Returns:
            True se la connessione esiste già.
        """
        return frozenset((nome_a, nome_b)) in self._chiavi_connessioni

    def aggiungi_connessione(self, connessione: Connessione) -> None:
        """Aggiunge una connessione bidirezionale.

        Args:
            connessione: La connessione da aggiungere.
        """
        self.connessioni.append(connessione)
        self._chiavi_connessioni.add(connessione.chiave)
        self.adiacenza[connessione.zona_a.nome].append(connessione)
        self.adiacenza[connessione.zona_b.nome].append(connessione)

    def vicini(self, zona: Zona) -> list[tuple[Zona, Connessione]]:
        """Restituisce le zone adiacenti con la connessione che le collega.

        Args:
            zona: Zona di cui cercare i vicini.

        Returns:
            Lista di coppie (zona vicina, connessione).
        """
        return [
            (connessione.altra(zona), connessione)
            for connessione in self.adiacenza[zona.nome]
        ]

    def trova_connessione(self, zona_a: Zona, zona_b: Zona) -> (
        Connessione | None
    ):
        """Cerca la connessione tra due zone.

        Args:
            zona_a: Prima zona.
            zona_b: Seconda zona.

        Returns:
            La connessione, oppure None se le zone non sono collegate.
        """
        for connessione in self.adiacenza[zona_a.nome]:
            if connessione.altra(zona_a) is zona_b:
                return connessione
        return None


@dataclass(frozen=True)
class Mossa:
    """Un singolo spostamento di un drone durante un turno.

    Un ingresso in una zona di costo 1 produce una sola mossa con
    ``passo == durata == 1``. Un ingresso in una zona ristretta (costo 2)
    produce due mosse: la prima con ``passo=1`` (drone in volo sulla
    connessione) e la seconda con ``passo=2`` (drone arrivato).

    Attributes:
        turno: Turno in cui avviene la mossa.
        origine: Zona da cui il drone è partito.
        destinazione: Zona verso cui il drone si sta muovendo.
        connessione: Connessione attraversata.
        passo: Quanti turni di questo spostamento sono trascorsi.
        durata: Turni totali necessari per lo spostamento.
    """

    turno: int
    origine: Zona
    destinazione: Zona
    connessione: Connessione
    passo: int = 1
    durata: int = 1

    @property
    def in_volo(self) -> bool:
        """bool: True se a fine turno il drone è ancora sulla connessione."""
        return self.passo < self.durata

    @property
    def frazione(self) -> float:
        """float: Avanzamento lungo la connessione (1.0 = arrivato)."""
        return self.passo / self.durata

    def etichetta(self) -> str:
        """Testo della mossa nel formato di output (senza ``D<ID>-``).

        Returns:
            Il nome della zona di arrivo, oppure il nome della connessione
            ``origine-destinazione`` se il drone è ancora in volo.
        """
        if self.in_volo:
            return f"{self.origine.nome}-{self.destinazione.nome}"
        return self.destinazione.nome


class Drone:
    """Un drone con il suo piano di volo.

    Attributes:
        identificativo: Numero del drone (parte da 1).
        partenza: Zona da cui parte.
        mosse: Le mosse del drone, ordinate per turno.
    """

    def __init__(self, identificativo: int, partenza: Zona) -> None:
        """Crea un drone fermo nella zona di partenza.

        Args:
            identificativo: Numero del drone (1, 2, ...).
            partenza: Zona di partenza.
        """
        self.identificativo: int = identificativo
        self.partenza: Zona = partenza
        self.mosse: list[Mossa] = []
        self._mosse_per_turno: dict[int, Mossa] = {}

    @property
    def nome(self) -> str:
        """str: Nome del drone nel formato di output (es. ``D3``)."""
        return f"D{self.identificativo}"

    def imposta_mosse(self, mosse: list[Mossa]) -> None:
        """Assegna il piano di volo al drone.

        Args:
            mosse: Mosse ordinate per turno.
        """
        self.mosse = list(mosse)
        self._mosse_per_turno = {mossa.turno: mossa for mossa in mosse}

    def mossa_al_turno(self, turno: int) -> Mossa | None:
        """Restituisce la mossa eseguita in un certo turno.

        Args:
            turno: Numero del turno.

        Returns:
            La mossa, oppure None se il drone resta fermo.
        """
        return self._mosse_per_turno.get(turno)

    def ultima_mossa_entro(self, turno: int) -> Mossa | None:
        """Restituisce l'ultima mossa eseguita fino a ``turno`` incluso.

        Args:
            turno: Numero del turno.

        Returns:
            La mossa, oppure None se il drone non è ancora partito.
        """
        risultato: Mossa | None = None
        for mossa in self.mosse:
            if mossa.turno > turno:
                break
            risultato = mossa
        return risultato

    @property
    def turno_arrivo(self) -> int:
        """int: Turno in cui il drone raggiunge l'ultima zona del piano."""
        if not self.mosse:
            return 0
        return self.mosse[-1].turno
