"""Simulierte Partnerangebote und personalisierte Einkaufsplanung."""
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import json

from katalog import PRODUKTE
from kueche import Bestand, datum, euro, ganz, wochenplan

PARTNER = ("Lidl", "REWE", "EDEKA")
PREMIUM_PREIS = 399
PRUEFINTERVALL = timedelta(minutes=15)
DEMO_PREISE = {
    "Ei": (145, 155, 149), "Spinat": (125, 119, 129), "Tomate": (129, 139, 119),
    "Naturjoghurt": (89, 95, 99), "Couscous": (79, 85, 89), "Reis": (119, 125, 109),
    "Nudeln": (69, 79, 75), "Kartoffel": (149, 159, 169), "Karotte": (99, 95, 89),
    "Haferflocken": (65, 59, 69), "Milch": (85, 89, 95), "Rote Linsen": (139, 149, 145),
    "Passierte Tomaten": (75, 69, 79), "Feta": (169, 159, 179), "Brokkoli": (149, 155, 139),
}


def beispielangebote(heute):
    montag = heute - timedelta(days=heute.weekday())
    sonntag = montag + timedelta(days=6)
    wechsel = montag.isocalendar().week % len(PARTNER)
    return [dict(name=name, markt=markt, packung=packung, einheit=einheit,
                 preis=DEMO_PREISE[name][(index + wechsel) % len(PARTNER)],
                 von=montag.isoformat(), bis=sonntag.isoformat())
            for name, einheit, packung, _ in PRODUKTE if name in DEMO_PREISE
            for index, markt in enumerate(PARTNER)]


def partnerstand(db, aktualisieren=False, jetzt=None):
    jetzt = jetzt or datetime.now(timezone.utc)
    heute = jetzt.astimezone().date()
    zeile = db.db.execute("SELECT geprueft, angebote FROM partnerstand WHERE id=1").fetchone()
    if zeile and not aktualisieren:
        geprueft = datetime.fromisoformat(zeile[0])
        if geprueft.astimezone().date() == heute and timedelta(0) <= jetzt - geprueft < PRUEFINTERVALL:
            return dict(geprueft=zeile[0], angebote=json.loads(zeile[1]), partner=PARTNER)
    angebote = beispielangebote(heute)
    zeit = jetzt.isoformat()
    with db.db:
        db.db.execute("""INSERT INTO partnerstand VALUES (1, ?, ?)
                         ON CONFLICT(id) DO UPDATE SET geprueft=excluded.geprueft, angebote=excluded.angebote
                         WHERE excluded.geprueft >= partnerstand.geprueft""", (zeit, json.dumps(angebote)))
    return dict(geprueft=zeit, angebote=angebote, partner=PARTNER)


def einkauf_speichern(db, daten, heute=None):
    heute = heute or date.today()
    name = daten.get("name")
    tag = datum(daten.get("tag") or "")
    markt = daten.get("markt", "")
    if name not in db.produkte() or not tag or tag > heute.isoformat() or markt not in ("", *PARTNER):
        raise ValueError("Wähle ein Produkt, einen Händler und ein Kaufdatum bis heute.")
    anzahl = ganz(daten.get("anzahl"), "Packungen", 100)
    with db.db:
        db.db.execute("INSERT INTO einkauf (name, tag, anzahl, markt) VALUES (?,?,?,?)", (name, tag, anzahl, markt))


def einkaufshistorie(db, heute, beispiel=False):
    if beispiel:
        return [dict(id=None, name=name, tag=(heute - timedelta(days=t)).isoformat(), anzahl=1, markt=markt)
                for t, markt in ((4, "Lidl"), (11, "REWE"), (18, "EDEKA"))
                for name in ("Milch", "Nudeln", "Haferflocken", "Tomate")]
    return [dict(id=id, name=name, tag=tag, anzahl=anzahl, markt=markt)
            for id, name, tag, anzahl, markt in db.db.execute(
                """SELECT id, name, tag, anzahl, markt FROM einkauf WHERE tag BETWEEN ? AND ?
                   ORDER BY tag DESC, id DESC""", ((heute - timedelta(days=59)).isoformat(), heute.isoformat()))]


def beispielvorrat(heute):
    bald = (heute + timedelta(days=1)).isoformat()
    return [Bestand(1, "Ei", 2, None), Bestand(2, "Spinat", 100, bald),
            Bestand(3, "Naturjoghurt", 60, None), Bestand(4, "Tomate", 120, bald)]


def einkaufstage(historie):
    return Counter(name for name, _ in {(k["name"], k["tag"]) for k in historie})


