"""Optionaler lokaler Ollama-Client. Das Modell darf ausschließlich Rezepte suchen."""
import json
from datetime import date
from urllib import request, error

from kueche import Bestand, PRIORITAETEN, datum, ganz, geld, schluessel, euro, suchen, details

URL = "http://127.0.0.1:11434"
TOOL = {"type": "function", "function": {
    "name": "rezepte_suchen",
    "description": "Berechnet echte Rezepttreffer. Nur geänderte Parameter übergeben. Temporäre Mengen ersetzen die vorhandene Gesamtmenge der genannten Zutat für diese Unterhaltung.",
    "parameters": {"type": "object", "additionalProperties": False, "properties": {
        "budget_euro": {"type": "number", "minimum": 0},
        "portionen": {"type": "integer", "minimum": 1, "maximum": 20},
        "prioritaet": {"type": "string", "enum": list(PRIORITAETEN)},
        "max_minuten": {"type": ["integer", "null"], "description": "Zeitgrenze oder null für unbegrenzt"},
        "vorrat": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "menge": {"type": "integer", "minimum": 1},
            "einheit": {"type": "string", "enum": ["g", "ml", "Stk"]},
            "aufbrauchen_bis": {"type": ["string", "null"], "description": "Datum in JJJJ-MM-TT oder null"}},
            "required": ["name", "menge", "einheit"]}}}}}}

def _http(pfad, daten=None, timeout=120):
    body = json.dumps(daten, ensure_ascii=False).encode() if daten is not None else None
    req = request.Request(URL + pfad, data=body, headers={"Content-Type": "application/json"})
    try:
        # Eine lokale Modellverbindung soll auch bei gesetztem Systemproxy lokal bleiben.
        lokal = request.build_opener(request.ProxyHandler({}))
        with lokal.open(req, timeout=timeout) as antwort:
            return json.load(antwort)
    except error.HTTPError as exc:
        msg = exc.read(1200).decode("utf-8", "replace")
        raise ValueError(f"Ollama meldet {exc.code}. Modellnamen und Tool-Unterstützung prüfen. {msg}") from None
    except (OSError, error.URLError) as exc:
        raise ValueError(f"Lokales Ollama antwortet nicht. Bitte Ollama starten und ein Modell mit Tool-Unterstützung laden. ({exc})") from None


def modellstatus(modell, http=_http):
    try:
        modelle = http("/api/tags", timeout=1.5)["models"]
        namen = {m.get("name") or m.get("model") for m in modelle}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "dienst"
    name = modell.strip()
    if name in namen or name + ":latest" in namen:
        return "bereit"
    return "modell"

def tool_suche(args, zustand, produkte, speicherbestand):
    if not isinstance(args, dict) or set(args) - set(TOOL["function"]["parameters"]["properties"]):
        raise ValueError("Das Modell hat unbekannte Suchparameter übergeben.")
    neu = dict(zustand)
    if "budget_euro" in args:
        neu["budget"] = geld(args["budget_euro"])
    if "portionen" in args:
        neu["portionen"] = ganz(args["portionen"], "Portionen", 20)
    if "max_minuten" in args:
        v = args["max_minuten"]
        neu["zeit"] = None if v is None else ganz(v, "Zeitlimit", 1440)
    if "prioritaet" in args:
        if args["prioritaet"] not in PRIORITAETEN:
            raise ValueError("Unbekannte Priorität.")
        neu["prioritaet"] = args["prioritaet"]
    extra = dict(neu.get("extra", {}))
    alias = {schluessel(n): n for n in produkte}
    zeilen = args.get("vorrat", [])
    if not isinstance(zeilen, list):
        raise ValueError("Vorrat muss als Liste übergeben werden.")
    for z in zeilen:
        if not isinstance(z, dict) or not isinstance(z.get("name"), str):
            raise ValueError("Lebensmittel fehlt.")
        name = alias.get(schluessel(z["name"]))
        if not name or z.get("einheit") != produkte[name].einheit:
            raise ValueError(f"Bitte Namen und Einheit für {z['name']} präzisieren.")
        extra[name] = Bestand(-1, name, ganz(z.get("menge")), datum(z.get("aufbrauchen_bis") or ""))
    neu["extra"] = extra
    bestand = [b for b in speicherbestand if b.name not in extra] + list(extra.values())
    ergebnis = suchen(produkte, bestand, neu["budget"], neu["portionen"], neu["prioritaet"], neu["zeit"])
    return neu, ergebnis

