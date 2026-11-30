"""Lettura e validazione dei file mappa di Fly-in."""

from __future__ import annotations

import re

from models import Connessione, Grafo, TipoZona, Zona


class ErroreParsing(Exception):
    """Errore sollevato quando il file mappa non è valido.

    Attributes:
        numero_riga: Riga in cui si trova l'errore (None se globale).
        causa: Descrizione dell'errore.
    """

    def __init__(self, causa: str, numero_riga: int | None = None) -> None:
        """Crea l'errore.

        Args:
            causa: Descrizione dell'errore.
            numero_riga: Riga del file in cui si è verificato.
        """
        self.numero_riga: int | None = numero_riga
        self.causa: str = causa
        if numero_riga is None:
            super().__init__(causa)
        else:
            super().__init__(f"line {numero_riga}: {causa}")


class ParserMappa:
    """Legge un file mappa riga per riga e costruisce un ``Grafo``.

    Al primo errore il parsing si interrompe con un ``ErroreParsing`` che
    indica la riga e la causa.
    """

    CHIAVI_ZONA: frozenset[str] = frozenset({"zone", "color", "max_drones"})
    CHIAVI_CONNESSIONE: frozenset[str] = frozenset({"max_link_capacity"})
    _INTERO: re.Pattern[str] = re.compile(r"[+-]?\d+")
    _POSITIVO: re.Pattern[str] = re.compile(r"\+?\d+")

    def __init__(self) -> None:
        """Prepara un parser pronto all'uso."""
        self._grafo: Grafo = Grafo()
        self._droni_letti: bool = False

    def analizza(self, percorso_file: str) -> Grafo:
        """Legge e valida un file mappa.

        Args:
            percorso_file: Percorso del file da leggere.

        Returns:
            Il grafo costruito a partire dal file.

        Raises:
            ErroreParsing: Se il file non rispetta il formato.
            OSError: Se il file non può essere aperto.
        """
        self._grafo = Grafo()
        self._droni_letti = False
        ultima_riga = 0
        try:
            with open(percorso_file, encoding="utf-8") as file_mappa:
                for numero_riga, riga in enumerate(file_mappa, start=1):
                    ultima_riga = numero_riga
                    self._analizza_riga(riga, numero_riga)
        except UnicodeDecodeError:
            raise ErroreParsing(
                "the file is not valid UTF-8 text", ultima_riga + 1
            ) from None
        self._controlla_globali()
        return self._grafo

    def _analizza_riga(self, riga: str, numero_riga: int) -> None:
        """Analizza una singola riga del file.

        Args:
            riga: Testo della riga (con eventuale commento).
            numero_riga: Numero della riga, per i messaggi d'errore.
        """
        testo = riga.split("#", 1)[0].strip()
        if not testo:
            return
        chiave, separatore, resto = testo.partition(":")
        chiave = chiave.strip()
        if not separatore:
            raise ErroreParsing(
                f"missing ':' after the line keyword in '{testo}'",
                numero_riga,
            )
        if not self._droni_letti:
            if chiave != "nb_drones":
                raise ErroreParsing(
                    "the first line must be 'nb_drones: <positive_integer>'",
                    numero_riga,
                )
            self._analizza_droni(resto, numero_riga)
            return
        if chiave == "nb_drones":
            raise ErroreParsing("'nb_drones' defined twice", numero_riga)
        if chiave in ("start_hub", "end_hub", "hub"):
            self._analizza_zona(chiave, resto, numero_riga)
        elif chiave == "connection":
            self._analizza_connessione(resto, numero_riga)
        else:
            raise ErroreParsing(f"unknown keyword '{chiave}'", numero_riga)

    def _analizza_droni(self, resto: str, numero_riga: int) -> None:
        """Legge il numero di droni.

        Args:
            resto: Testo dopo ``nb_drones:``.
            numero_riga: Numero della riga.
        """
        valore = resto.strip()
        if not self._POSITIVO.fullmatch(valore) or int(valore) <= 0:
            raise ErroreParsing(
                f"nb_drones must be a positive integer, got '{valore}'",
                numero_riga,
            )
        self._grafo.numero_droni = int(valore)
        self._droni_letti = True

    def _separa_metadati(
        self, resto: str, numero_riga: int
    ) -> tuple[str, str]:
        """Separa la parte principale di una riga dal blocco ``[...]``.

        Args:
            resto: Testo dopo i due punti.
            numero_riga: Numero della riga.

        Returns:
            Coppia (parte principale, contenuto tra parentesi quadre).
        """
        if "[" not in resto and "]" not in resto:
            return resto, ""
        principale, _, metadati = resto.partition("[")
        metadati = metadati.rstrip()
        if not metadati.endswith("]"):
            raise ErroreParsing(
                "metadata block must end with ']'", numero_riga
            )
        metadati = metadati[:-1]
        if "[" in metadati or "]" in metadati or "]" in principale:
            raise ErroreParsing("malformed metadata brackets", numero_riga)
        return principale, metadati

    def _leggi_metadati(
        self, testo: str, ammesse: frozenset[str], numero_riga: int
    ) -> dict[str, str]:
        """Converte il blocco metadati in un dizionario.

        Args:
            testo: Contenuto tra le parentesi quadre.
            ammesse: Chiavi accettate per questo tipo di riga.
            numero_riga: Numero della riga.

        Returns:
            Dizionario chiave -> valore.
        """
        risultato: dict[str, str] = {}
        for elemento in testo.split():
            chiave, separatore, valore = elemento.partition("=")
            if not separatore or not chiave or not valore or "=" in valore:
                raise ErroreParsing(
                    f"invalid metadata '{elemento}' (expected key=value)",
                    numero_riga,
                )
            if chiave not in ammesse:
                raise ErroreParsing(
                    f"unknown metadata key '{chiave}'", numero_riga
                )
            if chiave in risultato:
                raise ErroreParsing(
                    f"metadata key '{chiave}' repeated", numero_riga
                )
            risultato[chiave] = valore
        return risultato

    def _leggi_capienza(
        self, valore: str, nome_chiave: str, numero_riga: int
    ) -> int:
        """Converte un valore di capienza in intero positivo.

        Args:
            valore: Testo da convertire.
            nome_chiave: Nome della chiave, per il messaggio d'errore.
            numero_riga: Numero della riga.

        Returns:
            La capienza come intero positivo.
        """
        if not self._POSITIVO.fullmatch(valore) or int(valore) <= 0:
            raise ErroreParsing(
                f"{nome_chiave} must be a positive integer, got '{valore}'",
                numero_riga,
            )
        return int(valore)

    def _analizza_zona(
        self, chiave: str, resto: str, numero_riga: int
    ) -> None:
        """Legge una riga ``start_hub:``, ``end_hub:`` o ``hub:``.

        Args:
            chiave: Parola chiave della riga.
            resto: Testo dopo i due punti.
            numero_riga: Numero della riga.
        """
        principale, testo_metadati = self._separa_metadati(resto, numero_riga)
        parti = principale.split()
        if len(parti) != 3:
            raise ErroreParsing(
                f"zone definition must be '{chiave}: <name> <x> <y> "
                f"[metadata]', got {len(parti)} field(s)",
                numero_riga,
            )
        nome, testo_x, testo_y = parti
        if "-" in nome:
            raise ErroreParsing(
                f"zone name '{nome}' must not contain dashes", numero_riga
            )
        if self._grafo.contiene_zona(nome):
            raise ErroreParsing(
                f"zone '{nome}' is already defined", numero_riga
            )
        for testo in (testo_x, testo_y):
            if not self._INTERO.fullmatch(testo):
                raise ErroreParsing(
                    f"coordinate '{testo}' is not an integer", numero_riga
                )
        if chiave == "start_hub" and self._grafo.ha_partenza():
            raise ErroreParsing("more than one start_hub", numero_riga)
        if chiave == "end_hub" and self._grafo.ha_arrivo():
            raise ErroreParsing("more than one end_hub", numero_riga)

        metadati = self._leggi_metadati(
            testo_metadati, self.CHIAVI_ZONA, numero_riga
        )
        tipo = TipoZona.NORMALE
        if "zone" in metadati:
            try:
                tipo = TipoZona(metadati["zone"])
            except ValueError:
                raise ErroreParsing(
                    f"unknown zone type '{metadati['zone']}' (expected "
                    "normal, blocked, restricted or priority)",
                    numero_riga,
                ) from None
        capienza = 1
        speciale = chiave in ("start_hub", "end_hub")
        if "max_drones" in metadati and not speciale:
            capienza = self._leggi_capienza(
                metadati["max_drones"], "max_drones", numero_riga
            )

        zona = Zona(
            nome, int(testo_x), int(testo_y), tipo,
            metadati.get("color"), capienza,
        )
        zona.e_partenza = chiave == "start_hub"
        zona.e_arrivo = chiave == "end_hub"
        self._grafo.aggiungi_zona(zona)

    def _analizza_connessione(self, resto: str, numero_riga: int) -> None:
        """Legge una riga ``connection:``.

        Args:
            resto: Testo dopo i due punti.
            numero_riga: Numero della riga.
        """
        principale, testo_metadati = self._separa_metadati(resto, numero_riga)
        parti = principale.split()
        if len(parti) != 1:
            raise ErroreParsing(
                "connection must be 'connection: <zone1>-<zone2> "
                "[metadata]'",
                numero_riga,
            )
        nomi = parti[0].split("-")
        if len(nomi) != 2 or not nomi[0] or not nomi[1]:
            raise ErroreParsing(
                f"connection '{parti[0]}' must have exactly one dash "
                "between two zone names",
                numero_riga,
            )
        nome_a, nome_b = nomi
        for nome in (nome_a, nome_b):
            if not self._grafo.contiene_zona(nome):
                raise ErroreParsing(
                    f"connection uses undefined zone '{nome}'", numero_riga
                )
        if nome_a == nome_b:
            raise ErroreParsing(
                f"zone '{nome_a}' cannot be connected to itself",
                numero_riga,
            )
        if self._grafo.contiene_connessione(nome_a, nome_b):
            raise ErroreParsing(
                f"duplicate connection '{nome_a}-{nome_b}'", numero_riga
            )
        metadati = self._leggi_metadati(
            testo_metadati, self.CHIAVI_CONNESSIONE, numero_riga
        )
        capienza = 1
        if "max_link_capacity" in metadati:
            capienza = self._leggi_capienza(
                metadati["max_link_capacity"], "max_link_capacity",
                numero_riga,
            )
        self._grafo.aggiungi_connessione(
            Connessione(
                self._grafo.zone[nome_a], self._grafo.zone[nome_b], capienza
            )
        )

    def _controlla_globali(self) -> None:
        """Controlla le regole che riguardano tutto il file."""
        if not self._droni_letti:
            raise ErroreParsing("empty map: 'nb_drones' is missing")
        if not self._grafo.ha_partenza():
            raise ErroreParsing("missing start_hub")
        if not self._grafo.ha_arrivo():
            raise ErroreParsing("missing end_hub")
