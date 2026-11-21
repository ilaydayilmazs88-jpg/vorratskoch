"""Redaktioneller Startkatalog. Preise in Cent pro Packung, Mengen pro Portion."""
from dataclasses import dataclass

# Die Richtwerte können Anwender in der Oberfläche an ihren Einkauf anpassen.
# Name, Einheit, Packungsmenge, Beispielpreis
PRODUKTE = [
    ("Ei", "Stk", 6, 189), ("Spinat", "g", 450, 159),
    ("Tomate", "g", 500, 179), ("Naturjoghurt", "g", 500, 119),
    ("Kräuterquark", "g", 250, 149), ("Quark", "g", 250, 109),
    ("Couscous", "g", 500, 99), ("Reis", "g", 500, 139),
    ("Nudeln", "g", 500, 99), ("Kartoffel", "g", 1000, 199),
    ("Karotte", "g", 1000, 119), ("Zucchini", "g", 500, 169),
    ("Paprika", "g", 500, 239), ("Zwiebel", "g", 500, 99),
    ("Haferflocken", "g", 500, 79), ("Banane", "Stk", 1, 29),
    ("Apfel", "Stk", 1, 49), ("Milch", "ml", 1000, 109),
    ("Haferdrink", "ml", 1000, 129), ("Rote Linsen", "g", 500, 169),
    ("Passierte Tomaten", "g", 500, 89), ("Brot", "g", 500, 179),
    ("Feta", "g", 200, 199), ("Reibekäse", "g", 150, 179),
    ("Mais (abgetropft)", "g", 285, 99), ("Kichererbsen (abgetropft)", "g", 240, 89),
    ("Kidneybohnen (abgetropft)", "g", 240, 89), ("Tortilla", "Stk", 6, 169),
    ("Champignon", "g", 250, 159), ("Butter", "g", 250, 209),
    ("Öl", "ml", 500, 159),
    ("Gurke", "g", 400, 89), ("Tofu", "g", 200, 189), ("Brokkoli", "g", 500, 179),
    ("Erdnussmus", "g", 350, 279), ("Sojasauce", "ml", 250, 169), ("Hirse", "g", 500, 179),
    ("Bulgur", "g", 500, 149), ("Basilikum", "g", 15, 129), ("Mozzarella", "g", 125, 99),
    ("Tiefkühlerbsen", "g", 450, 129), ("Zitronensaft", "ml", 200, 99), ("Kokosmilch", "ml", 400, 159),
    ("Lauch", "g", 500, 159), ("Kürbis", "g", 1000, 199), ("Mehl", "g", 1000, 79),
    ("Birne", "Stk", 1, 59), ("Rosinen", "g", 200, 119), ("Weiße Bohnen", "g", 240, 89),
]

@dataclass(frozen=True)
class Rezept:
    name: str
    minuten: int
    zutaten: tuple
    anleitung: str

