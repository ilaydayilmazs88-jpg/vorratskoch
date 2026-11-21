"""Lokale Datenhaltung und deterministische Rezeptsuche für Formular und Assistent."""
from dataclasses import dataclass
from datetime import date, timedelta, datetime
from decimal import Decimal, InvalidOperation
from itertools import permutations, product
from pathlib import Path
import os
import sqlite3
import unicodedata

from katalog import PRODUKTE, REZEPTE

PRIORITAETEN = ("Günstig", "Schnell", "Bald fällig", "Vorrat nutzen", "Wenig Zukauf")
EINHEITEN = ("g", "ml", "Stk")


def datenpfad():
    if os.name == "nt":
        basis = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    else:
        basis = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return basis / "Budget-Restekueche" / "kueche.sqlite3"

def schluessel(text):
    return unicodedata.normalize("NFKC", " ".join(text.split())).casefold()

def euro(cent):
    return f"{cent // 100},{cent % 100:02d} €"

def geld(text):
    try:
        wert = Decimal(str(text).strip().replace(",", "."))
        if not wert.is_finite() or not 0 <= wert <= 100000 or wert * 100 != (wert * 100).to_integral_value():
            raise ValueError
        return int(wert * 100)
    except (InvalidOperation, ValueError):
        raise ValueError("Bitte einen Betrag von 0 bis 100.000 Euro mit höchstens zwei Nachkommastellen eingeben.") from None

def ganz(text, name="Menge", maximum=1000000):
    try:
        wert = int(str(text).strip())
        if 1 <= wert <= maximum:
            return wert
    except ValueError:
        pass
    raise ValueError(f"{name} muss eine ganze Zahl zwischen 1 und {maximum} sein.")

def datum(text):
    if not text.strip():
        return None
    for formatierung in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip(), formatierung).date().isoformat()
        except ValueError:
            continue
    raise ValueError("Datum bitte als TT.MM.JJJJ eingeben oder freilassen.")

def deutsches_datum(text):
    return date.fromisoformat(text).strftime("%d.%m.%Y") if text else "–"

@dataclass(frozen=True)
class Produkt:
    name: str
    einheit: str
    packung: int
    preis: int | None

@dataclass(frozen=True)
class Bestand:
    id: int
    name: str
    menge: int
    termin: str | None

