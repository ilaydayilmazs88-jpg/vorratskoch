"""Lokale Browser-GUI. SQLite und sämtliche Suchberechnungen laufen in Python."""
import argparse
import json
from collections import OrderedDict
from hashlib import sha256
import mimetypes
import os
import re
import secrets
import sqlite3
import threading
from time import monotonic
import webbrowser
from datetime import datetime
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import Request, urlopen

from assistent import antwort, modellstatus
from kochhilfe import lokal_antwort
from kochchat import Einkaufsdialog, einkaufsantwort
from kueche import Speicher, suchen, details, ganz, geld, datum, datenpfad
from katalog import REZEPTE
from online import (DISCOUNTER, GTIN, WARENGRUPPEN, laden as online_laden, lose_preise, mahlzeit, ortsangaben,
                    preis_passt, preisfilter, preise_vergleichen, produkte_suchen, rezeptsuche)
from rezept_import import online_rezept, quelladresse
from partner import (PREMIUM_PREIS, PRUEFINTERVALL, einkauf_speichern, einkaufsplan,
                     partneransicht, partnerstand, planantwort)

PROJEKT = Path(__file__).resolve().parent
WEB = PROJEKT / "web"
PITCH_DECK = PROJEKT / "pitch-deck"
CODESPACES_PORT = 8000
TOKEN = secrets.token_urlsafe(32)
CHAT_LOCK = threading.Lock()
CHATS = OrderedDict()


def merkdaten(db, tabelle="merkliste"):
    sql = "SELECT rezept, daten FROM rezept_sammlung" if tabelle == "rezept_sammlung" else "SELECT rezept, daten FROM merkliste"
    return {key: json.loads(data) if data else None
            for key, data in db.db.execute(sql)}


def rezeptlink(db, a):
    url = a["url"].strip()
    name = a["name"].strip()
    try:
        teile = urlsplit(url)
        gueltig = (teile.scheme == "https" and teile.hostname and "." in teile.hostname
                   and not (teile.username or teile.password) and all(not z.isspace() for z in url))
    except ValueError:
        gueltig = False
    if not gueltig or not 1 <= len(name) <= 120 or len(url) > 2000:
        raise ValueError("Bitte einen Rezeptnamen und einen gültigen HTTPS-Rezeptlink eingeben.")
    url = teile._replace(fragment="").geturl()
    id = "link-" + sha256(url.encode()).hexdigest()[:20]
    rezept = {"idMeal": id, "strMeal": name, "strInstructions": a.get("notiz", "").strip()[:1500],
              "quellURL": url, "quellname": teile.hostname, "typ": "rezeptlink"}
    with db.db:
        db.db.execute("INSERT OR REPLACE INTO merkliste VALUES (?,?)",
                      ("meal:" + id, json.dumps(rezept, ensure_ascii=False)))
    return merkdaten(db)


def meal_kopie(id, kopie):
    """Speichert sichtbare Rezeptdetails auch bei einem späteren Provider-Ausfall."""
    if not isinstance(kopie, dict) or kopie.get("idMeal") != id:
        return None
    felder = {"strMeal": 180, "strMealThumb": 600, "strArea": 60, "strCategory": 60,
              "strInstructions": 14000}
    for n in range(1, 21):
        felder[f"strIngredient{n}"] = 160
        felder[f"strMeasure{n}"] = 160
    meal = {k: kopie[k][:limit] for k, limit in felder.items() if isinstance(kopie.get(k), str)}
    return {"idMeal": id, **meal} if meal.get("strMeal") and meal.get("strInstructions") else None


