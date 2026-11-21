"""Dialog für Vorrat und Zukauf. Er funktioniert mit der lokalen Rezeptlogik."""
from datetime import date, timedelta
import re

from kueche import euro, geld, suchen, details


def preissuchbegriff(frage, produkte, warengruppen):
    """None bedeutet eine andere Chat-Aufgabe, ein leerer String fragt nach dem Produkt."""
    text = frage.casefold().strip()
    direkt = re.match(r"(?:preisvergleich|preise? vergleichen|packungspreise?)\s*[:–-]?\s*(?:für\s+)?", text)
    einkauf = re.search(r"\b(?:preis(?:e)?|kostet|kosten|billig[a-z]*|günstig[a-z]*|(?:partner)?angebot(?:e)?)\b", text)
    wo_kaufen = re.search(r"\bwo\b.*\b(?:bekomme|kaufen|finde|gibt)\b", text)
    if not (direkt or einkauf or wo_kaufen):
        return None
    if not direkt and re.search(r"\b(?:kochen|essen|gericht(?:e)?|rezept(?:e)?|mahlzeit(?:en)?|portion(?:en)?)\b", text):
        return None
    code = re.search(r"(?<!\d)(?:\d{12,14}|\d{8})(?!\d)", text)
    if code:
        return code[0]
    if direkt:
        return frage[direkt.end():].strip(" .?!")[:100]
    moeglich = {name.casefold(): name for name in produkte}
    moeglich.update({name: werte[1] for name, werte in warengruppen.items()})
    moeglich.update({"karotten": "Karotte", "möhren": "Karotte", "linsen": "Rote Linsen"})
    for alias in sorted(moeglich, key=len, reverse=True):
        if re.search(r"(?<!\w)" + re.escape(alias) + r"(?:(?!\w)|(?=preis\w*\b))", text):
            return moeglich[alias]
    direkt = re.match(r"(?:was kostet|was kosten|preis für)\s+(.+)", frage, re.IGNORECASE)
    if direkt:
        return direkt[1].strip(" .?!")[:100]
    return ""


def lokal_antwort(frage, einstellungen, produkte, bestand):
    text = frage.lower()
    heute = date.today()
    zustand = dict(einstellungen)
    if re.search(r"abl(auf|äuf)|haltbar|fällig|aufbrauchen", text) and not re.search(r"koch|rezept|essen", text):
        bald = (heute + timedelta(days=3)).isoformat()
        faellig = [b for b in bestand if b.termin and b.termin <= bald]
        if not faellig:
            return "In deinem Vorrat ist in den nächsten drei Tagen kein Aufbrauchtermin eingetragen.", zustand
        termine = "Deine Aufbrauchtermine\n" + "\n".join(
            f"• {b.name}: {date.fromisoformat(b.termin):%d.%m.%Y}"
            + (" (Termin vorbei)" if b.termin < heute.isoformat() else "") for b in faellig[:10]
        )
        gerichte = suchen(produkte, bestand, zustand["budget"], zustand["portionen"],
                          "Bald fällig", zustand["zeit"])
        vorschlaege = [g for g in gerichte.treffer if g.dringend][:3]
        if vorschlaege:
            termine += "\n\nPassende Gerichte im Zukaufbudget\n" + "\n".join(
                f"• {g.rezept.name} · {euro(g.preis)} Zukauf" for g in vorschlaege)
        return termine, zustand

    budget = re.search(r"(\d+(?:[,.]\d{1,2})?)\s*(?:€|euro\b)", text)
    minuten = re.search(r"(\d+)\s*(?:min\.?|minuten)\b", text)
    portionen = re.search(r"(\d+)\s*(?:portion(?:en)?|personen?)\b", text)
    if budget:
        zustand["budget"] = geld(budget[1])
    if re.search(r"ohne (?:einkauf|zukauf)|nichts (?:zu)?kaufen", text):
        zustand["budget"] = 0
    if minuten:
        zustand["zeit"] = max(1, min(int(minuten[1]), 1440))
    if portionen:
        zustand["portionen"] = max(1, min(int(portionen[1]), 20))
    if re.search(r"aufbrauchen|fällig|abläuft|reste", text):
        zustand["prioritaet"] = "Bald fällig"
    elif re.search(r"schnell|eilig", text):
        zustand["prioritaet"] = "Schnell"
    elif re.search(r"vorrat|vorhanden", text):
        zustand["prioritaet"] = "Vorrat nutzen"
    elif re.search(r"günstig|billig", text):
        zustand["prioritaet"] = "Günstig"
    if re.search(r"preis|packung|kostet", text) and not re.search(r"koch|rezept|essen", text):
        passende = [p for p in produkte.values() if re.search(r"\b" + re.escape(p.name.lower()) + r"\b", text)]
        if passende and not budget:
            return "Aus deinem Preiskatalog\n" + "\n".join(
                f"• {p.name}, {p.packung} {p.einheit}: " + (euro(p.preis) if p.preis is not None else "Preis offen")
                for p in passende[:6]
            ), zustand
    if not (budget or minuten or portionen or re.search(r"koch|rezept|essen|vorrat|budget|schnell|günstig|zukauf|einkauf|gericht", text)):
        return "Ich kann Rezepte nach Budget und Vorrat finden, Aufbrauchtermine nennen und deinen Preiskatalog nachschlagen. Frag zum Beispiel „Was kann ich für 3 € in 20 Minuten kochen?“", zustand
    suche = suchen(produkte, bestand, zustand["budget"], zustand["portionen"],
                   zustand["prioritaet"], zustand["zeit"])
    basis = f"Für {zustand['portionen']} Portion(en) und {euro(zustand['budget'])} Zukaufbudget"
    if zustand["zeit"]:
        basis += f", in höchstens {zustand['zeit']} Minuten"
    if not suche.treffer:
        text = basis + " habe ich im Budget-Kochbuch kein passendes Gericht gefunden."
        if suche.ab_preis is not None:
            text += f" Der kleinste berechnete Zukauf ist {euro(suche.ab_preis)}."
        return text, zustand
    # Eine genannte Zutat oder ein konkreter Rezeptname verfeinert die Treffer.
    relevant = [p for p in produkte if re.search(r"\b" + re.escape(p.lower()) + r"\b", frage.lower())]
    treffer = [t for t in suche.treffer if t.rezept.name.lower() in frage.lower()]
    if not treffer and relevant:
        treffer = [t for t in suche.treffer if set(relevant).intersection(
            name for z in t.rezept.zutaten for name in (z[0], *z[2:])
        )]
        if not treffer:
            return basis + " habe ich kein passendes Gericht mit " + ", ".join(relevant) + " gefunden.", zustand
    treffer = (treffer or suche.treffer)[:3]
    text = basis + "\n" + "\n".join(f"• {t.rezept.name} · {t.rezept.minuten} Min. · {euro(t.preis)}" for t in treffer)
    text += "\n\n" + treffer[0].rezept.name + "\n" + details(treffer[0], produkte) + "\n\n" + treffer[0].rezept.anleitung
    return text, zustand
