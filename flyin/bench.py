"""Benchmark: esegue tutte le mappe del soggetto e confronta con i target."""

from __future__ import annotations

import sys
import time

from parser import ErroreParsing, ParserMappa
from scheduler import ErrorePianificazione, Ottimizzatore
from simulation import ErroreSimulazione, Simulazione


class Benchmark:
    """Esegue le mappe di riferimento e stampa una tabella dei risultati."""

    MAPPE: tuple[tuple[str, int], ...] = (
        ("maps/easy/01_linear_path.txt", 6),
        ("maps/easy/02_simple_fork.txt", 8),
        ("maps/easy/03_basic_capacity.txt", 6),
        ("maps/medium/01_dead_end_trap.txt", 12),
        ("maps/medium/02_circular_loop.txt", 15),
        ("maps/medium/03_priority_puzzle.txt", 12),
        ("maps/hard/01_maze_nightmare.txt", 30),
        ("maps/hard/02_capacity_hell.txt", 35),
        ("maps/hard/03_ultimate_challenge.txt", 45),
        ("maps/challenger/01_the_impossible_dream.txt", 45),
    )

    def esegui(self) -> int:
        """Esegue tutte le mappe.

        Returns:
            0 se tutti i target sono rispettati, 1 altrimenti.
        """
        print(f"{'map':<46}{'drones':>7}{'turns':>7}{'target':>8}"
              f"{'time':>9}  result")
        tutto_ok = True
        for percorso, obiettivo in self.MAPPE:
            try:
                inizio = time.perf_counter()
                grafo = ParserMappa().analizza(percorso)
                droni = Ottimizzatore(grafo).migliore_piano()
                turni = len(Simulazione(grafo, droni).esegui())
                durata = time.perf_counter() - inizio
            except (OSError, ErroreParsing, ErrorePianificazione,
                    ErroreSimulazione) as errore:
                print(f"{percorso:<46} ERROR: {errore}")
                tutto_ok = False
                continue
            esito = "OK" if turni <= obiettivo else "OVER TARGET"
            tutto_ok = tutto_ok and turni <= obiettivo
            print(f"{percorso:<46}{grafo.numero_droni:>7}{turni:>7}"
                  f"{obiettivo:>8}{durata:>8.3f}s  {esito}")
        return 0 if tutto_ok else 1


if __name__ == "__main__":
    sys.exit(Benchmark().esegui())