def antwort(text, modell, verlauf, zustand, produkte, bestand, http=_http):
    katalog = ", ".join(f"{p.name} ({p.einheit})" for p in produkte.values())
    system = ("Du bist die deutschsprachige Eingabehilfe der Budget-Resteküche. "
              "Für jede konkrete Empfehlung rufe rezepte_suchen auf. Frage gezielt nach, wenn eine erwähnte Menge "
              "oder die Größe einer halben Packung fehlt. Übernimm ausdrücklich genannte Mengen als Gesamtvorrat "
              "dieser Zutat. Erfinde keine Vorräte, Preise, Haltbarkeiten oder Rezepte. Die Bedienoberfläche "
              "zeigt Suchergebnisse selbst an. Bei fehlenden Angaben stelle nur die Rückfrage. "
              f"Heute ist {date.today()}. Erlaubte Zutaten und Einheiten: {katalog}. "
              f"Gespeicherter Bestand: {[(b.name,b.menge,b.termin) for b in bestand]}. "
              f"Aktive Suche (Budget in Cent): {zustand}.")
    neue_msgs = [{"role": "user", "content": text}]
    payload = {"model": modell, "stream": False, "tools": [TOOL],
               "messages": [{"role": "system", "content": system}, *verlauf, *neue_msgs],
               "options": {"temperature": 0}}
    nachricht = http("/api/chat", payload)["message"]
    calls = nachricht.get("tool_calls") or []
    if not calls:
        inhalt = (nachricht.get("content") or "").strip()
        if not inhalt:
            raise ValueError("Das Modell hat keine Rückfrage oder Suche geliefert.")
        neue_msgs.append({"role": "assistant", "content": inhalt})
        return inhalt, neue_msgs, zustand, None
    if len(calls) != 1 or calls[0]["function"]["name"] != "rezepte_suchen":
        raise ValueError("Bitte die Anfrage als eine Rezeptsuche formulieren.")
    neu, ergebnis = tool_suche(calls[0]["function"]["arguments"], zustand, produkte, bestand)
    zeilen = [f"{len(ergebnis.treffer)} passende Gerichte · Budget {euro(neu['budget'])} · {neu['portionen']} Portion(en) · {neu['prioritaet']}"]
    if neu["zeit"]:
        zeilen.append(f"Zeitlimit {neu['zeit']} Minuten")
    if neu["extra"]:
        zeilen.append("Für diese Unterhaltung verwendet: " + ", ".join(f"{b.menge} {produkte[b.name].einheit} {b.name}" for b in neu["extra"].values()))
    for p in ergebnis.treffer[:3]:
        zeilen.append(f"• {p.rezept.name} · {euro(p.preis)} Zukauf · {p.rezept.minuten} Min.")
    if ergebnis.treffer:
        zeilen += ["", details(ergebnis.treffer[0], produkte)]
    elif ergebnis.ab_preis is not None:
        zeilen.append(f"Günstigster bekannter Zukauf unter diesen Zeitvorgaben: {euro(ergebnis.ab_preis)}.")
    if ergebnis.unklar:
        zeilen.append(f"{len(ergebnis.unklar)} weitere Gerichte mit offenen Preisen.")
    inhalt = "\n".join(zeilen)
    neue_msgs.extend([{"role": "assistant", "content": nachricht.get("content", ""), "tool_calls": calls},
                      {"role": "tool", "tool_name": "rezepte_suchen", "content": inhalt},
                      {"role": "assistant", "content": inhalt}])
    return inhalt, neue_msgs, neu, ergebnis
