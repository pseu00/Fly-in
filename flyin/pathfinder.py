"""Calcolo delle distanze minime verso l'arrivo (Dijkstra al contrario)."""

from __future__ import annotations

import heapq

from models import Grafo, Zona

# Distanza di una zona dall'arrivo: (turni minimi, -numero di zone priority).
# Le tuple si confrontano elemento per elemento: a parità di turni vince
# il percorso che attraversa più zone prioritarie.
Distanza = tuple[int, int]


class CercaPercorsi:
    """Calcola, una volta sola, quanto dista ogni zona dall'arrivo.

    Il risultato fa da "bussola" (euristica ammissibile) per la ricerca
    spazio-tempo del pianificatore. Viene calcolato alla prima richiesta e
    poi tenuto in cache.
    """

    def __init__(self, grafo: Grafo) -> None:
        """Prepara il calcolo sul grafo dato.

        Args:
            grafo: Il grafo della mappa.
        """
        self._grafo: Grafo = grafo
        self._distanze: dict[str, Distanza] | None = None

    @property
    def distanze(self) -> dict[str, Distanza]:
        """dict[str, Distanza]: Distanza dall'arrivo per ogni zona utile."""
        if self._distanze is None:
            self._distanze = self._dijkstra_inverso()
        return self._distanze

    def raggiungibile(self, zona: Zona) -> bool:
        """Indica se da ``zona`` si può arrivare all'end.

        Args:
            zona: Zona di partenza.

        Returns:
            True se esiste un percorso valido verso l'arrivo.
        """
        return zona.nome in self.distanze

    def turni_minimi(self, zona: Zona) -> int:
        """Turni minimi per arrivare all'end da ``zona``, senza altri droni.

        Args:
            zona: Zona di partenza (deve essere raggiungibile).

        Returns:
            Numero minimo di turni.
        """
        return self.distanze[zona.nome][0]

    def _dijkstra_inverso(self) -> dict[str, Distanza]:
        """Esegue Dijkstra partendo dall'arrivo e risalendo gli archi.

        Il drone reale va da ``vicino`` a ``zona``, quindi il costo del
        passo è il costo di ingresso in ``zona``.

        Returns:
            Dizionario nome zona -> distanza dall'arrivo.
        """
        arrivo = self._grafo.arrivo
        if not arrivo.accessibile():
            return {}
        distanze: dict[str, Distanza] = {arrivo.nome: (0, 0)}
        coda: list[tuple[Distanza, str]] = [((0, 0), arrivo.nome)]
        chiuse: set[str] = set()
        while coda:
            distanza, nome = heapq.heappop(coda)
            if nome in chiuse:
                continue
            chiuse.add(nome)
            zona = self._grafo.zone[nome]
            costo = zona.costo_ingresso()
            bonus = 1 if zona.e_prioritaria() else 0
            nuova: Distanza = (distanza[0] + costo, distanza[1] - bonus)
            for vicino, _ in self._grafo.vicini(zona):
                if not vicino.accessibile() and not vicino.e_partenza:
                    continue
                attuale = distanze.get(vicino.nome)
                if attuale is None or nuova < attuale:
                    distanze[vicino.nome] = nuova
                    if vicino.accessibile():
                        heapq.heappush(coda, (nuova, vicino.nome))
        return distanze