def passende_angebote(produkte, angebote, heute):
    tag = heute.isoformat()
    gueltig = [a for a in angebote if a["markt"] in PARTNER and a["von"] <= tag <= a["bis"]
               and a["name"] in produkte
               and (a["packung"], a["einheit"]) == (produkte[a["name"]].packung, produkte[a["name"]].einheit)]
    beste = {}
    for a in sorted(gueltig, key=lambda a: (a["preis"], a["markt"])):
        p = produkte[a["name"]]
        if p.preis is None or a["preis"] < p.preis:
            beste.setdefault(p.name, a)
    return beste


def empfehlungen(produkte, bestand, beste, historie, heute):
    vorrat = Counter()
    for charge in bestand:
        if not charge.termin or charge.termin >= heute.isoformat():
            vorrat[charge.name] += charge.menge
    tipps = []
    for name, tage in einkaufstage(historie).most_common():
        if tage < 2 or name not in beste:
            continue
        p, a = produkte[name], beste[name]
        if p.preis is None:
            continue
        tipps.append(dict(a, einkaufstage=tage, vorrat=vorrat[name], knapp=vorrat[name] < p.packung,
                          ersparnis=p.preis - a["preis"]))
    return sorted(tipps, key=lambda a: (not a["knapp"], -a["einkaufstage"], -a["ersparnis"], a["name"]))


def partneransicht(db, aktualisieren=False, beispiel=False):
    stand = partnerstand(db, aktualisieren)
    historie, tipps, vorrat = [], [], []
    if db.profil()["premium"]:
        heute = date.today()
        katalog = db.produkte()
        vorrat = beispielvorrat(heute) if beispiel else []
        historie = einkaufshistorie(db, heute, beispiel)
        beste = passende_angebote(katalog, stand["angebote"], heute)
        tipps = empfehlungen(katalog, vorrat if beispiel else db.bestand(), beste, historie, heute)
    return dict(stand, historie=historie, tipps=tipps,
                beispielvorrat=[dict(name=b.name, menge=b.menge, termin=b.termin, einheit=katalog[b.name].einheit)
                                for b in vorrat])


def einkaufsplan(db, budget, portionen, tage, beispiel=False):
    heute = date.today()
    katalog = db.produkte()
    bestand = beispielvorrat(heute) if beispiel else db.bestand()
    stand = partnerstand(db)
    beste = passende_angebote(katalog, stand["angebote"], heute)
    historie = einkaufshistorie(db, heute, beispiel)
    bevorzugt = {name for name, anzahl in einkaufstage(historie).items() if anzahl >= 2}
    preise = {name: replace(p, preis=beste[name]["preis"]) if name in beste else p
              for name, p in katalog.items()}
    plan = wochenplan(preise, bestand, budget, portionen, tage, heute=heute, bevorzugt=bevorzugt)
    einkaufsprodukte = {p["name"] for p in plan["einkauf"]}
    for zeile in plan["einkauf"]:
        name = zeile["name"]
        angebot = beste.get(name)
        richtpreis = katalog[name].preis
        zeile.update(markt=angebot["markt"] if angebot else None, bis=angebot["bis"] if angebot else None,
                     ersparnis=zeile["anzahl"] * richtpreis - zeile["preis"] if richtpreis is not None else None)
    ersparnisse = [p["ersparnis"] for p in plan["einkauf"] if p["ersparnis"] is not None]
    zusaetzlich = [a for a in empfehlungen(katalog, bestand, beste, historie, heute)
                   if a["knapp"] and a["name"] not in einkaufsprodukte]
    return dict(plan, ersparnis=sum(ersparnisse), offene_referenz=sum(p["ersparnis"] is None for p in plan["einkauf"]),
                optionale_nachkaeufe=zusaetzlich, kaufdatum=heute.isoformat(),
                gewohnheiten=sorted(bevorzugt))


def planantwort(plan):
    if not plan["mahlzeiten"]:
        return "Für dieses Budget ist kein Gericht mit bekannten Packungspreisen im Plan möglich."
    zeilen = [f"{len(plan['mahlzeiten'])} Mahlzeit(en) · {euro(plan['kosten'])} geschätzter Zukauf",
              "Berechnet mit Partner-Beispielangeboten und deinem Preiskatalog."]
    for p in plan["einkauf"]:
        zeilen.append(f"• {p['anzahl']} × {p['name']} · {p['markt'] or 'Richtpreis'} · {euro(p['preis'])}")
    if not plan["einkauf"]:
        zeilen.append("Alle Zutaten sind im Vorrat.")
    return "\n".join(zeilen)