def rezept_speichern(db, a, sammlung=False):
    key = a["key"]
    speichern = a["merken"]
    data = None
    if key.startswith("budget:"):
        if key[7:] not in {r.name for r in REZEPTE}:
            raise ValueError("Rezept nicht gefunden.")
    elif re.fullmatch(r"meal:(?:[0-9]{1,12}|(?:link|import)-[0-9a-f]{20})", key):
        if speichern:
            id = key[5:]
            data = merkdaten(db, "rezept_sammlung").get(key) or merkdaten(db).get(key)
            if not data and id.startswith("import-"):
                kopie = a.get("daten") or {}
                url = quelladresse(kopie.get("quellURL", ""))
                if id != "import-" + sha256(url.encode()).hexdigest()[:20]:
                    raise ValueError("Die Rezeptadresse passt nicht zur Vorschau.")
                data = dict(idMeal=id, typ="import", quellURL=url, quellname=urlsplit(url).hostname,
                            strMeal=str(kopie["strMeal"])[:180], strInstructions=str(kopie["strInstructions"])[:16000],
                            zutaten=[str(z)[:240] for z in kopie["zutaten"][:60]],
                            bild=str(kopie.get("bild", ""))[:700], portionen=str(kopie.get("portionen", ""))[:90])
            if not data and id.isdecimal():
                lokal = json.loads((WEB / "entdecken.json").read_text(encoding="utf-8"))
                data = next((m for m in lokal if m["idMeal"] == id), None) or meal_kopie(id, a.get("daten")) or mahlzeit(id)
            if not data:
                raise ValueError("Rezept nicht gefunden. Öffne die Suche erneut.")
    else:
        raise ValueError("Ungültiges Rezept.")
    tabelle = "rezept_sammlung" if sammlung else "merkliste"
    with db.db:
        if speichern:
            db.db.execute(f"INSERT OR REPLACE INTO {tabelle} VALUES (?,?)",
                          (key, json.dumps(data, ensure_ascii=False) if data else None))
        else:
            db.db.execute(f"DELETE FROM {tabelle} WHERE rezept=?", (key,))
    return merkdaten(db, tabelle)


def rezept_treffer(q):
    q = q.strip()[:80]
    def deutsch():
        if not q:
            return []
        try:
            rows = online_laden("https://www.ilaams.de/wp-json/wp/v2/search",
                                search=q, subtype="post", per_page=12)
            links = list(dict.fromkeys(r["url"] for r in rows))
        except (OSError, ValueError, KeyError, TypeError):
            links = []
        def pruefen(url):
            try:
                return online_rezept(url)
            except (OSError, ValueError):
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            return [r for r in pool.map(pruefen, links) if r]

    with ThreadPoolExecutor(max_workers=2) as pool:
        web = pool.submit(deutsch)
        try:
            meals = rezeptsuche(q)
        except (OSError, ValueError):
            meals = []
        return web.result() + [r for r in meals if r.get("strIngredient1") and r.get("strInstructions")]


def preisnotizen(db, code=None):
    abfrage = "SELECT id, code, name, pack, preis, datum, laden, ort, land, region FROM preisnotiz"
    rows = db.db.execute(abfrage + " WHERE code=?", (code,)) if code else db.db.execute(abfrage)
    return [dict(id=id, code=gtin, name=name, pack=pack, preis=preis/100,
                 datum=tag, laden=laden, ort=ort, land=land, region=region, eigen=True)
            for id, gtin, name, pack, preis, tag, laden, ort, land, region in rows]


def gespeicherte_grundpreise(db):
    return {ware: json.loads(daten) for ware, daten in db.db.execute("SELECT ware,daten FROM grundpreis_merkliste")}


def preisstand():
    return json.loads((WEB / "preisstand.json").read_text(encoding="utf-8"))


def passende_snapshot_preise(zeilen, filter):
    result = []
    for zeile in zeilen:
        region = zeile.get("region") or ortsangaben({
            "osm_display_name": zeile.get("adresse"), "osm_address_city": zeile.get("ort"),
            "osm_address_country_code": zeile.get("land", "DE"),
        })["region"]
        fund = dict(zeile, region=region)
        if preis_passt(fund, filter):
            result.append(fund)
    return result


def grundpreisvergleich(q, filter):
    ware = WARENGRUPPEN.get(q.strip().casefold())
    if not ware:
        return None
    _, name, _, einheit = ware
    abruf_fehler = False
    try:
        vergleich = lose_preise(q, filter)
        if vergleich["preise"]:
            return dict(vergleich, quelle="online", abruf_fehler=False)
    except OSError:
        abruf_fehler = True
    key = {"Äpfel": "apfel", "Tomaten": "tomaten"}.get(name)
    snapshot = preisstand()["grundpreise"].get(key, {})
    zeilen = passende_snapshot_preise(snapshot.get("preise", []), filter)
    return dict(name=name, einheit=einheit, preise=zeilen, quelle="gespeicherter Stand" if zeilen else "online",
                ketten=DISCOUNTER if filter["land"] == "DE" else (), abruf_fehler=abruf_fehler)


def packungspreisvergleich(code, filter):
    abruf_fehler = False
    try:
        zeilen = preise_vergleichen(code, filter)
        if zeilen:
            return dict(preise=zeilen, quelle="online", abruf_fehler=False)
    except OSError:
        abruf_fehler = True
    snapshot = preisstand()["beobachtungen"].get(code, [])
    zeilen = passende_snapshot_preise(snapshot, filter)
    return dict(preise=zeilen, quelle="gespeicherter Stand" if zeilen else "online", abruf_fehler=abruf_fehler)


