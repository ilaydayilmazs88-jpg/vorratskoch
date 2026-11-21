"""Preisvergleiche und bestätigte Übernahmen im Premium-Kochchat."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from secrets import token_urlsafe

from kochhilfe import preissuchbegriff
from kueche import datum, deutsches_datum, euro, ganz, schluessel
from online import GTIN, WARENGRUPPEN, handelskette, preisfilter
from partner import partneransicht, partnerstand

KATALOGNAMEN = {"Tomaten": "Tomate", "Äpfel": "Apfel", "Kartoffeln": "Kartoffel", "Eier": "Ei"}
LAENDER = {"DE": "Deutschland", "AT": "Österreich", "CH": "Schweiz"}


@dataclass
class Einkaufsdialog:
    angebote: dict = field(default_factory=dict)
    packungen: dict = field(default_factory=dict)
    entwurf: dict | None = None
    erwartet: str = ""
    filter: dict = field(default_factory=dict)
    gewaehlt: str = ""

    def treffer(self, angebote=(), packungen=()):
        self.angebote = {token_urlsafe(9): dict(a, nummer=i) for i, a in enumerate(angebote, 1)}
        self.packungen = {token_urlsafe(9): dict(p, nummer=i) for i, p in enumerate(packungen, 1)}
        self.entwurf = None
        self.gewaehlt = ""
        return dict(angebote=[dict(a, id=id) for id, a in self.angebote.items()],
                    packungen=[dict(p, id=id) for id, p in self.packungen.items()])


def nachricht(text, **felder):
    return dict(text=text, modus="Vorratskoch", **felder)


def produktname(q):
    ware = WARENGRUPPEN.get(q.casefold())
    name = ware[1] if ware else q
    return KATALOGNAMEN.get(name, name)


def cent(preis):
    return int((Decimal(str(preis)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def partnerangebote(db, q):
    name = schluessel(produktname(q))
    zeilen = [dict(a, basis="Packung", quelle="Partner-Beispiel", land="DE")
              for a in partnerstand(db)["angebote"] if schluessel(a["name"]) == name]
    return sorted(zeilen, key=lambda a: (a["preis"], a["markt"]))


def oeffentliche_preise(daten, name, basis, filter, packung=None, einheit=None):
    quelle = "Gespeicherte Open-Prices-Meldung" if daten["quelle"] == "gespeicherter Stand" else "Open Prices"
    gueltig = [a for a in daten["preise"] if a["datum"] and a["preis"] is not None]
    guenstigste = sorted(gueltig, key=lambda a: (a["preis"], a["datum"]))[:6]
    return [dict(name=name, basis=basis, packung=packung, einheit=einheit,
                 markt=a.get("kette") or handelskette({"osm_name": a.get("laden")}),
                 filiale=a.get("laden"), ort=a.get("ort"), datum=a["datum"], preis=cent(a["preis"]),
                 land=filter["land"], quelle="Eigene Meldung" if a.get("eigen") else quelle) for a in guenstigste]


def packungsmenge(produkt):
    umrechnung = {"g": (1, "g"), "kg": (1000, "g"), "ml": (1, "ml"), "cl": (10, "ml"),
                  "l": (1000, "ml"), "stk": (1, "Stk"), "stück": (1, "Stk")}
    menge, einheit = produkt.get("menge"), str(produkt.get("einheit") or "").casefold()
    if menge is None or einheit not in umrechnung:
        text = str(produkt.get("pack") or "").casefold().strip()
        treffer = re.fullmatch(r"(?:(\d+)\s*[x×]\s*)?(\d+(?:[,.]\d+)?)\s*(kg|g|ml|cl|l|stk|stück)", text)
        if not treffer:
            return None, None
        menge = Decimal(treffer[2].replace(",", ".")) * int(treffer[1] or 1)
        einheit = treffer[3]
    faktor, einheit = umrechnung[einheit]
    try:
        menge = Decimal(str(menge).replace(",", ".")) * faktor
    except InvalidOperation:
        return None, None
    return (int(menge), einheit) if menge.is_finite() and 0 < menge <= 1000000 and menge == int(menge) else (None, None)


def packung_vergleichen(produkt, filter, dialog, packungspreise):
    menge, einheit = packungsmenge(produkt)
    name = produkt["name"][:80].strip()
    daten = packungspreise(produkt["code"], filter)
    zeilen = oeffentliche_preise(daten, name, "Packung", filter, menge, einheit)
    text = f"Packungspreise für {name} · EAN {produkt['code']} · {suchgebiet(filter)}"
    if not zeilen:
        text += "\nFür diese Packung liegen im gewählten Zeitraum keine Preisbeobachtungen vor."
    return nachricht(text, **dialog.treffer(angebote=zeilen))


def suchgebiet(filter):
    teile = [LAENDER[filter["land"]], filter["stadt"], filter["region"],
             "ab " + deutsches_datum(filter["von"]) if filter["von"] else "",
             "bis " + deutsches_datum(filter["bis"]) if filter["bis"] else ""]
    return " · ".join(dict.fromkeys(t for t in teile if t))


def preise_suchen(q, filter, dialog, db, nur_partner, grundpreise, packungspreise, produktsuche):
    dialog.filter = filter
    dialog.erwartet = ""
    beispiele = partnerangebote(db, q) if filter["land"] == "DE" else []
    if nur_partner:
        text = f"Partner-Beispielangebote für {q} in Deutschland." if beispiele else f"Keine passenden Partner-Beispielangebote für {q}."
        return nachricht(text, **dialog.treffer(angebote=beispiele))
    if q.casefold() in WARENGRUPPEN:
        daten = grundpreise(q, filter)
        preise = oeffentliche_preise(daten, produktname(q), daten["einheit"], filter)
        text = f"{daten['name']} · Günstigste gemeldete Grundpreise · {suchgebiet(filter)}"
        if not preise:
            text += "\nFür diese Filter liegen keine Grundpreismeldungen vor."
        if beispiele:
            text += "\nDie Partner-Beispielangebote darunter gelten pro Packung und dienen der Demo."
        return nachricht(text, **dialog.treffer(angebote=preise + beispiele))
    packungen = produktsuche(q, filter["land"])
    if GTIN.fullmatch(q):
        produkt = packungen[0] if packungen else dict(name="Produkt " + q, code=q)
        return packung_vergleichen(produkt, filter, dialog, packungspreise)
    if packungen:
        text = "Wähle eine Packung für öffentliche Preisbeobachtungen."
    elif beispiele:
        text = "Partner-Beispielangebote für " + produktname(q) + ". Für öffentliche Packungspreise kannst du eine EAN eingeben."
    else:
        text = "Keine passende Packung gefunden. Versuche einen genaueren Namen oder eine EAN."
        dialog.erwartet = "preis"
    return nachricht(text, **dialog.treffer(angebote=beispiele, packungen=packungen[:6]))


def auswahl(text, treffer):
    nummer = re.search(r"(?:#|angebot\s+|packung\s+)(\d{1,2})\b", text)
    if nummer:
        return [id for id, zeile in treffer.items() if zeile["nummer"] == int(nummer[1])]
    zeilen = [id for id, a in treffer.items()
              if re.search(r"(?<!\w)" + re.escape(schluessel(a.get("markt", ""))) + r"(?!\w)", text)]
    if "beispiel" in text:
        zeilen = [id for id in zeilen if treffer[id]["quelle"] == "Partner-Beispiel"]
    return zeilen


def uebernahme_vorbereiten(db, dialog, id, ziel):
    angebot = dialog.angebote.get(id)
    if not angebot or ziel not in {"katalog", "vorrat"}:
        return nachricht("Wähle einen Treffer aus dem letzten Preisvergleich.")
    name = angebot["name"]
    bekannt = next((p for p in db.produkte().values() if schluessel(p.name) == schluessel(name)), None)
    basis = angebot["basis"]
    packung, einheit = angebot["packung"], angebot["einheit"]
    preis = angebot["preis"]
    umrechnen = basis in {"kg", "Stück"}
    if umrechnen:
        einheit = "g" if basis == "kg" else "Stk"
        if not bekannt or bekannt.einheit != einheit:
            return nachricht("Für diesen Grundpreis fehlt eine passende Packungsgröße im Preiskatalog.")
        packung = bekannt.packung
        faktor = 1000 if basis == "kg" else 1
        preis = int((Decimal(angebot["preis"]) * packung / faktor).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if ziel == "katalog" and angebot["land"] == "CH":
        return nachricht("Der Preis ist in CHF angegeben. Dein Preiskatalog verwendet Euro. Du kannst die Menge in den Vorrat übernehmen.")
    if not packung or not einheit or (bekannt and bekannt.einheit != einheit):
        return nachricht("Für diese Packung fehlt eine passende Mengenangabe. Wähle einen Treffer mit bekannter Packungsgröße.")
    name = bekannt.name if bekannt else name
    entwurf = dict(id=token_urlsafe(9), ziel=ziel, name=name, preis=preis, einheit=einheit, menge=packung,
                   markt=angebot["markt"], quelle=angebot["quelle"], bis=angebot.get("bis"),
                   datum=angebot.get("datum"), umgerechnet=umrechnen)
    dialog.entwurf = entwurf
    dialog.gewaehlt = id
    text = f"{name} von {angebot['markt']} in {'deinen Preiskatalog' if ziel == 'katalog' else 'deinen Vorrat'} übernehmen?"
    return nachricht(text, entwurf=entwurf)


def uebernahme_speichern(db, dialog, befehl):
    e = dialog.entwurf
    if not e or befehl.get("id") != e["id"]:
        return nachricht("Diese Übernahme ist nicht mehr offen. Wähle das Angebot erneut.")
    if e["bis"] and e["bis"] < date.today().isoformat():
        dialog.entwurf = None
        return nachricht("Dieses Beispielangebot ist abgelaufen. Starte einen neuen Vergleich.")
    if e["ziel"] == "vorrat":
        db.speichern(e["name"], befehl.get("menge"), e["einheit"], befehl.get("termin"))
        text = f"{ganz(befehl.get('menge'))} {e['einheit']} {e['name']} stehen jetzt in deinem Vorrat."
    else:
        tag = e["datum"] or e["bis"]
        quelle = e["quelle"] + " · " + e["markt"] + (" · " + deutsches_datum(tag) if tag else "")
        if e["umgerechnet"]:
            quelle += " · aus Grundpreis umgerechnet"
        if e["name"] in db.produkte():
            db.preis_setzen(e["name"], e["menge"], e["preis"], quelle=quelle)
        else:
            db.produkt_anlegen(e["name"], e["einheit"], e["menge"], e["preis"], quelle=quelle)
        text = f"{e['name']} steht jetzt mit {euro(e['preis'])} für {e['menge']} {e['einheit']} im Preiskatalog.\nQuelle: {quelle}."
    dialog.entwurf = None
    return nachricht(text, gespeichert=True)


def einkaufsantwort(a, db, dialog, grundpreise, packungspreise, produktsuche):
    befehl = a.get("befehl") or {}
    typ = befehl.get("typ")
    if typ == "uebernehmen":
        return uebernahme_vorbereiten(db, dialog, befehl.get("id"), befehl.get("ziel"))
    if typ == "speichern":
        return uebernahme_speichern(db, dialog, befehl)
    if typ == "packung":
        p = dialog.packungen.get(befehl.get("id"))
        return packung_vergleichen(p, dialog.filter, dialog, packungspreise) if p else nachricht("Wähle eine Packung aus der aktuellen Produktsuche.")

    frage = a.get("frage", "").strip()
    text = schluessel(frage)
    ziel = "katalog" if "preiskatalog" in text else "vorrat" if "vorrat" in text else ""
    uebernahme = re.search(r"\b(?:nimm|nehm(?:e|en)?|packe?|übernimm|übernehmen|speicher(?:e|n)?|trage?|füge|hinzufügen)\b", text)
    if (uebernahme and ziel) or (uebernahme and "angebot" in text) or (ziel and "auch in" in text and dialog.gewaehlt):
        ids = auswahl(text, dialog.angebote)
        if not ids and "auch in" in text and dialog.gewaehlt:
            ids = [dialog.gewaehlt]
        if len(ids) == 1 and ziel and not ("preiskatalog" in text and "vorrat" in text):
            return uebernahme_vorbereiten(db, dialog, ids[0], ziel)
        if dialog.angebote:
            auswahl_liste = [dict(dialog.angebote[id], id=id) for id in ids or dialog.angebote]
            return nachricht("Wähle den gewünschten Treffer und das Ziel. Du kannst auch die Nummer nennen, etwa „Angebot 2 in den Vorrat“.",
                             angebote=auswahl_liste)
        return nachricht("Vergleiche zuerst ein Produkt, damit ich ein Angebot zuordnen kann.")
    if re.search(r"\bpackung\s+\d+", text):
        ids = auswahl(text, dialog.packungen)
        return packung_vergleichen(dialog.packungen[ids[0]], dialog.filter, dialog, packungspreise) if ids else nachricht("Ich finde diese Packung in der letzten Suche nicht.")
    if re.search(r"\bvorrat\b", text) and re.search(r"\b(?:was|welche\w*|zeige?|liste|inhalt)\b", text) and not re.search(r"koch|rezept|gericht|essen|aufbrauch", text):
        waren = db.produkte()
        vorrat = [f"• {b.menge} {waren[b.name].einheit} {b.name}" + (f" · bis {deutsches_datum(b.termin)}" if b.termin else "")
                  for b in db.bestand()]
        return nachricht("Das hast du im Vorrat:\n" + "\n".join(vorrat) if vorrat else "Dein Vorrat ist leer.")
    if "preiskatalog" in text and not re.search(r"wochenplan|einkaufsliste", text):
        zeilen = [f"• {p.name} · {p.packung} {p.einheit} · {euro(p.preis) if p.preis is not None else 'Preis offen'}"
                  for p in db.produkte().values()]
        return nachricht("Hier sind deine Richtpreise.", katalog=zeilen)
    if re.search(r"wochenplan|essensplan|einkaufsliste", text):
        return None

    suchbegriff = preissuchbegriff(frage, db.produkte(), WARENGRUPPEN)
    prefix = re.match(r"(?:vergleich\w*\s+(?:mir\s+)?(?:partner)?angebote?\s+für|(?:partner)?angebote?\s+für)\s+(.+)", frage, re.I)
    if prefix:
        suchbegriff = prefix[1].strip(".?! ")[:80]
    if not suchbegriff and re.search(r"(?:angebote.*(?:einkäuf|für mich)|meine angebote)", text):
        tipps = partneransicht(db, beispiel=a.get("beispiel") is True)["tipps"][:5]
        zeilen = [dict(t, basis="Packung", quelle="Partner-Beispiel", land="DE") for t in tipps]
        return nachricht("Passende Beispielangebote für deine Einkaufshistorie." if zeilen else "Erfasse Käufe an zwei verschiedenen Tagen, um persönliche Angebote zu sehen.",
                         **dialog.treffer(angebote=zeilen))
    if not suchbegriff and dialog.erwartet:
        suchbegriff = frage[:80]
    if suchbegriff:
        filter = preisfilter(a.get("preisfilter"))
        return preise_suchen(suchbegriff, filter, dialog, db, "partnerangebot" in text or "beispielangebot" in text,
                             grundpreise, packungspreise, produktsuche)
    if suchbegriff == "":
        dialog.erwartet = "preis"
        return nachricht("Für welches Produkt soll ich die Preise vergleichen? Nenne mir den Produktnamen oder die EAN.")
    return None