# Jede Zutatenposition enthält Original, benötigte Menge und ggf. geeignete
# Alternativen aus dem Vorrat. Diese Regeln gelten nur für das jeweilige Rezept.
REZEPTE = [
    Rezept("Knuspertofu mit Brokkoli", 25, (("Tofu", 120), ("Brokkoli", 150), ("Sojasauce", 12), ("Öl", 5)), "Brokkoli acht Minuten dämpfen. Tofuwürfel im Öl goldbraun braten. Brokkoli zugeben und mit Sojasauce ablöschen."),
    Rezept("Hirse mit Ofenkürbis", 35, (("Hirse", 65), ("Kürbis", 170), ("Feta", 45), ("Öl", 5)), "Kürbis in Öl wenden und bei 200 °C etwa 25 Minuten rösten. Hirse nach Packungsangabe garen und mit Kürbis und Feta servieren."),
    Rezept("Bulgur-Gurken-Salat", 18, (("Bulgur", 70), ("Gurke", 100), ("Zitronensaft", 10), ("Naturjoghurt", 45)), "Bulgur garen und abkühlen lassen. Gurke würfeln, mit Zitronensaft und Joghurt unterheben."),
    Rezept("Caprese-Brot", 8, (("Brot", 100), ("Mozzarella", 60), ("Tomate", 100), ("Basilikum", 3)), "Brot rösten, mit Mozzarella und Tomatenscheiben belegen. Basilikum darüberzupfen."),
    Rezept("Grüne Erbsensuppe", 25, (("Tiefkühlerbsen", 150), ("Kartoffel", 110), ("Lauch", 40)), "Kartoffeln und Lauch klein schneiden, mit Wasser bedecken und weich kochen. Erbsen zugeben, durchgaren und pürieren."),
    Rezept("Kokos-Linsen mit Reis", 30, (("Rote Linsen", 60), ("Kokosmilch", 100), ("Reis", 55), ("Karotte", 60)), "Reis garen. Linsen und Karottenwürfel mit Kokosmilch und Wasser weich köcheln. Zusammen servieren."),
    Rezept("Erdnussnudeln mit Gurke", 18, (("Nudeln", 90), ("Erdnussmus", 20), ("Sojasauce", 10), ("Gurke", 80)), "Nudeln garen. Erdnussmus, Sojasauce und etwas Kochwasser glatt rühren. Mit Nudeln und Gurkenstreifen mischen."),
    Rezept("Birnen-Hirsebrei", 22, (("Hirse", 55), ("Milch", 180, "Haferdrink"), ("Birne", 1), ("Rosinen", 15)), "Hirse mit Milch und etwas Wasser weich kochen. Birne würfeln und mit den Rosinen zuletzt mitgaren."),
    Rezept("Kartoffel-Lauch-Pfanne", 32, (("Kartoffel", 220), ("Lauch", 100), ("Öl", 8), ("Reibekäse", 25)), "Kartoffelwürfel vorgaren, abgießen und im Öl rösten. Lauchringe zugeben, weich dünsten und mit Käse bestreuen."),
    Rezept("Bohnenaufstrich auf Brot", 9, (("Weiße Bohnen", 100), ("Zitronensaft", 8), ("Öl", 5), ("Brot", 90)), "Vorgegarte Bohnen abspülen und mit Zitronensaft, Öl und einem Löffel Wasser zerdrücken. Auf das Brot streichen."),
    Rezept("Herzhafte Gemüsepfannkuchen", 23, (("Mehl", 65), ("Ei", 1), ("Milch", 100, "Haferdrink"), ("Zucchini", 80), ("Öl", 6)), "Mehl mit Ei und Milch verrühren. Zucchini raspeln und untermischen. Kleine Pfannkuchen im Öl von beiden Seiten durchbacken."),
    Rezept("Brokkoli-Pasta mit Mozzarella", 20, (("Nudeln", 90), ("Brokkoli", 130), ("Mozzarella", 50)), "Nudeln garen, in den letzten Minuten kleine Brokkoliröschen mitkochen. Abgießen und mit Mozzarellawürfeln mischen."),
    Rezept("Spinat-Omelett mit Dip", 18,
           (("Ei", 2), ("Spinat", 80), ("Kräuterquark", 60, "Naturjoghurt", "Quark")),
           "Spinat waschen und in einer beschichteten Pfanne mit etwas Wasser zusammenfallen lassen. Eier verquirlen, zugeben und bei kleiner Hitze vollständig stocken lassen. Mit dem gewählten Dip servieren."),
    Rezept("Tomaten-Couscous", 10, (("Couscous", 70), ("Tomate", 120)),
           "Couscous nach Packungsangabe mit heißem Wasser quellen lassen. Tomaten würfeln und unterheben."),
    Rezept("Spinat-Tomaten-Pfanne mit Feta", 22,
           (("Spinat", 100), ("Tomate", 120), ("Feta", 60)),
           "Tomaten würfeln und mit einem Schuss Wasser in der Pfanne dünsten. Spinat zugeben, zusammenfallen lassen und den Feta darüberbröseln."),
    Rezept("Kartoffeltaler mit Dip", 30, (("Kartoffel", 230), ("Ei", 1), ("Öl", 5), ("Kräuterquark", 60, "Quark", "Naturjoghurt")),
           "Kartoffeln grob reiben, ausdrücken und mit dem Ei mischen. Kleine, dünne Taler im Öl von beiden Seiten durchbraten. Dip dazu servieren."),
    Rezept("Bunter Couscous mit Hülsenfrüchten", 15,
           (("Couscous", 70), ("Kichererbsen (abgetropft)", 100, "Kidneybohnen (abgetropft)"), ("Paprika", 80, "Tomate")),
           "Couscous nach Packungsangabe quellen lassen. Vorgegarte Hülsenfrüchte abspülen, Gemüse würfeln und alles mischen."),
    Rezept("Linsen-Tomaten-Suppe", 25, (("Rote Linsen", 70), ("Passierte Tomaten", 150), ("Karotte", 70)),
           "Linsen abspülen. Karotte würfeln. Beides mit passierten Tomaten und Wasser köcheln lassen, bis die Linsen weich sind. Nach Wunsch pürieren."),
    Rezept("Gemüsereis mit Ei", 28, (("Reis", 75), ("Ei", 1), ("Karotte", 100, "Zucchini"), ("Öl", 5)),
           "Reis garen. Gemüse klein schneiden, in Öl dünsten und den Reis zugeben. Ei einrühren und vollständig stocken lassen."),
    Rezept("Cremige Spinatnudeln", 20, (("Nudeln", 90), ("Spinat", 100), ("Quark", 50, "Naturjoghurt", "Kräuterquark")),
           "Nudeln kochen und etwas Kochwasser aufheben. Spinat darin dünsten. Pfanne vom Herd nehmen und Nudeln und gewählte Creme unterheben."),
    Rezept("Apfel-Porridge", 12, (("Haferflocken", 50), ("Milch", 170, "Haferdrink"), ("Apfel", 1)),
           "Apfel würfeln. Flocken, Apfel und gewählten Drink unter Rühren leicht köcheln lassen, bis die gewünschte Konsistenz erreicht ist."),
    Rezept("Bananen-Hafer-Pancakes", 15, (("Banane", 1), ("Ei", 1), ("Haferflocken", 40), ("Öl", 5)),
           "Banane zerdrücken, Ei und fein zerkleinerte Haferflocken untermischen. Kleine Pancakes bei mittlerer Hitze im Öl von beiden Seiten durchbacken."),
    Rezept("Ofenkartoffeln mit Möhrendip", 40,
           (("Kartoffel", 250), ("Karotte", 60), ("Quark", 80, "Naturjoghurt", "Kräuterquark"), ("Öl", 5)),
           "Kartoffeln in Spalten schneiden und mit Öl bei 200 °C etwa 30 Minuten backen. Karotte fein reiben, mit der gewählten Dip-Basis verrühren und dazu reichen."),
    Rezept("Tomaten-Käse-Toast", 12, (("Brot", 100), ("Tomate", 80), ("Reibekäse", 40, "Feta")),
           "Brot mit Tomatenscheiben und Käse belegen, im heißen Ofen oder unter einem Deckel in der Pfanne überbacken."),
    Rezept("Pilzpfanne auf Brot", 15, (("Brot", 90), ("Champignon", 120), ("Zwiebel", 30), ("Butter", 8)),
           "Zwiebel und Pilze klein schneiden und in Butter gut durchbraten. Brot rösten und mit den Pilzen belegen."),
    Rezept("Bohnen-Mais-Wrap", 14, (("Tortilla", 1), ("Kidneybohnen (abgetropft)", 90, "Kichererbsen (abgetropft)"), ("Mais (abgetropft)", 50), ("Naturjoghurt", 30, "Quark")),
           "Vorgegarte Bohnen und Mais abspülen und erwärmen. Tortilla kurz erwärmen, mit der Creme bestreichen, füllen und einrollen."),
    Rezept("Paprika-Linsen-Reis", 30, (("Reis", 60), ("Rote Linsen", 40), ("Paprika", 90, "Zucchini"), ("Passierte Tomaten", 100)),
           "Reis und Linsen abspülen. Gemüse würfeln und mit Reis, Linsen, passierten Tomaten und ausreichend Wasser weich köcheln. Garzeiten auf den Packungen beachten."),
    Rezept("Bananen-Joghurt mit Hafer", 5, (("Naturjoghurt", 150, "Quark"), ("Banane", 1), ("Haferflocken", 35)),
           "Banane in Scheiben schneiden. Mit Joghurt oder Quark und den Haferflocken in einer Schale anrichten."),
    Rezept("Zucchini-Tomaten-Pasta", 22, (("Nudeln", 90), ("Zucchini", 100), ("Tomate", 90), ("Öl", 5)),
           "Nudeln garen. Zucchini würfeln und in Öl anbraten. Tomate zugeben, weich dünsten und die Nudeln unterheben."),
    Rezept("Karotten-Kartoffel-Stampf", 27, (("Kartoffel", 180), ("Karotte", 100), ("Milch", 40, "Haferdrink")),
           "Kartoffeln und Karotte schälen, würfeln und in Wasser weich kochen. Abgießen, mit warmer Milch oder Haferdrink stampfen."),
]