def chat_produkte(q, land):
    try:
        online = produkte_suchen(q, nur_deutsch=True, land=land)
        if online:
            return online
    except (OSError, ValueError, KeyError):
        pass
    if land != "DE":
        return []
    return [p for p in preisstand()["produkte"] if p.get("deutsch")
            and (p["code"] == q if GTIN.fullmatch(q) else q.casefold() in p["name"].casefold())]


def chat_packungspreise(db, code, filter):
    daten = packungspreisvergleich(code, filter)
    eigene = [n for n in preisnotizen(db, code) if preis_passt(n, filter)]
    return dict(daten, preise=daten["preise"] + eigene)


def apfel_top3(db, filter, aktualisieren=False):
    vergleich = grundpreisvergleich("Apfel", filter)
    if (aktualisieren and vergleich["quelle"] != "online") or (vergleich["abruf_fehler"] and not vergleich["preise"]):
        raise ValueError("Der Abruf ist gerade nicht verfügbar. Gespeicherte Meldungen bleiben erhalten.")
    ketten = {}
    neueste_zuerst = sorted(vergleich["preise"], key=lambda p: p["datum"], reverse=True)
    for zeile in sorted(neueste_zuerst, key=lambda p: p["preis"]):
        name = zeile.get("kette") or zeile["laden"]
        if name:
            ketten.setdefault(name, zeile)
    if not ketten:
        raise ValueError("Für diese Auswahl sind keine Apfelpreise verfügbar.")
    daten = dict(top3=list(ketten.values())[:3], quelle=vergleich["quelle"],
                 aktualisiert=datetime.now().astimezone().isoformat(), filter=filter)
    with db.db:
        db.db.execute("INSERT OR REPLACE INTO grundpreis_merkliste VALUES (?,?)",
                      ("apfel", json.dumps(daten, ensure_ascii=False)))
    return daten


def preisnotiz_speichern(db, a):
    code = a["code"].strip()
    name = a["name"].strip()
    ladenname = a["laden"].strip()
    tag = datum(a["datum"])
    if not GTIN.fullmatch(code) or not name or not ladenname or not tag:
        raise ValueError("EAN, Produktname, Laden und Datum werden benötigt.")
    ort = preisfilter(dict(land=a.get("land", "DE"), stadt=a.get("ort"), region=a.get("region")))
    daten = (code, name[:100], a.get("pack", "").strip()[:48], geld(a["preis"]),
             tag, ladenname[:100], ort["stadt"], ort["land"], ort["region"])
    with db.db:
        if a.get("id"):
            n = db.db.execute("UPDATE preisnotiz SET code=?,name=?,pack=?,preis=?,datum=?,laden=?,ort=?,land=?,region=? WHERE id=?",
                              (*daten, int(a["id"])))
            if n.rowcount != 1:
                raise ValueError("Dieser Preiseintrag existiert nicht mehr.")
        else:
            db.db.execute("INSERT INTO preisnotiz (code,name,pack,preis,datum,laden,ort,land,region) VALUES (?,?,?,?,?,?,?,?,?)", daten)

def laden(url):
    req = Request(url, headers={"User-Agent": "BudgetRestekueche-Uni/2.0 (educational prototype)"})
    with urlopen(req, timeout=12) as r:
        return json.load(r)

def preisfunde(code=""):
    params = dict(location__osm_address_country_code="DE", type="PRODUCT", currency="EUR", order_by="-id", size=100)
    if code:
        params["product_code"] = code
    def seite(n):
        url = "https://prices.openfoodfacts.org/api/v1/prices?" + urlencode({**params, "page": n})
        return laden(url)["items"]
    if code:
        rows = seite(1)
    else:
        with ThreadPoolExecutor(max_workers=3) as pool:
            rows = [r for gruppe in pool.map(seite, range(1, 7)) for r in gruppe]
    result = []
    for r in rows:
        p, ort = r.get("product") or {}, r.get("location") or {}
        if ort.get("osm_address_country_code") == "DE" and p.get("product_name") and r.get("date") and (not code or r["product_code"] == code):
            result.append(dict(name=p["product_name"], code=r["product_code"], preis=r["price"], datum=r["date"],
                               laden=ort.get("osm_name"), ort=ort.get("osm_address_city"), pack=p.get("quantity"), id=r["id"]))
    return result

