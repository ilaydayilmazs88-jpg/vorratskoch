"""Öffentliche Datenquellen für Rezepte und beobachtete Preise."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unicodedata import combining, normalize
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

MEALS = "https://www.themealdb.com/api/json/v1/1/"
PRICES = "https://prices.openfoodfacts.org/api/v1/"
PRODUCTS = "https://search.openfoodfacts.org/search"
PREISLAENDER = {"DE": ("germany", "EUR"), "AT": ("austria", "EUR"), "CH": ("switzerland", "CHF")}
GTIN = re.compile(r"(?:[0-9]{8}|[0-9]{12,14})")
DISCOUNTER = ("ALDI Nord", "ALDI SÜD", "Lidl", "Netto Marken-Discount", "PENNY", "NORMA",
              "Kaufland", "REWE", "EDEKA")
WARENGRUPPEN = {
    "tomaten": ("en:tomatoes", "Tomaten", "KILOGRAM", "kg"),
    "tomate": ("en:tomatoes", "Tomaten", "KILOGRAM", "kg"),
    "eier": ("en:eggs", "Eier", "UNIT", "Stück"),
    "ei": ("en:eggs", "Eier", "UNIT", "Stück"),
    "kartoffeln": ("en:potatoes", "Kartoffeln", "KILOGRAM", "kg"),
    "kartoffel": ("en:potatoes", "Kartoffeln", "KILOGRAM", "kg"),
    "äpfel": ("en:apples", "Äpfel", "KILOGRAM", "kg"),
    "apfel": ("en:apples", "Äpfel", "KILOGRAM", "kg"),
}
SUCHWOERTER = {
    "nudel": "pasta", "nudeln": "pasta", "kartoffel": "potato", "kartoffeln": "potato",
    "reis": "rice", "hähnchen": "chicken", "huhn": "chicken", "käse": "cheese",
    "suppe": "soup", "salat": "salad", "tomate": "tomato", "tomaten": "tomato",
    "linsen": "lentil", "pilze": "mushroom", "ei": "egg", "eier": "egg",
    "bohnen": "beans", "kürbis": "pumpkin", "lachs": "salmon", "gemüse": "vegetable",
    "paprika": "pepper", "zwiebel": "onion", "möhren": "carrot", "karotten": "carrot",
    "erbsen": "peas", "kichererbsen": "chickpeas", "haferflocken": "oats",
    "knoblauch": "garlic", "hafer": "oat", "milch": "milk", "apfel": "apple",
    "äpfel": "apple", "spinat": "spinach", "rind": "beef", "fisch": "fish",
}


def suchbegriff(text):
    return " ".join(SUCHWOERTER.get(w, w) for w in text.lower().split())


def laden(url, *, timeout=9, **params):
    if params:
        url += "?" + urlencode(params)
    req = Request(url, headers={"User-Agent": "Vorratskoch/4.0 (educational prototype)"})
    with urlopen(req, timeout=timeout) as response:
        return json.load(response)


def mahlzeit(id):
    if not re.fullmatch(r"[0-9]{1,12}", id):
        raise ValueError("Ungültige Rezeptnummer.")
    rows = laden(MEALS + "lookup.php", i=id).get("meals") or []
    return rows[0] if rows else None


def rezeptsuche(text):
    q = suchbegriff(text.strip()[:80])
    if len(q) < 2:
        raise ValueError("Bitte einen Gerichtsnamen oder eine Zutat eingeben.")
    with ThreadPoolExecutor(max_workers=4) as pool:
        by_name = pool.submit(laden, MEALS + "search.php", s=q)
        by_ingredient = pool.submit(laden, MEALS + "filter.php", i=q.replace(" ", "_"))
        rows = {r["idMeal"]: r for r in (by_name.result().get("meals") or [])[:24]}
        try:
            extra = by_ingredient.result().get("meals") or []
        except (HTTPError, URLError, TimeoutError, ValueError):
            if not rows:
                raise
            extra = []
        ids = [r["idMeal"] for r in extra if r["idMeal"] not in rows][:10]
        # Die Zutaten-Suche gibt nur Titel/Bildnummer aus. Der Detailabruf
        # liefert Zutaten und Anleitung für die Rezeptkarte und das Kochbuch.
        for meal in pool.map(mahlzeit, ids):
            if meal:
                rows[meal["idMeal"]] = meal
    return list(rows.values())


def produkte_suchen(text, nur_deutsch=False, land="DE"):
    text = text.strip()[:80]
    if len(text) < 2:
        raise ValueError("Bitte einen Produktnamen oder einen Barcode eingeben.")
    felder = "code,product_name,product_name_de,quantity,brands,product_quantity,product_quantity_unit,lang,countries_tags"
    if GTIN.fullmatch(text):
        try:
            url = f"https://world.openfoodfacts.org/api/v2/product/{text}.json"
            product = laden(url, fields=felder).get("product")
            if product and (product.get("product_name_de") or product.get("product_name")):
                return [produktdaten(product, land)] if not nur_deutsch or deutsches_produkt(product, land) else []
        except HTTPError as exc:
            if exc.code != 404:
                raise
        params = {"code": text}
    else:
        try:
            q = text
            if nur_deutsch:
                q = re.sub(r'[^\w\s-]', ' ', text) + f' countries_tags:"en:{PREISLAENDER[land][0]}"'
            data = laden(PRODUCTS, q=q, langs="de" if nur_deutsch else "de,en", page_size=24, fields=felder, boost_phrase="true")
            treffer = [produktdaten(p, land) for p in data["hits"] if produkt_gueltig(p)
                       and (not nur_deutsch or deutsches_produkt(p, land))]
            if nur_deutsch:
                return treffer
            if treffer:
                return treffer
        except (OSError, ValueError, KeyError):
            if nur_deutsch:
                raise
            pass
        params = {"product_name__like": text}
    if nur_deutsch:
        return []
    rs = laden(PRICES + "products", **params, timeout=6, size=18, order_by="-price_count").get("items", [])
    return [produktdaten(p) for p in rs if produkt_gueltig(p)]


def produkt_gueltig(p):
    return (p.get("product_name_de") or p.get("product_name")) and GTIN.fullmatch(str(p.get("code") or ""))


def deutsches_produkt(p, land):
    return f"en:{PREISLAENDER[land][0]}" in (p.get("countries_tags") or []) and bool(
        p.get("product_name_de") or (p.get("lang") == "de" and p.get("product_name")))


def produktdaten(p, land="DE"):
    marke = p.get("brands")
    return dict(code=str(p["code"]), name=p.get("product_name_de") or p.get("product_name"), pack=p.get("quantity"),
                marke=", ".join(marke) if isinstance(marke, list) else marke,
                menge=p.get("product_quantity"), einheit=p.get("product_quantity_unit"), deutsch=deutsches_produkt(p, land))


def preisfilter(eingabe=None):
    werte = eingabe or {}
    land = werte.get("land", "DE")
    if land not in PREISLAENDER:
        raise ValueError("Bitte Deutschland, Österreich oder die Schweiz auswählen.")
    filter = {k: " ".join((werte.get(k) or "").split())[:100] for k in ("stadt", "region", "von", "bis")}
    for feld in ("von", "bis"):
        tag = filter[feld]
        if tag:
            try:
                if date.fromisoformat(tag).isoformat() != tag:
                    raise ValueError
            except ValueError as exc:
                raise ValueError("Bitte ein gültiges Meldedatum eingeben.") from exc
    if filter["von"] and filter["bis"] and filter["von"] > filter["bis"]:
        raise ValueError("Das Startdatum muss vor oder am Enddatum liegen.")
    return dict(filter, land=land)


def vergleichsort(text):
    return "".join(c for c in normalize("NFKD", (text or "").casefold().strip()) if not combining(c))


def ortsangaben(ort):
    adresse = ort.get("osm_display_name") or ""
    teile = [teil.strip() for teil in adresse.split(",")]
    region = ort.get("osm_address_state")
    stadt = ort.get("osm_address_city")
    land = ort.get("osm_address_country_code")
    if not region and len(teile) >= 3 and re.fullmatch(r"\d{4,5}", teile[-2]):
        region = teile[-3]
    if not region and (land, stadt) in {("DE", "Berlin"), ("DE", "Hamburg"), ("DE", "Bremen"), ("AT", "Wien")}:
        region = stadt
    return dict(land=land, ort=stadt, region=region, adresse=adresse or None)


def preis_passt(zeile, filter):
    tag = zeile.get("datum") or ""
    stadt = vergleichsort(zeile.get("ort"))
    region = vergleichsort(zeile.get("region"))
    return (zeile.get("land", "DE") == filter["land"]
            and (not filter["stadt"] or stadt == vergleichsort(filter["stadt"]))
            and (not filter["region"] or region == vergleichsort(filter["region"]))
            and bool(tag) and (not filter["von"] or tag >= filter["von"])
            and (not filter["bis"] or tag <= filter["bis"]))


def seiten(pfad, parameter, maximum):
    erste = laden(PRICES + pfad, **parameter)
    def seite(n):
        return laden(PRICES + pfad, **parameter, page=n).get("items", [])
    daten = list(erste.get("items", []))
    seitenzahl = min(erste.get("pages") or 1, maximum)
    if seitenzahl > 1:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for weitere in pool.map(seite, range(2, seitenzahl + 1)):
                daten.extend(weitere)
    return daten


def preismeldungen(parameter, filter):
    parameter = dict(parameter, currency=PREISLAENDER[filter["land"]][1], size=100, order_by="-date")
    for feld, grenze in (("von", "gte"), ("bis", "lte")):
        if filter[feld]:
            parameter[f"date__{grenze}"] = filter[feld]
    if not filter["stadt"]:
        return seiten("prices", parameter, 6)

    laeden = seiten("locations", {"osm_address_city__like": filter["stadt"], "price_count__gte": 1,
                                  "order_by": "-price_count", "size": 100}, 5)
    ids = []
    for ladenort in laeden:
        adresse = ortsangaben(ladenort)
        if (adresse["land"] == filter["land"] and vergleichsort(adresse["ort"]) == vergleichsort(filter["stadt"])
                and (not filter["region"] or vergleichsort(adresse["region"]) == vergleichsort(filter["region"]))):
            ids.append(str(ladenort["id"]))
    def preise_fuer_filialen(versatz):
        return seiten("prices", dict(parameter, location_id__in=",".join(ids[versatz:versatz + 80])), 3)
    with ThreadPoolExecutor(max_workers=3) as pool:
        return [row for gruppe in pool.map(preise_fuer_filialen, range(0, len(ids), 80)) for row in gruppe]


def preise_vergleichen(code, filter=None):
    if not GTIN.fullmatch(code):
        raise ValueError("Bitte ein Produkt mit gültiger EAN auswählen.")
    filter = filter or preisfilter()
    rows = preismeldungen(dict(type="PRODUCT", product_code=code), filter)
    zu_filiale = {}
    for r in rows:
        ort = r.get("location") or {}
        if r.get("product_code") != code or r.get("price") is None:
            continue
        if r.get("price_per") not in (None, "", "UNIT"):
            continue
        filiale = (r.get("location_osm_id") or r.get("location_id") or r["id"], r.get("location_osm_type"))
        fund = dict(preis=r["price"], datum=r.get("date"), laden=ort.get("osm_name") or ort.get("osm_brand"),
                    filiale=filiale, id=r["id"], eigen=False, code=code, **ortsangaben(ort))
        if not preis_passt(fund, filter):
            continue
        if filiale not in zu_filiale or fund["datum"] > zu_filiale[filiale]["datum"]:
            zu_filiale[filiale] = fund
    return list(zu_filiale.values())


def handelskette(ort):
    namen = " ".join(str(ort.get(k) or "") for k in ("osm_brand", "osm_name")).casefold()
    aliases = {
        "ALDI Nord": ("aldi nord",), "ALDI SÜD": ("aldi süd", "aldi sued"),
        "Netto Marken-Discount": ("netto marken", "netto city"),
    }
    return next((name for name in DISCOUNTER
                 if any(stichwort in namen for stichwort in aliases.get(name, (name.casefold(),)))),
                ort.get("osm_brand") or ort.get("osm_name") or "Unbekannter Laden")


def lose_preise(text, filter=None):
    ware = WARENGRUPPEN.get(text.strip().casefold())
    if not ware:
        return None
    tag, name, preisart, einheit = ware
    filter = filter or preisfilter()
    daten = preismeldungen(dict(type="CATEGORY", category_tag=tag, price_per=preisart), filter)
    zeilen = {}
    for row in daten:
        ort = row.get("location") or {}
        if row.get("category_tag") != tag or row.get("price_per") != preisart or row.get("price") is None:
            continue
        filiale = row.get("location_id") or row["id"]
        fund = dict(preis=row["price"], datum=row.get("date"), laden=ort.get("osm_name") or ort.get("osm_brand"),
                    kette=handelskette(ort), id=row["id"], **ortsangaben(ort))
        if preis_passt(fund, filter) and (filiale not in zeilen or fund["datum"] > zeilen[filiale]["datum"]):
            zeilen[filiale] = fund
    return dict(name=name, einheit=einheit, preise=list(zeilen.values()),
                ketten=DISCOUNTER if filter["land"] == "DE" else ())
