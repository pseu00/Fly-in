"""Punto di ingresso di Fly-in: legge la mappa, pianifica e simula."""

from __future__ import annotations

import argparse
import sys

from display import VisualizzatoreTerminale
from models import Drone, Grafo
from parser import ErroreParsing, ParserMappa
from scheduler import ErrorePianificazione, Ottimizzatore
from simulation import (
    ErroreSimulazione, Simulazione, Statistiche, Turno,
)


class Applicazione:
    """Collega parser, pianificatore, simulazione e visualizzazione."""

    def _crea_argomenti(self) -> argparse.ArgumentParser:
        """Definisce le opzioni da riga di comando.

        Returns:
            Il parser degli argomenti.
        """
        argomenti = argparse.ArgumentParser(
            prog="fly_in.py",
            description="Route a fleet of drones from start to end in the "
                        "fewest possible turns.",
        )
        argomenti.add_argument("mappa", help="path of the map file")
        argomenti.add_argument(
            "--gui", action="store_true",
            help="open the pygame window after the terminal output",
        )
        argomenti.add_argument(
            "--no-color", action="store_true",
            help="disable ANSI colors in the terminal output",
        )
        argomenti.add_argument(
            "-v", "--verbose", action="store_true",
            help="show turn headers and zone occupancy",
        )
        argomenti.add_argument(
            "--no-stats", action="store_true",
            help="do not print the final statistics",
        )
        return argomenti

    def esegui(self, argv: list[str]) -> int:
        """Esegue il programma.

        Args:
            argv: Argomenti da riga di comando (senza il nome del file).

        Returns:
            Codice di uscita (0 = successo).
        """
        opzioni = self._crea_argomenti().parse_args(argv)
        try:
            grafo = ParserMappa().analizza(opzioni.mappa)
            droni = Ottimizzatore(grafo).migliore_piano()
            simulazione = Simulazione(grafo, droni)
            turni = simulazione.esegui()
            statistiche = simulazione.statistiche()

            colori = not opzioni.no_color and sys.stdout.isatty()
            schermo = VisualizzatoreTerminale(
                grafo, colori, opzioni.verbose, sys.stdout
            )
            schermo.stampa_intestazione()
            for turno in turni:
                schermo.stampa_turno(turno)
            if not opzioni.no_stats:
                schermo.stampa_statistiche(statistiche)

            if opzioni.gui:
                self._apri_grafica(grafo, droni, turni, statistiche)
        except ErroreParsing as errore:
            return self._errore(f"invalid map: {errore}")
        except FileNotFoundError:
            return self._errore(f"file '{opzioni.mappa}' not found")
        except IsADirectoryError:
            return self._errore(f"'{opzioni.mappa}' is a directory")
        except PermissionError:
            return self._errore(f"cannot read '{opzioni.mappa}'")
        except OSError as errore:
            return self._errore(f"cannot read '{opzioni.mappa}': {errore}")
        except ErrorePianificazione as errore:
            return self._errore(f"no solution: {errore}")
        except ErroreSimulazione as errore:
            return self._errore(f"invalid simulation: {errore}")
        except KeyboardInterrupt:
            return self._errore("interrupted")
        return 0

    @staticmethod
    def _apri_grafica(
        grafo: Grafo, droni: list[Drone], turni: list[Turno],
        statistiche: Statistiche,
    ) -> None:
        """Apre l'interfaccia pygame (importata solo se serve).

        Args:
            grafo: Il grafo della mappa.
            droni: I droni con i loro piani.
            turni: I turni simulati.
            statistiche: Le metriche della simulazione.
        """
        try:
            from gui import ErroreGrafica, InterfacciaGrafica
        except ImportError:
            print(
                "Error: pygame is not installed (run 'make install')",
                file=sys.stderr,
            )
            return
        try:
            InterfacciaGrafica(grafo, droni, turni, statistiche).avvia()
        except ErroreGrafica as errore:
            print(f"Error: {errore}", file=sys.stderr)

    @staticmethod
    def _errore(messaggio: str) -> int:
        """Stampa un errore su stderr.

        Args:
            messaggio: Messaggio da mostrare.

        Returns:
            Il codice di uscita 1.
        """
        print(f"Error: {messaggio}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(Applicazione().esegui(sys.argv[1:]))