def operation(route, a, db):
    if route == "daten":
        return dict(produkte=[asdict(p) for p in db.produkte().values()], bestand=[asdict(b) for b in db.bestand()],
                    rezepte=[asdict(r) for r in REZEPTE], merkliste=merkdaten(db), preisnotizen=preisnotizen(db),
                    sammlung=merkdaten(db, "rezept_sammlung"), profil=db.profil(), kochvorgaben=db.kochvorgaben(),
                    version=13, premium_preis=PREMIUM_PREIS, grundpreislisten=gespeicherte_grundpreise(db),
                    preisquellen=dict(db.db.execute("SELECT name, hinweis FROM katalog_preisquelle")),
                    aufrufe=dict(db.db.execute("SELECT rezept, anzahl FROM rezeptaufruf")))
    if route == "profil":
        return db.profil_speichern(a["name"])
    if route == "premium-test":
        return db.premium_setzen(a["aktiv"])
    if route == "ollama-status":
        if not db.profil()["premium"]:
            raise ValueError("Das optionale Sprachmodell gehört zum Premium-Test.")
        return modellstatus(a["modell"])
    if route == "partnerangebote":
        return partneransicht(db, a.get("aktualisieren") is True, a.get("beispiel") is True)
    if route in {"einkauf-speichern", "einkauf-entfernen"}:
        if not db.profil()["premium"]:
            raise ValueError("Aktiviere den Premium-Test für deine Einkaufshistorie.")
        if route == "einkauf-speichern":
            einkauf_speichern(db, a)
        else:
            with db.db:
                db.db.execute("DELETE FROM einkauf WHERE id=?", (ganz(a["id"], "Eintrag", 2**63 - 1),))
        return partneransicht(db)
    if route == "wochenplan":
        if not db.profil()["premium"]:
            raise ValueError("Aktiviere den kostenlosen Premium-Test für den Wochenplan.")
        return einkaufsplan(db, geld(a["budget"]), ganz(a["portionen"], "Portionen", 20),
                           ganz(a["tage"], "Tage", 7), a.get("beispiel") is True)
    if route == "speichern":
        db.speichern(a["name"], a["menge"], a["einheit"], a["termin"], a.get("id"),
                     packung=a.get("packung"), preis=a.get("preis"))
    elif route == "entfernen":
        db.entfernen(int(a["id"]))
    elif route == "preis":
        db.preis_setzen(a["name"], a["packung"], geld(a["preis"]) if a["preis"] != "" else None)
    elif route == "produkt-anlegen":
        db.produkt_anlegen(a["name"], a["einheit"], a["packung"], geld(a["preis"]) if a["preis"] != "" else None)
    elif route == "preisnotiz":
        preisnotiz_speichern(db, a)
        return preisnotizen(db)
    elif route == "preisnotiz-entfernen":
        with db.db:
            db.db.execute("DELETE FROM preisnotiz WHERE id=?", (int(a["id"]),))
        return preisnotizen(db)
    elif route == "preis-produkte":
        land = preisfilter(dict(land=a.get("land", "DE")))["land"]
        return produkte_suchen(a["q"], nur_deutsch=a.get("nur_deutsch") is True, land=land)
    elif route == "preis-vergleich":
        code = a["code"]
        return packungspreisvergleich(code, preisfilter(a.get("filter")))
    elif route == "preis-lose":
        return grundpreisvergleich(a["q"], preisfilter(a.get("filter")))
    elif route == "apfel-top3":
        return apfel_top3(db, preisfilter(a.get("filter")), aktualisieren=a.get("aktualisieren") is True)
    elif route == "rezeptlink":
        return rezeptlink(db, a)
    elif route == "import-vorschau":
        return online_rezept(a["url"])
    elif route == "ins-kochbuch":
        return rezept_speichern(db, a, sammlung=True)
    elif route == "rezeptaufruf":
        key = a["key"]
        if not (re.fullmatch(r"meal:(?:[0-9]{1,12}|(?:link|import)-[0-9a-f]{20})", key) or key in {"budget:" + r.name for r in REZEPTE}):
            raise ValueError("Ungültiges Rezept.")
        with db.db:
            db.db.execute("INSERT INTO rezeptaufruf VALUES (?,1) ON CONFLICT(rezept) DO UPDATE SET anzahl=anzahl+1", (key,))
            return db.db.execute("SELECT anzahl FROM rezeptaufruf WHERE rezept=?", (key,)).fetchone()[0]
    elif route == "merken":
        return rezept_speichern(db, a)
    elif route == "suche":
        katalog = db.produkte()
        bestand = db.bestand()
        budget, portionen = geld(a["budget"]), ganz(a["portionen"], "Portionen", 20)
        s = suchen(katalog, bestand, budget, portionen, a["prioritaet"],
                   ganz(a["zeit"], "Zeitlimit", 1440) if a.get("zeit") else None,
                   ohne_zukauf=a.get("ohne_zukauf") is True)
        if a.get("vorgaben_merken") is True and not a.get("ohne_zukauf"):
            with db.db:
                db.db.execute("UPDATE profil SET budget=?, portionen=? WHERE id=1", (budget, portionen))
        return dict(gerichte=[dict(name=p.rezept.name, minuten=p.rezept.minuten, preis=p.preis,
                                   originalpreis=p.originalpreis, dringend=p.dringend,
                                   aus_vorrat=p.aus_vorrat, packungen=p.packungen, portionen=p.portionen,
                                   einkauf=[dict(name=z.original, anzahl=z.packungen, kosten=z.kosten,
                                                 groesse=katalog[z.original].packung, einheit=katalog[z.original].einheit)
                                            for z in p.positionen if z.packungen],
                                   verbrauch=[dict(name=c.name, menge=menge, einheit=katalog[c.name].einheit,
                                                   ersatz_fuer=z.original if c.name != z.original else None)
                                              for z in p.positionen for c, menge in z.genutzt],
                                   zutaten=details(p,katalog), anleitung=p.rezept.anleitung) for p in s.treffer+s.unklar],
                    ab=s.ab_preis, teuer=s.zu_teuer, vorrat=len(bestand), vorgaben=db.kochvorgaben(),
                    fast=[dict(name=p.rezept.name, zutaten=[position.original for position in p.positionen if position.fehlt])
                          for p in s.fast])
    elif route == "rezepte":
        return rezept_treffer(a["q"])
    elif route == "produkt":
        code=a["code"]
        if not re.fullmatch(r"(?:\d{8}|\d{12,14})", code):
            raise ValueError("Bitte einen Produktcode mit 8, 12, 13 oder 14 Ziffern verwenden.")
        p=laden(f"https://world.openfoodfacts.org/api/v2/product/{code}.json?fields=product_name_de,product_name,quantity,product_quantity,product_quantity_unit").get("product") or {}
        return p
    elif route == "preisfunde":
        return preisfunde(a.get("code",""))
    elif route == "chat":
        if not db.profil()["premium"]:
            raise ValueError("Der Kochassistent ist mit Premium verfügbar.")
        session = a["session"]
        with CHAT_LOCK:
            if session not in CHATS:
                CHATS[session] = dict(einkauf=Einkaufsdialog(), historie=[], zustand=None)
            CHATS.move_to_end(session)
            if len(CHATS) > 32:
                CHATS.popitem(last=False)
            chat = CHATS[session]
            antwort_einkauf = einkaufsantwort(a, db, chat["einkauf"], grundpreisvergleich,
                                             lambda code, filter: chat_packungspreise(db, code, filter), chat_produkte)
            if antwort_einkauf:
                return antwort_einkauf
            frage = a["frage"].casefold()
            if re.search(r"wochenplan|essensplan|einkaufsliste", frage):
                budget = re.search(r"(\d+(?:[,.]\d{1,2})?)\s*(?:€|euro\b)", frage)
                personen = re.search(r"(\d+)\s*(?:portion|person)", frage)
                tage = re.search(r"(\d+)\s*tag", frage)
                n = ganz(tage[1], "Tage", 7) if tage else 7 if "woche" in frage else 1
                limit = geld(budget[1] if budget else a["budget"]) * (n if not budget else 1)
                portionen = ganz(personen[1] if personen else a["portionen"], "Portionen", 20)
                plan = einkaufsplan(db, limit, portionen, n, a.get("beispiel") is True)
                return dict(text=planantwort(plan).split("\n", 1)[0], modus="Einkaufsassistent", plan=plan, tage=n)
            start = dict(budget=geld(a["budget"]), portionen=ganz(a["portionen"], "Portionen", 20),
                         prioritaet=a["prioritaet"], zeit=ganz(a["zeit"]) if a.get("zeit") else None)
            historie, zustand = chat["historie"], chat["zustand"] or start
            produkte, bestand = db.produkte(), db.bestand()
            if a.get("ollama"):
                try:
                    text, msgs, neu, _ = antwort(a["frage"], a["modell"], historie, zustand, produkte, bestand)
                    chat.update(historie=(historie + msgs)[-30:], zustand=neu)
                    return dict(text=text, modus="Ollama")
                except (ValueError, OSError):
                    pass
            text, neu = lokal_antwort(a["frage"], zustand, produkte, bestand)
            chat["zustand"] = neu
            return dict(text=text, modus="Vorratskoch", modellfehler=bool(a.get("ollama")))
    else:
        raise ValueError("Unbekannte Aktion.")
    return True

