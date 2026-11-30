"""Output della simulazione nel terminale, con colori ANSI."""

from __future__ import annotations

from typing import TextIO

from models import Grafo, Mossa
from simulation import Statistiche, Turno


class VisualizzatoreTerminale:
    """Stampa i turni nel formato richiesto, colorando le zone.

    Il testo della riga è sempre quello del formato ufficiale
    (``D1-zona D2-zona``): i colori sono solo codici ANSI aggiunti attorno,
    e si possono disattivare con ``--no-color``.
    """

    RESET: str = "\033[0m"
    GRASSETTO: str = "\033[1m"
    CORSIVO: str = "\033[3m"
    TENUE: str = "\033[2m"
    # Codici a 256 colori: coprono i nomi più comuni usati nelle mappe.
    COLORI: dict[str, int] = {
        "black": 16, "white": 15, "red": 196, "green": 34, "blue": 33,
        "yellow": 226, "cyan": 51, "magenta": 201, "purple": 129,
        "violet": 177, "orange": 208, "pink": 213, "brown": 130,
        "gray": 245, "grey": 245, "gold": 220, "lime": 118,
        "darkred": 88, "maroon": 52, "crimson": 161, "navy": 18,
        "teal": 30, "olive": 100, "silver": 250, "turquoise": 45,
        "indigo": 54, "beige": 230, "salmon": 209, "coral": 203,
        "darkgreen": 22, "lightblue": 117, "lightgreen": 120,
        "darkblue": 19, "rainbow": 213,
    }

    def __init__(
        self, grafo: Grafo, colori: bool, dettagli: bool, uscita: TextIO
    ) -> None:
        """Prepara il visualizzatore.

        Args:
            grafo: Il grafo della mappa.
            colori: True per usare i codici ANSI.
            dettagli: True per stampare intestazione e stato delle zone.
            uscita: Stream su cui scrivere.
        """
        self._grafo: Grafo = grafo
        self._colori: bool = colori
        self._dettagli: bool = dettagli
        self._uscita: TextIO = uscita

    def colora(self, testo: str, colore: str | None, stile: str = "") -> str:
        """Colora un testo con il colore indicato, se conosciuto.

        Args:
            testo: Testo da colorare.
            colore: Nome del colore (può essere sconosciuto o None).
            stile: Codice ANSI di stile aggiuntivo.

        Returns:
            Il testo con i codici ANSI, oppure il testo semplice.
        """
        if not self._colori:
            return testo
        codice = self.COLORI.get((colore or "").lower())
        prefisso = stile
        if codice is not None:
            prefisso += f"\033[38;5;{codice}m"
        if not prefisso:
            return testo
        return f"{prefisso}{testo}{self.RESET}"

    def _formatta_mossa(self, nome_drone: str, mossa: Mossa) -> str:
        """Formatta un singolo movimento ``D<ID>-<destinazione>``.

        Args:
            nome_drone: Nome del drone (es. ``D1``).
            mossa: La mossa da mostrare.

        Returns:
            Il movimento, colorato se richiesto.
        """
        drone = self.colora(nome_drone, None, self.GRASSETTO)
        colore = mossa.destinazione.colore
        if mossa.in_volo:
            etichetta = self.colora(mossa.etichetta(), colore, self.CORSIVO)
        else:
            etichetta = self.colora(mossa.etichetta(), colore)
        return f"{drone}-{etichetta}"

    def stampa_intestazione(self) -> None:
        """Stampa una legenda iniziale (solo in modalità dettagliata)."""
        if not self._dettagli:
            return
        grafo = self._grafo
        self._scrivi(self.colora(
            f"Fly-in: {grafo.numero_droni} drone(s) from "
            f"'{grafo.partenza.nome}' to '{grafo.arrivo.nome}'",
            None, self.GRASSETTO,
        ))
        self._scrivi(self.colora(
            "legend: zone names use the map colors, drones in flight "
            "towards a restricted zone are in italics", None, self.TENUE,
        ))

    def stampa_turno(self, turno: Turno) -> None:
        """Stampa un turno della simulazione.

        Args:
            turno: Il turno da stampare.
        """
        riga = " ".join(
            self._formatta_mossa(drone.nome, mossa)
            for drone, mossa in turno.movimenti
        )
        if not self._dettagli:
            self._scrivi(riga)
            return
        self._scrivi(self.colora(
            f"--- Turn {turno.numero} ---", None, self.GRASSETTO
        ))
        self._scrivi(riga)
        stato: list[str] = []
        for nome, presenti in sorted(turno.occupazione.items()):
            zona = self._grafo.zone[nome]
            testo = f"{nome} [{presenti}/{zona.capienza}]"
            pieno = self.GRASSETTO if presenti >= zona.capienza else ""
            stato.append(self.colora(testo, zona.colore, pieno))
        if turno.in_volo:
            stato.append(self.colora(
                "in flight: " + ", ".join(turno.in_volo), None, self.CORSIVO
            ))
        stato.append(self.colora(
            f"delivered {turno.consegnati}/{self._grafo.numero_droni}",
            None, self.TENUE,
        ))
        self._scrivi("    " + "  ".join(stato))

    def stampa_statistiche(self, statistiche: Statistiche) -> None:
        """Stampa le metriche secondarie a fine simulazione.

        Args:
            statistiche: Le statistiche da stampare.
        """
        righe = [
            f"Total turns: {statistiche.turni_totali}",
            f"Drones: {statistiche.numero_droni}",
            "Average turns per drone: "
            f"{statistiche.media_turni_per_drone:.2f}",
            f"Total moves: {statistiche.mosse_totali}",
            "Average drones moved per turn: "
            f"{statistiche.media_droni_per_turno:.2f}",
            f"Total path cost: {statistiche.costo_totale}",
        ]
        self._scrivi(self.colora("=" * 32, None, self.TENUE))
        for riga in righe:
            self._scrivi(self.colora(riga, None, self.TENUE))

    def _scrivi(self, testo: str) -> None:
        """Scrive una riga sullo stream di uscita.

        Args:
            testo: Riga da scrivere.
        """
        print(testo, file=self._uscita)
