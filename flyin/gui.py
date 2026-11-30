"""Interfaccia grafica della simulazione con pygame."""

from __future__ import annotations

import math

import pygame
from pygame.surface import Surface

from models import Drone, Grafo, TipoZona, Zona
from simulation import Statistiche, Turno

Punto = tuple[float, float]
Colore = tuple[int, int, int]


class ErroreGrafica(Exception):
    """Errore sollevato quando la finestra grafica non può essere aperta."""


class InterfacciaGrafica:
    """Finestra pygame che anima i droni sulla mappa.

    Comandi: SPAZIO pausa/riprendi, FRECCIA DESTRA/SINISTRA turno
    successivo/precedente, SU/GIÙ velocità, R ricomincia, ESC o Q esci.
    """

    LARGHEZZA: int = 1280
    ALTEZZA: int = 760
    LARGHEZZA_PANNELLO: int = 330
    MARGINE: int = 70
    FPS: int = 60
    SFONDO: Colore = (24, 26, 33)
    PANNELLO: Colore = (34, 37, 46)
    TESTO: Colore = (225, 228, 235)
    TESTO_TENUE: Colore = (140, 146, 160)
    LINEA: Colore = (95, 100, 115)
    BORDO_TIPO: dict[TipoZona, Colore] = {
        TipoZona.NORMALE: (200, 200, 210),
        TipoZona.PRIORITARIA: (90, 220, 120),
        TipoZona.RISTRETTA: (240, 80, 80),
        TipoZona.BLOCCATA: (90, 90, 90),
    }

    def __init__(
        self, grafo: Grafo, droni: list[Drone], turni: list[Turno],
        statistiche: Statistiche,
    ) -> None:
        """Prepara l'interfaccia.

        Args:
            grafo: Il grafo della mappa.
            droni: I droni con i loro piani.
            turni: I turni prodotti dalla simulazione.
            statistiche: Metriche da mostrare nel pannello.
        """
        self._grafo: Grafo = grafo
        self._droni: list[Drone] = droni
        self._turni: list[Turno] = turni
        self._statistiche: Statistiche = statistiche
        self._ultimo_turno: int = len(turni)
        self._tempo: float = 0.0
        self._velocita: float = 1.0
        self._in_pausa: bool = True
        self._scala: float = 1.0
        self._origine: Punto = (0.0, 0.0)
        self._raggio: int = 24
        self._larghezza_etichetta: int = 120
        self._cache_posizioni: dict[int, dict[int, Punto]] = {}

    def avvia(self) -> None:
        """Apre la finestra ed esegue il ciclo principale.

        Raises:
            ErroreGrafica: Se pygame non riesce ad aprire la finestra.
        """
        try:
            pygame.init()
            schermo = pygame.display.set_mode(
                (self.LARGHEZZA, self.ALTEZZA)
            )
        except pygame.error as errore:
            pygame.quit()
            raise ErroreGrafica(f"cannot open window: {errore}") from None
        pygame.display.set_caption("Fly-in")
        self._font = pygame.font.SysFont("dejavusansmono", 14)
        self._font_piccolo = pygame.font.SysFont("dejavusansmono", 11)
        self._font_titolo = pygame.font.SysFont("dejavusans", 20, bold=True)
        self._calcola_trasformazione()
        orologio = pygame.time.Clock()
        try:
            attivo = True
            while attivo:
                secondi = orologio.tick(self.FPS) / 1000.0
                attivo = self._gestisci_eventi()
                self._aggiorna(secondi)
                self._disegna(schermo)
                pygame.display.flip()
        finally:
            pygame.quit()

    # ------------------------------------------------------------------
    # Logica
    # ------------------------------------------------------------------

    def _gestisci_eventi(self) -> bool:
        """Legge tastiera e finestra.

        Returns:
            False se l'utente ha chiesto di uscire.
        """
        for evento in pygame.event.get():
            if evento.type == pygame.QUIT:
                return False
            if evento.type != pygame.KEYDOWN:
                continue
            tasto = evento.key
            if tasto in (pygame.K_ESCAPE, pygame.K_q):
                return False
            if tasto == pygame.K_SPACE:
                if self._tempo >= self._ultimo_turno:
                    self._tempo = 0.0
                self._in_pausa = not self._in_pausa
            elif tasto == pygame.K_RIGHT:
                self._in_pausa = True
                self._tempo = min(
                    float(self._ultimo_turno), math.floor(self._tempo) + 1
                )
            elif tasto == pygame.K_LEFT:
                self._in_pausa = True
                self._tempo = max(0.0, math.ceil(self._tempo) - 1)
            elif tasto == pygame.K_UP:
                self._velocita = min(8.0, self._velocita * 1.5)
            elif tasto == pygame.K_DOWN:
                self._velocita = max(0.25, self._velocita / 1.5)
            elif tasto == pygame.K_r:
                self._tempo = 0.0
                self._in_pausa = True
        return True

    def _aggiorna(self, secondi: float) -> None:
        """Fa avanzare il tempo dell'animazione.

        Args:
            secondi: Tempo reale trascorso dall'ultimo fotogramma.
        """
        if self._in_pausa:
            return
        self._tempo += secondi * self._velocita
        if self._tempo >= self._ultimo_turno:
            self._tempo = float(self._ultimo_turno)
            self._in_pausa = True

    def _calcola_trasformazione(self) -> None:
        """Calcola scala e offset per far stare la mappa nella finestra."""
        zone = list(self._grafo.zone.values())
        minimo_x = min(z.x for z in zone)
        massimo_x = max(z.x for z in zone)
        minimo_y = min(z.y for z in zone)
        massimo_y = max(z.y for z in zone)
        area_l = self.LARGHEZZA - self.LARGHEZZA_PANNELLO - 2 * self.MARGINE
        area_a = self.ALTEZZA - 2 * self.MARGINE
        ampiezza_x = max(massimo_x - minimo_x, 1)
        ampiezza_y = max(massimo_y - minimo_y, 1)
        self._scala = min(area_l / ampiezza_x, area_a / ampiezza_y)
        centro_x = self.MARGINE + area_l / 2
        centro_y = self.MARGINE + area_a / 2
        self._origine = (
            centro_x - (minimo_x + massimo_x) / 2 * self._scala,
            centro_y - (minimo_y + massimo_y) / 2 * self._scala,
        )
        distanza_minima = min(
            (
                math.dist(self._schermo(a), self._schermo(b))
                for c in self._grafo.connessioni
                for a, b in ((c.zona_a, c.zona_b),)
            ),
            default=60.0,
        )
        self._raggio = int(max(10, min(26, distanza_minima / 3)))
        punti = [self._schermo(z) for z in zone]
        distanza_zone = min(
            (
                math.dist(a, b)
                for i, a in enumerate(punti)
                for b in punti[i + 1:]
            ),
            default=200.0,
        )
        self._larghezza_etichetta = int(max(40.0, distanza_zone - 8))

    def _schermo(self, zona: Zona) -> Punto:
        """Converte le coordinate di una zona in pixel.

        Args:
            zona: Zona da posizionare.

        Returns:
            Punto (x, y) sullo schermo.
        """
        return (
            self._origine[0] + zona.x * self._scala,
            self._origine[1] + zona.y * self._scala,
        )

    def _posizioni_al_turno(self, turno: int) -> dict[int, Punto]:
        """Posizione di ogni drone alla fine di un turno intero.

        I droni nella stessa zona vengono disposti in cerchio attorno al
        centro, così restano tutti visibili.

        Args:
            turno: Turno (0 = situazione iniziale).

        Returns:
            Dizionario identificativo drone -> punto sullo schermo.
        """
        if turno in self._cache_posizioni:
            return self._cache_posizioni[turno]
        gruppi: dict[str, list[Drone]] = {}
        risultato: dict[int, Punto] = {}
        for drone in self._droni:
            mossa = drone.ultima_mossa_entro(turno)
            if mossa is None:
                gruppi.setdefault(drone.partenza.nome, []).append(drone)
            elif mossa.in_volo:
                inizio = self._schermo(mossa.origine)
                fine = self._schermo(mossa.destinazione)
                f = mossa.frazione
                risultato[drone.identificativo] = (
                    inizio[0] + (fine[0] - inizio[0]) * f,
                    inizio[1] + (fine[1] - inizio[1]) * f,
                )
            else:
                gruppi.setdefault(mossa.destinazione.nome, []).append(drone)
        for nome, membri in gruppi.items():
            centro = self._schermo(self._grafo.zone[nome])
            if len(membri) == 1:
                risultato[membri[0].identificativo] = centro
                continue
            raggio = self._raggio * 0.75
            for indice, drone in enumerate(membri):
                angolo = 2 * math.pi * indice / len(membri) - math.pi / 2
                risultato[drone.identificativo] = (
                    centro[0] + math.cos(angolo) * raggio,
                    centro[1] + math.sin(angolo) * raggio,
                )
        self._cache_posizioni[turno] = risultato
        return risultato

    def _posizioni_animate(self) -> dict[int, Punto]:
        """Interpola le posizioni tra il turno attuale e il successivo.

        Returns:
            Dizionario identificativo drone -> punto sullo schermo.
        """
        base = int(math.floor(self._tempo))
        frazione = self._tempo - base
        prima = self._posizioni_al_turno(base)
        if frazione <= 0.0 or base >= self._ultimo_turno:
            return prima
        dopo = self._posizioni_al_turno(base + 1)
        morbida = frazione * frazione * (3 - 2 * frazione)
        return {
            chiave: (
                prima[chiave][0] + (dopo[chiave][0] - prima[chiave][0])
                * morbida,
                prima[chiave][1] + (dopo[chiave][1] - prima[chiave][1])
                * morbida,
            )
            for chiave in prima
        }

    @staticmethod
    def colore_zona(zona: Zona) -> Colore:
        """Converte il colore della mappa in RGB (grigio se sconosciuto).

        Args:
            zona: Zona di cui calcolare il colore.

        Returns:
            Tripla RGB.
        """
        if zona.colore:
            try:
                colore = pygame.Color(zona.colore.lower())
                return (colore.r, colore.g, colore.b)
            except ValueError:
                pass
        return (120, 125, 140)

    # ------------------------------------------------------------------
    # Disegno
    # ------------------------------------------------------------------

    def _disegna(self, schermo: Surface) -> None:
        """Disegna un fotogramma completo.

        Args:
            schermo: Superficie della finestra.
        """
        schermo.fill(self.SFONDO)
        turno_corrente = int(math.floor(self._tempo))
        occupazione: dict[str, int] = {}
        if 0 < turno_corrente <= self._ultimo_turno:
            occupazione = self._turni[turno_corrente - 1].occupazione
        self._disegna_connessioni(schermo)
        self._disegna_zone(schermo, occupazione)
        self._disegna_droni(schermo)
        self._disegna_pannello(schermo)
        self._disegna_suggerimento(schermo, occupazione)

    def _disegna_connessioni(self, schermo: Surface) -> None:
        """Disegna le connessioni; lo spessore indica la capienza.

        Args:
            schermo: Superficie della finestra.
        """
        for connessione in self._grafo.connessioni:
            a = self._schermo(connessione.zona_a)
            b = self._schermo(connessione.zona_b)
            spessore = 2 + min(connessione.capienza - 1, 4) * 2
            pygame.draw.line(schermo, self.LINEA, a, b, spessore)
            if connessione.capienza > 1:
                medio = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                self._testo(
                    schermo, f"x{connessione.capienza}", medio,
                    self.TESTO_TENUE, self._font_piccolo, centrato=True,
                )

    def _disegna_zone(
        self, schermo: Surface, occupazione: dict[str, int]
    ) -> None:
        """Disegna le zone con colore, tipo, nome e occupazione.

        Args:
            schermo: Superficie della finestra.
            occupazione: Droni presenti in ogni zona nel turno corrente.
        """
        for zona in self._grafo.zone.values():
            centro = self._schermo(zona)
            raggio = self._raggio
            if zona.illimitata:
                raggio = int(raggio * 1.35)
            pygame.draw.circle(
                schermo, self.colore_zona(zona), centro, raggio
            )
            bordo = self.BORDO_TIPO[zona.tipo]
            presenti = occupazione.get(zona.nome, 0)
            if not zona.illimitata and presenti >= zona.capienza:
                bordo = (255, 200, 40)
            pygame.draw.circle(schermo, bordo, centro, raggio, 3)
            if zona.tipo is TipoZona.BLOCCATA:
                d = raggio * 0.6
                pygame.draw.line(
                    schermo, (20, 20, 20), (centro[0] - d, centro[1] - d),
                    (centro[0] + d, centro[1] + d), 4,
                )
                pygame.draw.line(
                    schermo, (20, 20, 20), (centro[0] - d, centro[1] + d),
                    (centro[0] + d, centro[1] - d), 4,
                )
            etichetta = zona.nome
            if zona.tipo is not TipoZona.NORMALE:
                etichetta += f" ({zona.tipo.value[0].upper()})"
            etichetta = self._accorcia(etichetta)
            self._testo(
                schermo, etichetta, (centro[0], centro[1] + raggio + 9),
                self.TESTO, self._font_piccolo, centrato=True,
            )
            if not zona.illimitata and zona.tipo is not TipoZona.BLOCCATA:
                self._testo(
                    schermo, f"{presenti}/{zona.capienza}",
                    (centro[0], centro[1] - raggio - 9), self.TESTO_TENUE,
                    self._font_piccolo, centrato=True,
                )

    def _disegna_droni(self, schermo: Surface) -> None:
        """Disegna i droni nelle posizioni interpolate.

        Args:
            schermo: Superficie della finestra.
        """
        posizioni = self._posizioni_animate()
        raggio = max(6, int(self._raggio * 0.42))
        for drone in self._droni:
            punto = posizioni[drone.identificativo]
            consegnato = (
                drone.turno_arrivo <= self._tempo and drone.mosse != []
            )
            riempimento = (80, 200, 255) if not consegnato else (70, 90, 110)
            pygame.draw.circle(schermo, riempimento, punto, raggio)
            pygame.draw.circle(schermo, (10, 10, 15), punto, raggio, 2)
            self._testo(
                schermo, str(drone.identificativo), punto, (10, 10, 15),
                self._font_piccolo, centrato=True,
            )

    def _disegna_pannello(self, schermo: Surface) -> None:
        """Disegna il pannello laterale con turno, mosse e comandi.

        Args:
            schermo: Superficie della finestra.
        """
        x = self.LARGHEZZA - self.LARGHEZZA_PANNELLO
        pygame.draw.rect(
            schermo, self.PANNELLO,
            (x, 0, self.LARGHEZZA_PANNELLO, self.ALTEZZA),
        )
        x += 18
        y = 18.0
        self._testo(
            schermo, "Fly-in", (x, y), self.TESTO, self._font_titolo
        )
        y += 34
        turno_mostrato = int(math.floor(self._tempo))
        consegnati = 0
        if turno_mostrato > 0:
            consegnati = self._turni[turno_mostrato - 1].consegnati
        stato = "PAUSE" if self._in_pausa else "PLAY"
        righe = [
            f"Turn      {turno_mostrato} / {self._ultimo_turno}",
            f"Delivered {consegnati} / {len(self._droni)}",
            f"Speed     x{self._velocita:.2f}   [{stato}]",
        ]
        for riga in righe:
            self._testo(schermo, riga, (x, y), self.TESTO, self._font)
            y += 20
        y += 10
        self._testo(
            schermo, "Moves this turn:", (x, y), self.TESTO_TENUE,
            self._font,
        )
        y += 20
        if 0 < turno_mostrato <= self._ultimo_turno:
            turno = self._turni[turno_mostrato - 1]
            for drone, mossa in turno.movimenti[:16]:
                colore = self._leggibile(self.colore_zona(mossa.destinazione))
                testo = f"{drone.nome}-{mossa.etichetta()}"
                if mossa.in_volo:
                    testo += "  (in flight)"
                self._testo(schermo, testo, (x, y), colore, self._font)
                y += 18
            if len(turno.movimenti) > 16:
                self._testo(
                    schermo, f"... +{len(turno.movimenti) - 16} more",
                    (x, y), self.TESTO_TENUE, self._font,
                )
                y += 18
        self._disegna_legenda(schermo, x)

    def _disegna_legenda(self, schermo: Surface, x: float) -> None:
        """Disegna statistiche, legenda dei bordi e comandi.

        Args:
            schermo: Superficie della finestra.
            x: Ascissa del testo nel pannello.
        """
        s = self._statistiche
        righe: list[tuple[str, Colore]] = [
            (f"Total turns: {s.turni_totali}", self.TESTO),
            (f"Avg turns/drone: {s.media_turni_per_drone:.2f}", self.TESTO),
            (f"Avg moves/turn: {s.media_droni_per_turno:.2f}", self.TESTO),
            ("", self.TESTO),
            ("Border: normal", self.BORDO_TIPO[TipoZona.NORMALE]),
            ("Border: priority (P)", self.BORDO_TIPO[TipoZona.PRIORITARIA]),
            ("Border: restricted (R)", self.BORDO_TIPO[TipoZona.RISTRETTA]),
            ("Border: full zone", (255, 200, 40)),
            ("", self.TESTO),
            ("SPACE play/pause  R restart", self.TESTO_TENUE),
            ("LEFT/RIGHT step   UP/DOWN speed", self.TESTO_TENUE),
            ("ESC/Q quit  (hover zones)", self.TESTO_TENUE),
        ]
        y = self.ALTEZZA - 18 - 18 * len(righe)
        for testo, colore in righe:
            self._testo(schermo, testo, (x, y), colore, self._font)
            y += 18

    def _disegna_suggerimento(
        self, schermo: Surface, occupazione: dict[str, int]
    ) -> None:
        """Mostra i dettagli della zona sotto il mouse.

        Args:
            schermo: Superficie della finestra.
            occupazione: Droni presenti in ogni zona nel turno corrente.
        """
        mouse = pygame.mouse.get_pos()
        for zona in self._grafo.zone.values():
            if math.dist(mouse, self._schermo(zona)) > self._raggio:
                continue
            capienza = "unlimited" if zona.illimitata else str(zona.capienza)
            righe = [
                zona.nome,
                f"type: {zona.tipo.value}  cost: {zona.costo_ingresso()}",
                f"drones: {occupazione.get(zona.nome, 0)} / {capienza}",
                f"color: {zona.colore or 'none'}  pos: ({zona.x},{zona.y})",
            ]
            larghezza = max(self._font.size(r)[0] for r in righe) + 16
            riquadro = pygame.Rect(
                mouse[0] + 14, mouse[1] + 14, larghezza, 18 * len(righe) + 10
            )
            pygame.draw.rect(schermo, (10, 10, 14), riquadro)
            pygame.draw.rect(schermo, self.LINEA, riquadro, 1)
            for indice, riga in enumerate(righe):
                self._testo(
                    schermo, riga,
                    (riquadro.x + 8, riquadro.y + 5 + indice * 18),
                    self.TESTO, self._font,
                )
            return

    def _accorcia(self, testo: str) -> str:
        """Accorcia un'etichetta perché non invada le zone vicine.

        Args:
            testo: Etichetta completa (resta visibile nel suggerimento).

        Returns:
            L'etichetta, eventualmente troncata con ``~``.
        """
        font = self._font_piccolo
        if font.size(testo)[0] <= self._larghezza_etichetta:
            return testo
        while len(testo) > 1:
            testo = testo[:-1]
            if font.size(testo + "~")[0] <= self._larghezza_etichetta:
                break
        return testo + "~"

    @staticmethod
    def _leggibile(colore: Colore) -> Colore:
        """Schiarisce un colore troppo scuro per lo sfondo del pannello.

        Args:
            colore: Colore RGB originale.

        Returns:
            Un colore abbastanza luminoso da essere letto.
        """
        luminosita = 0.299 * colore[0] + 0.587 * colore[1] + 0.114 * colore[2]
        if luminosita >= 110:
            return colore
        return (
            (colore[0] + 255) // 2,
            (colore[1] + 255) // 2,
            (colore[2] + 255) // 2,
        )

    @staticmethod
    def _testo(
        schermo: Surface, testo: str, punto: Punto, colore: Colore,
        font: pygame.font.Font, centrato: bool = False,
    ) -> None:
        """Scrive un testo sullo schermo.

        Args:
            schermo: Superficie della finestra.
            testo: Testo da scrivere.
            punto: Posizione (angolo in alto a sinistra o centro).
            colore: Colore del testo.
            font: Font da usare.
            centrato: True per centrare il testo sul punto.
        """
        superficie = font.render(testo, True, colore)
        rettangolo = superficie.get_rect()
        if centrato:
            rettangolo.center = (int(punto[0]), int(punto[1]))
        else:
            rettangolo.topleft = (int(punto[0]), int(punto[1]))
        schermo.blit(superficie, rettangolo)