class Handler(BaseHTTPRequestHandler):
    def ausgabe(self, body, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Cache-Control", "no-store" if mime.startswith(("text/", "application/json")) else "private, max-age=3600")
        self.end_headers()
        self.wfile.write(body)

    def lokal(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        if host == f"127.0.0.1:{port}":
            return True
        weiterleitung = self.server.codespaces_host
        return bool(weiterleitung and host in {f"localhost:{port}", weiterleitung, f"{weiterleitung}:443"})

    def do_GET(self):
        if not self.lokal():
            return self.send_error(403)
        pfad = unquote(urlsplit(self.path).path).lstrip("/")
        if "\x00" in pfad:
            return self.send_error(404)
        if pfad == "pitch-deck":
            self.send_response(308)
            self.send_header("Location", "/pitch-deck/")
            self.end_headers()
            return
        if pfad == "README.md":
            return self.ausgabe((PROJEKT / "README.md").read_bytes(), "text/plain; charset=utf-8")
        basis = WEB
        if pfad.startswith("pitch-deck/"):
            basis = PITCH_DECK
            pfad = pfad.removeprefix("pitch-deck/")
        p = (basis / (pfad or "index.html")).resolve()
        if basis not in p.parents or not p.is_file():
            return self.send_error(404)
        data = p.read_bytes()
        if basis == WEB and p.name == "index.html":
            data = data.replace(b"__TOKEN__", TOKEN.encode())
        self.ausgabe(data, mimetypes.guess_type(p.name)[0] or "application/octet-stream")

    def do_POST(self):
        if not self.lokal() or self.headers.get("X-Kueche") != TOKEN:
            return self.send_error(403)
        try:
            n=int(self.headers.get("Content-Length",0))
            if not 0<n<64000:
                raise ValueError("Anfrage zu groß oder leer.")
            args=json.loads(self.rfile.read(n))
            db=Speicher(datenpfad())
            with closing(db.db):
                val=operation(self.path.removeprefix("/api/"),args,db)
            self.ausgabe(json.dumps(val).encode(), "application/json")
        except Exception as exc:
            self.ausgabe(json.dumps({"error":str(exc)}).encode(),"application/json",400)

class KuechenServer(ThreadingHTTPServer):
    naechste_pruefung = 0
    codespaces_host = None

    def service_actions(self):
        if monotonic() < self.naechste_pruefung:
            return
        self.naechste_pruefung = monotonic() + PRUEFINTERVALL.total_seconds()
        try:
            db = Speicher(datenpfad())
            with closing(db.db):
                partnerstand(db)
        except (OSError, sqlite3.Error):
            self.naechste_pruefung = monotonic() + 60


def main(*, codespaces_host=None):
    port = CODESPACES_PORT if codespaces_host else 0
    with KuechenServer(("127.0.0.1", port), Handler) as server:
        server.codespaces_host = codespaces_host
        if codespaces_host:
            print(f"Vorratskoch: https://{codespaces_host}/", flush=True)
            print(f"Pitch Deck: https://{codespaces_host}/pitch-deck/", flush=True)
        else:
            url = f"http://127.0.0.1:{server.server_port}/"
            print(url, flush=True)
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Vorratskoch im Browser starten.")
    parser.add_argument("--codespaces", action="store_true", help="Port 8000 für GitHub Codespaces öffnen.")
    args = parser.parse_args()
    host = None
    if args.codespaces:
        name = os.environ.get("CODESPACE_NAME", "")
        domain = os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "")
        if (os.environ.get("CODESPACES") != "true" or not re.fullmatch(r"[a-z0-9-]+", name)
                or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", domain)):
            parser.error("--codespaces in einem GitHub Codespace mit Portweiterleitung starten.")
        host = f"{name}-{CODESPACES_PORT}.{domain}"
    main(codespaces_host=host)