class Speicher:
    def __init__(self, pfad):
        Path(pfad).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(pfad)
        self.db.execute("PRAGMA foreign_keys = ON")
        with self.db:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS produkt (
                    name TEXT PRIMARY KEY, einheit TEXT NOT NULL,
                    packung INTEGER NOT NULL CHECK(packung > 0),
                    preis INTEGER CHECK(preis >= 0));
                CREATE TABLE IF NOT EXISTS bestand (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL REFERENCES produkt(name),
                    menge INTEGER NOT NULL CHECK(menge > 0), termin TEXT);
                CREATE TABLE IF NOT EXISTS merkliste (
                    rezept TEXT PRIMARY KEY, daten TEXT);
                CREATE TABLE IF NOT EXISTS rezept_sammlung (
                    rezept TEXT PRIMARY KEY, daten TEXT);
                CREATE TABLE IF NOT EXISTS grundpreis_merkliste (
                    ware TEXT PRIMARY KEY, daten TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS rezeptaufruf (
                    rezept TEXT PRIMARY KEY, anzahl INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS profil (
                    id INTEGER PRIMARY KEY CHECK(id = 1), name TEXT NOT NULL DEFAULT '',
                    portionen INTEGER NOT NULL DEFAULT 1, budget INTEGER NOT NULL DEFAULT 200,
                    premium INTEGER NOT NULL DEFAULT 0 CHECK(premium IN (0,1)));
                INSERT OR IGNORE INTO profil (id) VALUES (1);
                CREATE TABLE IF NOT EXISTS einkauf (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL REFERENCES produkt(name),
                    tag TEXT NOT NULL, anzahl INTEGER NOT NULL CHECK(anzahl > 0), markt TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS einkauf_tag ON einkauf (tag);
                CREATE TABLE IF NOT EXISTS partnerstand (
                    id INTEGER PRIMARY KEY CHECK(id = 1), geprueft TEXT NOT NULL, angebote TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS katalog_preisquelle (
                    name TEXT PRIMARY KEY REFERENCES produkt(name), hinweis TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS preisnotiz (
                    id INTEGER PRIMARY KEY, code TEXT NOT NULL,
                    name TEXT NOT NULL, pack TEXT,
                    preis INTEGER NOT NULL CHECK(preis >= 0), datum TEXT NOT NULL,
                    laden TEXT NOT NULL, ort TEXT, land TEXT NOT NULL DEFAULT 'DE', region TEXT);
            """)
            self.db.execute("BEGIN IMMEDIATE")
            spalten = {spalte[1] for spalte in self.db.execute("PRAGMA table_info(preisnotiz)")}
            if "land" not in spalten:
                self.db.execute("ALTER TABLE preisnotiz ADD COLUMN land TEXT NOT NULL DEFAULT 'DE'")
            if "region" not in spalten:
                self.db.execute("ALTER TABLE preisnotiz ADD COLUMN region TEXT")
            self.db.executemany("INSERT OR IGNORE INTO produkt VALUES (?,?,?,?)", PRODUKTE)

    def produkte(self):
        return {p.name: p for p in map(lambda r: Produkt(*r), self.db.execute("SELECT * FROM produkt ORDER BY name"))}

    def bestand(self):
        return [Bestand(*row) for row in self.db.execute("SELECT * FROM bestand ORDER BY termin IS NULL, termin, name, id")]

    def profil(self):
        name, premium = self.db.execute("SELECT name, premium FROM profil WHERE id=1").fetchone()
        return dict(name=name, premium=bool(premium))

    def profil_speichern(self, name):
        if not isinstance(name, str) or len(name.strip()) > 60:
            raise ValueError("Der Anzeigename darf höchstens 60 Zeichen haben.")
        with self.db:
            self.db.execute("UPDATE profil SET name=? WHERE id=1", (" ".join(name.split()),))
        return self.profil()

    def kochvorgaben(self):
        portionen, budget = self.db.execute("SELECT portionen, budget FROM profil WHERE id=1").fetchone()
        return dict(portionen=portionen, budget=budget)

    def premium_setzen(self, aktiv):
        if not isinstance(aktiv, bool):
            raise ValueError("Bitte einen gültigen Tarif wählen.")
        with self.db:
            self.db.execute("UPDATE profil SET premium=? WHERE id=1", (aktiv,))
        return self.profil()

    def speichern(self, name, menge, einheit, termin, id=None, *, packung=None, preis=None):
        name = " ".join(name.split())
        if not 1 <= len(name) <= 80 or einheit not in EINHEITEN:
            raise ValueError("Bitte einen Lebensmittelnamen (1–80 Zeichen) und eine Einheit angeben.")
        menge = ganz(menge)
        termin = datum(termin or "")
        if packung is not None:
            packung = ganz(packung, "Packungsgröße")
            preis = geld(preis)
        with self.db:
            katalog = {schluessel(p.name): p for p in self.produkte().values()}
            bekannt = katalog.get(schluessel(name))
            if bekannt:
                name = bekannt.name
                if einheit != bekannt.einheit:
                    raise ValueError(f"{name} wird in {bekannt.einheit} erfasst.")
            else:
                self.db.execute("INSERT INTO produkt VALUES (?,?,?,NULL)", (name, einheit, 1))
            if id is None:
                self.db.execute("INSERT INTO bestand(name,menge,termin) VALUES (?,?,?)", (name, menge, termin))
            else:
                n = self.db.execute("UPDATE bestand SET name=?, menge=?, termin=? WHERE id=?", (name, menge, termin, id))
                if n.rowcount != 1:
                    raise ValueError("Dieser Eintrag wurde bereits entfernt.")
            if packung is not None:
                self.db.execute("UPDATE produkt SET packung=?, preis=? WHERE name=?", (packung, preis, name))
                self.db.execute("DELETE FROM katalog_preisquelle WHERE name=?", (name,))

    def entfernen(self, id):
        with self.db:
            self.db.execute("DELETE FROM bestand WHERE id=?", (id,))

    def preis_setzen(self, name, packung, preis, quelle=None):
        with self.db:
            self.db.execute("UPDATE produkt SET packung=?, preis=? WHERE name=?", (ganz(packung, "Packungsgröße"), preis, name))
            if quelle:
                self.db.execute("INSERT OR REPLACE INTO katalog_preisquelle VALUES (?,?)", (name, quelle))
            else:
                self.db.execute("DELETE FROM katalog_preisquelle WHERE name=?", (name,))

    def produkt_anlegen(self, name, einheit, packung, preis, quelle=None):
        name = " ".join(name.split())
        if not 1 <= len(name) <= 80 or einheit not in EINHEITEN:
            raise ValueError("Bitte einen Namen (1–80 Zeichen) und eine Einheit angeben.")
        packung = ganz(packung, "Packungsgröße")
        with self.db:
            if any(schluessel(p) == schluessel(name) for p in self.produkte()):
                raise ValueError("Dieses Produkt gibt es bereits im Preiskatalog.")
            self.db.execute("INSERT INTO produkt VALUES (?,?,?,?)", (name, einheit, packung, preis))
            if quelle:
                self.db.execute("INSERT INTO katalog_preisquelle VALUES (?,?)", (name, quelle))

@dataclass(frozen=True)
class Position:
    original: str
    bedarf: int
    # Tatsächlicher Verbrauch je Charge. Das Datum entscheidet über Dringlichkeit.
    genutzt: tuple
    fehlt: int
    packungen: int
    kosten: int | None

@dataclass
class Treffer:
    rezept: object
    positionen: tuple
    preis: int | None
    originalpreis: int | None
    dringend: int
    portionen: int

    @property
    def aus_vorrat(self):
        return len({charge.name for position in self.positionen for charge, _ in position.genutzt})

    @property
    def packungen(self):
        return sum(position.packungen for position in self.positionen)

@dataclass
class Suche:
    treffer: list
    unklar: list
    zu_teuer: int
    ab_preis: int | None
    fast: list

def _position(slot, portionen, reihenfolge, lager, produkte):
    name, menge, *_ = slot
    rest = menge * portionen
    genutzt = []
    for variante in reihenfolge:
        for charge in lager.get(variante, ()):
            if rest == 0:
                break
            teil = min(rest, charge.menge)
            genutzt.append((charge, teil))
            rest -= teil
    p = produkte[name]
    anzahl = (rest + p.packung - 1) // p.packung
    kosten = 0 if not anzahl else None if p.preis is None else anzahl * p.preis
    return Position(name, menge * portionen, tuple(genutzt), rest, anzahl, kosten)

def _summe(positionen):
    if any(p.kosten is None for p in positionen):
        return None
    return sum(p.kosten for p in positionen)

def suchen(produkte, bestand, budget, portionen=1, prioritaet="Günstig", zeit=None, heute=None, ohne_zukauf=False):
    if prioritaet not in PRIORITAETEN or not 1 <= portionen <= 20 or budget < 0:
        raise ValueError("Ungültige Sucheinstellungen.")
    heute = heute or date.today()
    tag = heute.isoformat()
    grenze = (heute + timedelta(days=3)).isoformat()
    lager = {}
    for charge in sorted(bestand, key=lambda c: (c.termin or "9999-12-31", c.id)):
        if charge.termin is None or charge.termin >= tag:
            lager.setdefault(charge.name, []).append(charge)
    def planrang(p):
        if prioritaet == "Bald fällig":
            return (-p.dringend, p.preis)
        if prioritaet == "Vorrat nutzen":
            return (-p.aus_vorrat, p.preis)
        if prioritaet == "Wenig Zukauf":
            return (p.packungen, p.preis, -p.dringend)
        return (p.preis, -p.dringend)

    treffer, unklar, teuer, fast = [], [], [], []
    for rezept in REZEPTE:
        if zeit is not None and rezept.minuten > zeit:
            continue
        optionen = []
        originale = []
        for slot in rezept.zutaten:
            grund = _position(slot, portionen, (slot[0],), lager, produkte)
            originale.append(grund)
            varianten = [slot[0], *(s for s in slot[2:] if s in lager)]
            # Die Optionen eines Rezepts haben disjunkte Zutaten. Jede Charge
            # kann deshalb höchstens an einer Zutatenposition verbraucht werden.
            moeglich = [grund]
            for folge in permutations(varianten):
                pos = _position(slot, portionen, folge, lager, produkte)
                if pos not in moeglich:
                    moeglich.append(pos)
            optionen.append(moeglich)
        plaene = []
        for plan in product(*optionen):
            kosten = _summe(plan)
            dringend = len({c.name for pos in plan for c, _ in pos.genutzt if c.termin and c.termin <= grenze})
            plaene.append(Treffer(rezept, plan, kosten, _summe(originale), dringend, portionen))
        if ohne_zukauf:
            bester = min(plaene, key=lambda p: (p.packungen, -p.aus_vorrat, -p.dringend))
            if bester.packungen == 0:
                treffer.append(bester)
            elif bester.aus_vorrat:
                fast.append(bester)
            continue
        bekannte = [p for p in plaene if p.preis is not None]
        passend = [p for p in bekannte if p.preis <= budget]
        if passend:
            treffer.append(min(passend, key=planrang))
        elif any(p.preis is None for p in plaene):
            unklar.append(next(p for p in plaene if p.preis is None))
        elif bekannte:
            teuer.append(min(p.preis for p in bekannte))
    def rang(p):
        if prioritaet == "Schnell":
            return (p.rezept.minuten, p.preis, -p.dringend, p.rezept.name)
        return (*planrang(p), p.rezept.minuten, p.rezept.name)
    fast.sort(key=lambda p: (p.packungen, -p.aus_vorrat, p.rezept.minuten))
    return Suche(sorted(treffer, key=rang), unklar, len(teuer), min(teuer, default=None), fast[:3])

def wochenplan(produkte, bestand, budget, portionen, tage, heute=None, bevorzugt=()):
    """Plant je ein Gericht pro Tag. Zu- und Abgänge gelten nur in dieser Vorschau."""
    start = heute or date.today()
    lager = {c.id: c for c in bestand}
    naechste_id = max(lager, default=0) + 1
    restbudget = budget
    einkauf, mahlzeiten, verwendet = {}, [], set()
    for offset in range(tage):
        tag = start + timedelta(days=offset)
        suche = suchen(produkte, lager.values(), restbudget, portionen, "Bald fällig", heute=tag)
        if not suche.treffer:
            break
        # Innerhalb des anteiligen Tagesbudgets haben Aufbrauchtermine und
        # Abwechslung Vorrang. Teurere Erstkäufe können mehrere Tage abdecken.
        anteil = restbudget // (tage - offset)
        auswahl = [p for p in suche.treffer if p.preis <= anteil]
        def rang(p):
            vertraut = sum(z.original in bevorzugt for z in p.positionen)
            return (-p.dringend, p.rezept.name in verwendet, -vertraut, p.preis, p.rezept.minuten, p.rezept.name)
        plan = min(auswahl, key=rang) if auswahl else min(suche.treffer, key=lambda p: (p.preis, *rang(p)))
        verwendet.add(plan.rezept.name)
        restbudget -= plan.preis
        bald = sorted({c.name for z in plan.positionen for c, _ in z.genutzt
                       if c.termin and c.termin <= (tag + timedelta(days=3)).isoformat()})
        mahlzeiten.append(dict(tag=tag.isoformat(), name=plan.rezept.name, minuten=plan.rezept.minuten, bald=bald,
                               preis=plan.preis, zutaten=details(plan, produkte), anleitung=plan.rezept.anleitung))
        for pos in plan.positionen:
            for charge, menge in pos.genutzt:
                rest = lager[charge.id].menge - menge
                if rest:
                    lager[charge.id] = Bestand(charge.id, charge.name, rest, charge.termin)
                else:
                    del lager[charge.id]
            if pos.packungen:
                artikel = produkte[pos.original]
                einkauf[artikel.name] = einkauf.get(artikel.name, 0) + pos.packungen
                rest = pos.packungen * artikel.packung - pos.fehlt
                if rest:
                    lager[naechste_id] = Bestand(naechste_id, artikel.name, rest, None)
                    naechste_id += 1
    return dict(mahlzeiten=mahlzeiten, kosten=budget-restbudget,
                einkauf=[dict(name=name, anzahl=n, packung=produkte[name].packung,
                              einheit=produkte[name].einheit, preis=n * produkte[name].preis)
                         for name, n in sorted(einkauf.items())])


def details(p, produkte):
    zeilen = []
    for pos in p.positionen:
        artikel = produkte[pos.original]
        zeilen.append(f"{pos.bedarf} {artikel.einheit} {pos.original}")
        for charge, menge in pos.genutzt:
            ersatz = " · als Ersatz" if charge.name != pos.original else ""
            termin = " · bis " + deutsches_datum(charge.termin) if charge.termin else ""
            zeilen.append(f"   Vorrat · {menge} {artikel.einheit} {charge.name}{ersatz}{termin}")
        if pos.fehlt:
            kosten = euro(pos.kosten) if pos.kosten is not None else "Preis offen"
            zeilen.append(f"   Einkauf · {pos.fehlt} {artikel.einheit} fehlen → {pos.packungen} × {artikel.packung} {artikel.einheit} · {kosten}")
    if p.originalpreis is not None and p.preis is not None and p.originalpreis > p.preis:
        zeilen += ["", f"Mit den Originalzutaten läge der Zukauf bei {euro(p.originalpreis)}. Der Tausch reduziert ihn um {euro(p.originalpreis - p.preis)}."]
    return "\n".join(zeilen)
