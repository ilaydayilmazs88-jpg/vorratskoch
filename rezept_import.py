"""Liest strukturierte Rezeptdaten von unterstützten öffentlichen Quellen."""
import json
from hashlib import sha256
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin
from urllib.request import Request, HTTPRedirectHandler, build_opener
import re

from online import mahlzeit

QUELLEN = ("tableandtraditions.com", "chefkoch.de", "bbcgoodfood.com", "goodfood.com",
           "essen-und-trinken.de", "lecker.de", "allrecipes.com", "simplyrecipes.com",
           "ilaams.de", "themealdb.com")


def quelladresse(url):
    url = url.strip()
    teil = urlsplit(url)
    host = teil.hostname or ""
    domain = host.removeprefix("www.")
    if (len(url) > 2000 or teil.scheme != "https" or domain not in QUELLEN
            or teil.netloc != host or "\\" in url or any(c.isspace() for c in url)):
        raise ValueError("Bitte einen HTTPS-Rezeptlink von ilaams.de, TheMealDB, Table & Traditions, Chefkoch, "
                         "Good Food, Essen & Trinken, LECKER, Allrecipes oder Simply Recipes eingeben.")
    return teil._replace(fragment="", query="").geturl()


class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        quelladresse(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class JSONRezepte(HTMLParser):
    def __init__(self):
        super().__init__()
        self.script = None
        self.blöcke = []

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("type") == "application/ld+json":
            self.script = []

    def handle_data(self, data):
        if self.script is not None:
            self.script.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.script is not None:
            try:
                self.blöcke.append(json.loads("".join(self.script)))
            except (ValueError, RecursionError):
                pass
            self.script = None


class Klartext(HTMLParser):
    def __init__(self):
        super().__init__()
        self.teile = []

    def handle_data(self, data):
        self.teile.append(data)


def text(wert):
    if not isinstance(wert, str):
        return ""
    parser = Klartext()
    parser.feed(wert)
    return " ".join("".join(parser.teile).split())


def node_liste(objekt):
    offen = [objekt]
    while offen:
        node = offen.pop()
        if isinstance(node, list):
            offen.extend(reversed(node))
        elif isinstance(node, dict):
            yield node
            offen.extend(reversed(list(node.values())))


def rezept_aus_html(html, url):
    parser = JSONRezepte()
    parser.feed(html)
    for r in node_liste(parser.blöcke):
        typ = r.get("@type")
        if not (typ == "Recipe" or typ == "https://schema.org/Recipe" or isinstance(typ, list) and "Recipe" in typ):
            continue
        name = text(r.get("name"))
        zutaten = r.get("recipeIngredient") or []
        if isinstance(zutaten, str):
            zutaten = zutaten.splitlines()
        zutaten = [text(z)[:240] for z in zutaten[:60] if text(z)] if isinstance(zutaten, list) else []
        schritte = r.get("recipeInstructions")
        if isinstance(schritte, str):
            anleitung = text(schritte)
        else:
            anleitung = "\n\n".join(t for n in node_liste(schritte) if (t := text(n.get("text"))))
        if not name or not zutaten or not anleitung:
            continue
        bild = r.get("image")
        if isinstance(bild, list):
            bild = bild[0] if bild else ""
        if isinstance(bild, dict):
            bild = bild.get("url") or bild.get("contentUrl")
        bild = urljoin(url, bild) if isinstance(bild, str) else ""
        if not bild.startswith("https://"):
            bild = ""
        return dict(idMeal="import-" + sha256(url.encode()).hexdigest()[:20], strMeal=name[:180], typ="import",
                    strInstructions=anleitung[:16000], zutaten=zutaten, bild=bild[:700],
                    quellURL=url, quellname=urlsplit(url).hostname, portionen=text(r.get("recipeYield"))[:90])
    raise ValueError("Diese Seite stellt keine vollständigen Rezeptdaten für den Import bereit.")


def online_rezept(url):
    url = quelladresse(url)
    teil = urlsplit(url)
    if teil.hostname.removeprefix("www.") == "themealdb.com":
        treffer = re.fullmatch(r"/meal/([0-9]{1,12})(?:-[^/]*)?/?", teil.path)
        meal = mahlzeit(treffer[1]) if treffer else None
        if not meal or not meal.get("strIngredient1") or not meal.get("strInstructions"):
            raise ValueError("Bitte die Adresse eines vollständigen TheMealDB-Rezepts verwenden.")
        return meal
    req = Request(url, headers={"User-Agent":"Vorratskoch/4.1", "Accept":"text/html"})
    with build_opener(Redirect()).open(req, timeout=8) as r:
        adresse = quelladresse(r.geturl())
        html = r.read(4_000_000).decode(r.headers.get_content_charset() or "utf-8", "replace")
    return rezept_aus_html(html, adresse)
