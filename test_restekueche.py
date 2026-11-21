"""Regressionstests für Budget, Ersatz, Termine, Speicherung und Werkzeugaufrufe."""
from datetime import date, timedelta
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

from assistent import antwort, modellstatus
from katalog import REZEPTE, Rezept
from kueche import Bestand, Speicher, details, geld, suchen, wochenplan
from oberflaeche import operation
from partner import beispielangebote, passende_angebote, empfehlungen
from online import lose_preise, preisfilter, preise_vergleichen

TAG = date(2026, 11, 20)


class PreisfilterTest(unittest.TestCase):
    def test_standort_zeitraum_und_filialhistorie(self):
        berlin = {"osm_address_country_code": "DE", "osm_address_city": "Berlin",
                  "osm_display_name": "Supermarkt, Berlin, 10115, Deutschland"}
        hamburg = dict(berlin, osm_address_city="Hamburg", osm_display_name="Hamburg, 20095, Deutschland")
        rows = [
            dict(id=nummer, price=2.49, date=tag, location=ort, location_id=filiale,
                 product_code="4316268602587", category_tag="en:tomatoes")
            for nummer, tag, ort, filiale in [
                (1, "2026-08-31", berlin, 10), (2, "2026-09-01", berlin, 10),
                (3, "2026-08-31", hamburg, 11), (4, "2026-08-30", berlin, 10),
            ]
        ]
        filter = preisfilter(dict(stadt="berlin", region="Berlin", von="2026-08-30", bis="2026-08-31"))
        with patch("online.preismeldungen", return_value=rows):
            self.assertEqual([r["id"] for r in preise_vergleichen("4316268602587", filter)], [1])
        with patch("online.preismeldungen", return_value=[dict(r, price_per="KILOGRAM") for r in rows]):
            self.assertEqual([r["id"] for r in lose_preise("Tomaten", filter)["preise"]], [1])

    def test_unzulaessiger_zeitraum(self):
        with self.assertRaises(ValueError):
            preisfilter(dict(von="2026-08-31", bis="2026-08-01"))
        with self.assertRaises(ValueError):
            preisfilter(dict(von="2026-02-30"))

class KuechenTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.pfad = Path(self.temp.name) / "test.sqlite3"
        self.db = Speicher(self.pfad)
        self.p = self.db.produkte()
        self.lager = [Bestand(1, "Ei", 2, None), Bestand(2, "Spinat", 100, "2026-11-21"),
                      Bestand(3, "Naturjoghurt", 60, None), Bestand(4, "Tomate", 120, "2026-11-22")]
        self.start = {"budget": 200, "portionen": 1, "zeit": None, "prioritaet": "Günstig"}

    def tearDown(self):
        self.db.db.close()
        self.temp.cleanup()

    def suche(self, **kwargs):
        return suchen(self.p, self.lager, **(self.start | kwargs), heute=TAG)

    def test_prioritaeten(self):
        for prioritaet, name in [("Günstig", "Spinat-Omelett mit Dip"),
                                 ("Schnell", "Tomaten-Couscous"),
                                 ("Bald fällig", "Spinat-Tomaten-Pfanne mit Feta")]:
            with self.subTest(prioritaet=prioritaet):
                self.assertEqual(self.suche(prioritaet=prioritaet).treffer[0].rezept.name, name)

    def test_ersatz_und_kassenbetrag(self):
        p = self.suche(budget=0).treffer[0]
        self.assertEqual((p.preis, p.originalpreis), (0, 149))
        self.assertIn("als Ersatz", details(p, self.p))
        self.assertIn("1,49", details(p, self.p))

    def test_teilmenge_und_ganze_packungen(self):
        self.lager = [Bestand(8, "Couscous", 10, None), Bestand(9, "Tomate", 120, None)]
        s = self.suche(budget=99)
        p = next(p for p in s.treffer if p.rezept.name == "Tomaten-Couscous")
        self.assertEqual((p.positionen[0].fehlt, p.preis), (60, 99))
        self.assertNotIn("Tomaten-Couscous", [p.rezept.name for p in self.suche(budget=98).treffer])
        p = next(p for p in self.suche(budget=100000, portionen=10).treffer if p.rezept.name == "Tomaten-Couscous")
        self.assertEqual([z.packungen for z in p.positionen], [2, 3])

    def test_unbekannter_preis_und_zeitfilter(self):
        self.db.preis_setzen("Couscous", 500, None)
        self.p = self.db.produkte()
        s = self.suche(zeit=10)
        self.assertIn("Tomaten-Couscous", [p.rezept.name for p in s.unklar])
        self.assertFalse(any(p.rezept.minuten > 10 or p.preis is None for p in s.treffer))
        self.assertFalse(self.suche(zeit=1).treffer)

    def test_verbrauch_nach_datum(self):
        self.lager.extend([Bestand(5, "Spinat", 80, "2026-11-19"), Bestand(6, "Spinat", 10, "2026-11-20")])
        p = self.suche(budget=0).treffer[0]
        self.assertEqual([(c.id, menge) for c, menge in p.positionen[1].genutzt], [(6, 10), (2, 70)])
        self.assertEqual(p.dringend, 1)

    def test_katalogregeln(self):
        for r in REZEPTE:
            schon = set()
            for name, menge, *ersatz in r.zutaten:
                self.assertGreater(menge, 0)
                namen = {name, *ersatz}
                self.assertFalse(schon & namen, r.name)
                self.assertEqual({self.p[n].einheit for n in namen}, {self.p[name].einheit})
                schon |= namen

    def test_daten_bleiben_nach_neustart(self):
        self.db.speichern("  tomate ", 150, "g", "21.11.2026")
        self.db.speichern("Eigene Zutat", 30, "ml", "")
        self.db.preis_setzen("Eigene Zutat", 100, 49)
        self.db.db.close()
        self.db = Speicher(self.pfad)
        b = self.db.bestand()[0]
        self.assertEqual((b.name, b.menge, b.termin), ("Tomate", 150, "2026-11-21"))
        self.assertEqual(self.db.produkte()["Eigene Zutat"].preis, 49)
        self.db.speichern("Tomate", 10, "g", "", b.id)
        self.assertEqual(next(x for x in self.db.bestand() if x.id == b.id).menge, 10)
        self.db.entfernen(b.id)
        self.assertEqual(len(self.db.bestand()), 1)

    def test_eingabefehler(self):
        for eingabe in ("NaN", "10,999", "-1", "unbekannt", "inf"):
            with self.assertRaises(ValueError):
                geld(eingabe)
        for menge, einheit, termin in [(0, "g", ""), (2, "ml", ""), (2, "g", "31.02.2026")]:
            with self.assertRaises(ValueError):
                self.db.speichern("Spinat", menge, einheit, termin)
        self.assertFalse(self.db.bestand())

    def test_profil_und_premium_sind_getrennt_und_dauerhaft(self):
        self.assertFalse(self.db.profil()["premium"])
        with self.assertRaises(ValueError):
            operation("wochenplan", {}, self.db)
        operation("premium-test", {"aktiv": True}, self.db)
        # Bereits gespeicherte Kochvorgaben aus Version 9 werden weiterverwendet.
        with self.db.db:
            self.db.db.execute("UPDATE profil SET portionen=3, budget=550 WHERE id=1")
        profil = operation("profil", dict(name=" Mira "), self.db)
        self.assertEqual(profil, dict(name="Mira", premium=True))
        self.assertEqual(self.db.kochvorgaben(), dict(portionen=3, budget=550))
        suche = dict(portionen=2, budget="3,50", prioritaet="Günstig", vorgaben_merken=True)
        operation("suche", suche, self.db)
        operation("suche", dict(suche, budget="100000", vorgaben_merken=False), self.db)
        operation("suche", dict(suche, budget="0", ohne_zukauf=True), self.db)
        with self.assertRaises(ValueError):
            operation("profil", dict(name="x" * 61), self.db)
        self.db.db.close()
        self.db = Speicher(self.pfad)
        self.assertEqual(self.db.profil(), profil)
        self.assertEqual(self.db.kochvorgaben(), dict(portionen=2, budget=350))
        operation("premium-test", {"aktiv": False}, self.db)
        self.assertEqual(self.db.profil(), dict(profil, premium=False))

    def test_wochenplan_rechnet_chargen_und_packungen_tageweise(self):
        gericht = Rezept("Reisgericht", 15, (("Reis", 200),), "Kochen.")
        lager = [Bestand(1, "Reis", 300, TAG.isoformat())]
        with patch("kueche.REZEPTE", [gericht]):
            plan = wochenplan(self.p, lager, 139, 1, 4, heute=TAG)
        self.assertEqual([m["preis"] for m in plan["mahlzeiten"]], [0, 139, 0])
        self.assertEqual(plan["kosten"], 139)
        self.assertEqual(plan["einkauf"], [dict(name="Reis", anzahl=1, packung=500, einheit="g", preis=139)])
        self.assertEqual(lager[0].menge, 300)

    def test_partnerangebote_nur_fuer_passende_und_gueltige_packungen(self):
        angebote = beispielangebote(TAG)
        self.assertIn("Milch", passende_angebote(self.p, angebote, TAG))
        katalog = dict(self.p, Milch=replace(self.p["Milch"], packung=2000))
        self.assertNotIn("Milch", passende_angebote(katalog, angebote, TAG))
        self.assertEqual(passende_angebote(self.p, angebote, TAG + timedelta(days=7)), {})
        beste = passende_angebote(self.p, angebote, TAG)
        einkauf = dict(name="Milch", tag=TAG.isoformat())
        self.assertEqual(empfehlungen(self.p, [], beste, [einkauf, einkauf], TAG), [])
        historie = [einkauf, dict(einkauf, tag=(TAG - timedelta(days=1)).isoformat())]
        tipp, = empfehlungen(self.p, [], beste, historie, TAG)
        self.assertTrue(tipp["knapp"])
        self.assertEqual(tipp["einkaufstage"], 2)
        self.assertEqual(tipp["preis"] + tipp["ersparnis"], self.p["Milch"].preis)

    def test_partnerplan_verknuepft_angebote_vorrat_und_historie(self):
        args = dict(budget="14,00", portionen=1, tage=7, beispiel=True)
        with self.assertRaises(ValueError):
            operation("wochenplan", args, self.db)
        operation("premium-test", {"aktiv": True}, self.db)
        plan = operation("wochenplan", args, self.db)
        self.assertTrue(plan["gewohnheiten"])
        self.assertTrue(any("Spinat" in tag["bald"] for tag in plan["mahlzeiten"]))
        self.assertTrue(any(p["markt"] for p in plan["einkauf"]))
        self.assertEqual(sum(p["preis"] for p in plan["einkauf"]), plan["kosten"])
        self.assertGreater(plan["ersparnis"], 0)
        self.assertLessEqual(plan["kosten"], 1400)
        self.assertFalse(self.db.bestand())
        self.assertFalse(operation("partnerangebote", {}, self.db)["historie"])

    def test_premium_chat_vergleicht_und_speichert_aus_derselben_sitzung(self):
        session = str(uuid4())

        def chat(frage="", **werte):
            return operation("chat", dict(session=session, frage=frage, **werte), self.db)

        with self.assertRaisesRegex(ValueError, "Premium"):
            chat("Was habe ich in meinem Vorrat?")
        operation("premium-test", {"aktiv": True}, self.db)
        self.db.speichern("Ei", 4, "Stk", "")
        self.assertIn("4 Stk Ei", chat("Was hab ich in meinen Vorrat drinen?")["text"])
        self.assertIn("Für welches Produkt", chat("Preise vergleichen")["text"])
        meldung = dict(preis=2.33, datum="2026-11-20", laden="REWE", ort="Berlin")
        antwort = dict(name="Tomaten", einheit="kg", preise=[meldung], quelle="gespeicherter Stand")
        with patch("oberflaeche.grundpreisvergleich", return_value=antwort):
            resultat = chat("Tomaten", ollama=True)
        self.assertEqual(len(resultat["angebote"]), 4)
        oeffentlich = resultat["angebote"][0]
        self.assertEqual(oeffentlich["basis"], "kg")
        entwurf = chat(f"Angebot {oeffentlich['nummer']} in den Preiskatalog übernehmen")["entwurf"]
        self.assertEqual(entwurf["preis"], 117)
        self.assertEqual(self.db.produkte()["Tomate"].preis, 179)

        entwurf = chat("Nehm das Angebot von EDEKA und pack das in den Preiskatalog")["entwurf"]
        self.assertEqual(entwurf["markt"], "EDEKA")
        speichern = dict(typ="speichern", id=entwurf["id"], preis=1)
        fremd = operation("chat", dict(session=str(uuid4()), befehl=speichern), self.db)
        self.assertFalse(fremd.get("gespeichert"))
        self.assertTrue(chat(befehl=speichern)["gespeichert"])
        self.assertEqual(self.db.produkte()["Tomate"].preis, entwurf["preis"])
        self.assertIn("Partner-Beispiel · EDEKA", operation("daten", {}, self.db)["preisquellen"]["Tomate"])

        vorrat = chat("Und jetzt auch in den Vorrat")["entwurf"]
        uebernehmen = dict(typ="speichern", id=vorrat["id"], menge="450", termin="2026-11-30")
        self.assertTrue(chat(befehl=uebernehmen)["gespeichert"])
        self.assertFalse(chat(befehl=uebernehmen).get("gespeichert"))
        self.assertIn("450 g Tomate", chat("Was ist in meinem Vorrat?")["text"])
        operation("premium-test", {"aktiv": False}, self.db)
        with self.assertRaisesRegex(ValueError, "Premium"):
            chat(befehl=uebernehmen)

    def test_chat_vergleicht_ean_und_zeigt_packungspreis(self):
        operation("premium-test", {"aktiv": True}, self.db)
        artikel = dict(name="Bio Vollmilch", code="4000000000001", pack="1 l")
        meldungen = dict(quelle="online", preise=[dict(preis=1.15, datum="2026-11-20", laden="REWE")])
        with patch("oberflaeche.chat_produkte", return_value=[artikel]), patch("oberflaeche.packungspreisvergleich", return_value=meldungen):
            r = operation("chat", dict(frage="Preisvergleich für 4000000000001", session=str(uuid4())), self.db)
        self.assertEqual((r["angebote"][0]["preis"], r["angebote"][0]["packung"], r["angebote"][0]["einheit"]), (115, 1000, "ml"))

    def test_ollama_unterscheidet_fehlenden_dienst_und_fehlendes_modell(self):
        with patch("urllib.request.OpenerDirector.open", side_effect=OSError):
            self.assertEqual(modellstatus("qwen3:4b"), "dienst")
        vorhandene_modelle = lambda *args, **kwargs: {"models": [{"name": "qwen3:4b"}]}
        self.assertEqual(modellstatus("qwen3:4b", http=vorhandene_modelle), "bereit")
        self.assertEqual(modellstatus("qwen3:8b", http=vorhandene_modelle), "modell")

    def test_rueckfrage_und_folgeaufruf(self):
        def frage(pfad, payload):
            self.assertEqual(payload["tools"][0]["function"]["name"], "rezepte_suchen")
            return {"message": {"content": "Wie viel Spinat hast du?"}}
        _, verlauf, zustand, s = antwort("Ich habe Spinat.", "test", [], self.start, self.p, [], frage)
        self.assertIsNone(s)
        def modell(pfad, payload):
            self.assertEqual(payload["messages"][-2]["content"], "Wie viel Spinat hast du?")
            return {"message": {"content": "", "tool_calls": [{"function": {
                "name": "rezepte_suchen", "arguments": {"budget_euro": 0, "vorrat": [
                    {"name": "Spinat", "menge": 100, "einheit": "g"}, {"name": "Ei", "menge": 2, "einheit": "Stk"},
                    {"name": "Naturjoghurt", "menge": 80, "einheit": "g"}]}}}]}}
        text, msgs, neu, ergebnis = antwort("100 g, dazu Eier und Joghurt.", "test", verlauf, zustand, self.p, [], modell)
        self.assertIn("0,00 €", text)
        self.assertEqual(ergebnis.treffer[0].rezept.name, "Spinat-Omelett mit Dip")
        self.assertEqual(msgs[-2]["role"], "tool")
        self.assertFalse(self.db.bestand())
        self.assertEqual(neu["budget"], 0)

if __name__ == "__main__":
    unittest.main()
