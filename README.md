# Vorratskoch

Eine lokale Python-Anwendung für die Frage „Was kann ich mit meinem Vorrat kochen und wie viel muss ich dafür heute zusätzlich ausgeben?“

## Pitch Deck

Die [HTML-Präsentation](pitch-deck/index.html) umfasst zwölf Folien mit verlinkten Quellen. Öffne `pitch-deck/index.html` im Browser und blättere mit den Pfeiltasten. Über **Alle Folien** kannst du auch direkt zu einer Folie springen. Die Druckansicht enthält alle zwölf Folien. Die Präsentation läuft ohne Python und ohne Internetverbindung. Externe Quellen brauchen Internetzugang.

Für GitHub gehört `pitch-deck/` neben diesen README. Wenn ihr GitHub Pages für dieses Verzeichnis einrichtet, ist die Präsentation unter `/pitch-deck/` relativ zum veröffentlichten Projektpfad erreichbar. Der Python-Prototyp wird separat lokal gestartet.

Für die Präsentationszeit von 8–10 Minuten sind rund 9 Minuten eingeplant. Verteilt die Abschnitte so, dass alle Teammitglieder einen Teil übernehmen.

- **2 Minuten** für die Leitfrage, das Problem und den Kochfall auf Folien 1–3.
- **2 Minuten** für die kurze Prototypvorführung zu Folie 4. Den Beispielvorrat vorher eintragen und den Premium-Test aktivieren.
- **3 Minuten** für Wettbewerb, Markt, Zielgruppen und Geschäftsmodell auf Folien 5–9.
- **2 Minuten** für Zahlungsbereitschaft und Roadmap auf Folien 10–11. Die Quellenfolie bleibt während der Diskussion griffbereit.

## Starten

Unter Windows den gesamten Projektordner entpacken und **Restekueche-starten.cmd** doppelklicken. Die Anwendung braucht Python ab 3.10 mit Tkinter und SQLite. Sie verwendet ausschließlich die Python-Standardbibliothek. Der Windows-Starter sucht eine vorhandene Python-Installation und berücksichtigt auch das mit IBM SPSS Statistics installierte Python.

Alternativ im entpackten Projektordner `python app.py` ausführen. Unter macOS und Linux lautet der Befehl je nach Installation `python3 app.py`. Ob Tkinter vorhanden ist, lässt sich mit `python -m tkinter` prüfen.

## Auf GitHub ablegen und im Browser ausführen

### Repository veröffentlichen

Öffne den Ordner `Budget-Restekueche` in VS Code. Wähle über `Strg+Umschalt+P` **Publish to GitHub** und melde dich im Browser mit deinem GitHub-Konto an. Als Projektname eignet sich `vorratskoch`. Wähle für die gemeinsame Bearbeitung ein privates Repository. Git muss für VS Code verfügbar sein. GitHub speichert die Dateien, `git push` überträgt spätere Änderungen.

### App und Pitch Deck in GitHub Codespaces öffnen

1. Öffne das Repository auf GitHub und wähle **Code → Codespaces → Create codespace on main**. Der Codespace nutzt die mitgelieferte Python-Konfiguration.
2. Öffne im Online-Editor ein Terminal und starte den Server im Repository-Ordner.

   ```sh
   python -m oberflaeche --codespaces
   ```

3. Öffne im Tab **Ports** den Eintrag **8000 · Vorratskoch und Pitch Deck** im Browser. Die App steht unter `/`, das Pitch Deck unter `/pitch-deck/`. Beide URLs stehen auch im Terminal.
4. Lass den Port auf **Private**. Beende den Server mit `Strg+C` und stoppe den Codespace nach dem Test. Lokale Daten und die Daten im Codespace liegen in getrennten SQLite-Dateien. Für die Beispielabläufe des Kochassistenten genügt der eingebaute Modus.

[GitHub-Dokumentation zu Codespaces](https://docs.github.com/en/codespaces/developing-in-a-codespace/creating-a-codespace-for-a-repository) · [Portweiterleitung](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace)

### GitHub Pages und VS Code

GitHub Pages kann das statische Pitch Deck unter `/pitch-deck/` veröffentlichen. Die Python-App läuft für die Präsentation lokal oder im Codespace. Bei GitHub Free steht Pages für öffentliche Repositorys zur Verfügung. Das Deck lässt sich auch im privaten Codespace öffnen. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)

VS Code auf dem eigenen Rechner ist optional. Für Offline-Bearbeitung das Repo mit **Git: Clone** öffnen und `python app.py` ausführen. Die Anmeldung in VS Code dient dem Klonen privater Repos und dem Synchronisieren der Änderungen. Für Codespaces genügt das GitHub-Konto im Browser. [GitHub in VS Code](https://code.visualstudio.com/docs/sourcecontrol/github)

## Oberfläche

Nach dem Start öffnet sich die grafische Oberfläche im Standardbrowser. Python führt die Berechnungen lokal aus und bindet den Server ausschließlich an die Loopback-Adresse. Das Startfenster während der Nutzung geöffnet lassen. Ein Schließen des Startfensters beendet den Server.

- **Rezepte entdecken** enthält 112 internationale Rezepte von TheMealDB mit Fotos und Anleitungen. **Suchen oder importieren** akzeptiert einen Suchbegriff oder einen Rezeptlink. Die Onlinesuche zeigt importierbare Treffer von TheMealDB und ilaams.de. Links weiterer unterstützter Rezeptseiten können direkt in dasselbe Feld eingegeben werden. Über **Ins Kochbuch übernehmen** speicherst du Zutaten und Zubereitung lokal. Das ausgefüllte Herz kennzeichnet Rezepte in **Meine Merkliste**. Das **Budget-Kochbuch** umfasst 30 deutschsprachige Rezepte mit Portionsmengen und Zukaufberechnung.
- **Im Budget kochen** berechnet den gesamten Packungszukauf aus dem eigenen Vorrat. **Ohne Zukauf** findet Gerichte, deren Zutaten vollständig vorhanden sind. Bei einem leeren Vorrat führt ein direkter Link zur Erfassung. Die Budgetberechnung nutzt die mengenbasierten Rezepte des Budget-Kochbuchs. Online-Rezepte mit freien Mengenangaben sind in **Mein Kochbuch** lesbar.
- **Mein Vorrat** bietet Suche, Terminfilter und eine Sortierung nach Name, Termin oder Erfassungsreihenfolge. Über **Produkt online finden** kannst du eine deutschsprachige Packung für den deutschen Markt per Name oder EAN auswählen. Prüfe die vorgeschlagene Menge und wähle bei Bedarf eine datierte Preismeldung als Richtpreis. Name, Menge, Einheit und Aufbrauchtermin lassen sich über **Bearbeiten** ändern.
- **Code scannen** liest EAN-Strichcodes und QR-Codes mit Produktnummer per Kamera, USB-Scanner oder Eingabe. Unterstützt werden unter anderem GTIN-Nummern und GS1-Digital-Link-QR-Codes. Der Browser fragt beim Kamerastart nach der Freigabe. Produktname und verfügbare Mengen kommen von Open Food Facts. Vor dem Speichern können sie korrigiert oder einer Rezeptzutat zugeordnet werden.
- **Einkauf & Preise** bündelt die öffentlichen Preisbeobachtungen, Partnerangebote und den eigenen Preiskatalog. Im Reiter **Preisvergleich** kannst du für Deutschland, Österreich und die Schweiz nach Stadt, Region und Meldedatum filtern. Für einen einzelnen Meldetag wählst du dasselbe Datum in beiden Feldern. Zu Packungen und Grundpreisen erscheint die neueste passende Meldung je Filiale. Unter **Mein Preiskatalog** zeigt **Apfel** die bis zu drei günstigsten gemeldeten Händler nach Kilopreis. Eigene Preisbeobachtungen und Richtpreise für die Budgetsuche lassen sich in diesem Bereich pflegen.
- **Mein Profil** unten in der Navigation speichert deinen Anzeigenamen lokal. Budget und Portionen stellst du unter **Im Budget kochen** ein. Die App merkt sich die Werte der letzten bestätigten Suche mit Zukauf. Die Rezeptdetails zeigen die verwendeten Vorräte, mögliche Ersatzzutaten und die Einkaufsliste mit Packungspreisen.
- **Premium entdecken** zeigt die geplanten 3,99 € pro Monat. Der lokale Test ist kostenlos und lässt sich jederzeit beenden. Premium schaltet persönliche Angebotstipps, die Einkaufsplanung für bis zu sieben Tage und die optionale Anbindung eines lokalen KI-Modells frei.
- **Partnerangebote** vergleicht simulierte Angebote von Lidl, REWE und EDEKA für gleich große Beispielpackungen. Der laufende Server prüft die Daten alle 15 Minuten. Mit **Angebote prüfen** lässt sich ein Abruf direkt auslösen. Das Modell für bezahlte Angebotsplatzierungen wird mit Beispielpartnern und Beispielpreisen gezeigt.
- **Angebote für dich** nutzt lokal erfasste Kaufdaten. Ab zwei verschiedenen Kauftagen innerhalb von 60 Tagen gilt ein Produkt als regelmäßig gekauft. Günstigere passende Packungen erscheinen mit Preisvorteil und Vorratsstatus. Ein Punkt in der Navigation meldet neue Tipps zu knappen Vorräten. Unter **Beispiel testen** stehen ein Beispielvorrat und eine Beispielhistorie zur Verfügung.
- **Einkauf und Woche planen** berücksichtigt die vorhandenen Mengen, Aufbrauchtermine, regelmäßig gekaufte Zutaten und gültige Angebote für einen Einkauf am Planungstag. Die Einkaufsliste weist benötigte Packungen, Händler und geschätzte Ersparnis gegenüber bekannten Katalogrichtpreisen aus. Wo ein passendes Angebot fehlt, nutzt der Planer den Katalogrichtpreis. Optionale Nachkäufe aus der Historie stehen außerhalb des Planbudgets.
- **Kochassistent** gehört zu Premium. **Mein Vorrat** listet deine Lebensmittel und Aufbrauchtermine im Chat. **Preise vergleichen** fragt nach Produktname oder EAN und zeigt passende Händler, Preise und Quellen direkt im Gespräch. Auf „Nimm das Beispielangebot von EDEKA in den Preiskatalog“ folgt eine Bestätigung im Chat. Für den Vorrat kannst du vor dem Speichern die Menge und den Aufbrauchtermin anpassen. Bei mehreren passenden Treffern lässt sich das Angebot über seine Nummer oder die Schaltflächen auswählen.

Rezeptfotos, Zutatenbilder und die internationale Grundauswahl stammen von [TheMealDB](https://www.themealdb.com/api.php). Der verwendete Testschlüssel ist für den Bildungsprototyp vorgesehen. Bilddatei `web/fotos/menemen.jpg` von [FakirNL](https://commons.wikimedia.org/wiki/File:Menemen_in_pan.jpg), Größenvariante in 960 px, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Produktdaten stammen von [Open Food Facts](https://world.openfoodfacts.org/), Preisdaten von [Open Prices](https://prices.openfoodfacts.org/) (ODbL). Für die lokale Kameraerkennung liegt ZXing Browser einschließlich Lizenz im Ordner web.

## Wie die Empfehlung zustande kommt

Die 30 hinterlegten Budget-Rezepte enthalten Zutatenmengen für eine Portion. Die App skaliert diese auf die gewünschte Portionszahl (1–20). Die hinterlegten Zeiten sind Richtwerte pro Gericht. Die Suche verwendet gespeicherte Vorräte mit dem frühesten Aufbrauchtermin zuerst. Zutaten mit vergangenem persönlichem Aufbrauchtermin werden für den Einkauf wie fehlende Zutaten behandelt.

Für ausgewählte Rezepte sind gleichwertig dosierbare Alternativen hinterlegt. Die Suche kann Original und Ersatz kombinieren, wenn jeweils nur Teilmengen vorhanden sind. Eine Ersatz-Zutat kommt aus dem Vorrat. Bleibt danach Bedarf, wird die fehlende Originalzutat eingekauft. Die App rundet den Bedarf je Produkt auf ganze Packungen auf. Alle Geldbeträge werden in Cent berechnet. Bei vorhandenem Vorrat fallen für diese Menge heute 0 € Zukauf an.

| Priorität | Reihenfolge innerhalb des Budgets |
|---|---|
| Günstig | Geringster Zukauf, dann mehr bald fällige Vorratszutaten, dann kürzere Zeit |
| Schnell | Kürzere Zeit, dann geringerer Zukauf, dann mehr bald fällige Vorratszutaten |
| Bald fällig | Mehr unterschiedliche genutzte Vorratszutaten mit Termin zwischen heute und in drei Tagen, dann geringerer Zukauf, dann kürzere Zeit |
| Vorrat nutzen | Mehr verschiedene vorhandene Zutaten verwenden, dann geringerer Zukauf |
| Wenig Zukauf | Möglichst wenige Packungen kaufen, dann geringerer Zukauf |

Ein unbekannter Preis ist nur relevant, wenn das Produkt gekauft werden müsste. Solche Gerichte erscheinen unter den bestätigten Budgettreffern mit dem Vermerk **offen**. Ein selbst erfasstes Lebensmittel wird beim Suchen berücksichtigt, sobald es in einem Rezept oder einer Ersatzregel vorkommt. Wasser gehört zu den vorausgesetzten Küchenzutaten. Die Suche verändert den gespeicherten Vorrat nicht. Nach dem Kochen kann die Restmenge im Vorrat angepasst werden.

## Kurzer Probelauf

Für eine Portion **2 Eier, 100 g Spinat, 60 g Naturjoghurt und 120 g Tomaten** eintragen. Beim Eingeben die Katalognamen **Ei** und **Tomate** wählen. Als Aufbrauchtermin für den Spinat morgen und für die Tomate übermorgen eintragen. Bei 2 € Budget, unveränderten Beispielpreisen und diesem Vorrat erscheinen je nach Priorität folgende Gerichte oben:

| Priorität | Erstes Gericht | Geschätzter Zukauf |
|---|---|---|
| Günstig | Spinat-Omelett mit Dip, mit vorhandenem Naturjoghurt anstelle von Kräuterquark | 0,00 € |
| Schnell | Tomaten-Couscous, eine Packung Couscous | 0,99 € |
| Bald fällig | Spinat-Tomaten-Pfanne mit Feta, verwendet beide bald fälligen Zutaten | 1,99 € |

Ein Budget von 0 € lässt das Omelett weiterhin zu. Die Detailansicht beziffert den vermiedenen Kauf der Packung Kräuterquark mit 1,49 €.

## Optionaler lokaler KI-Assistent

Der Chat startet im lokalen Modus. Im Premium-Test kannst du für freie Rezeptfragen zusätzlich Ollama nutzen. Dafür Ollama installieren und starten und einmalig `ollama pull qwen3:4b` im Terminal ausführen. Unter **Chat und optionales Sprachmodell** kannst du einen installierten Modellnamen eintragen und prüfen, ob der lokale Dienst antwortet und das Modell vorhanden ist. Die App-Aktionen der Schnellauswahl und erkannte Preisvergleiche laufen direkt über Vorratskoch. [Ollama unter Windows](https://docs.ollama.com/windows) · [Modell Qwen3 4B](https://ollama.com/library/qwen3:4b)

Zum Ausprobieren: „Ich habe 2 Eier, 100 g Spinat und 60 g Naturjoghurt. Was kann ich für 0 € kochen?“ Danach: „Und wenn ich höchstens 10 Minuten Zeit habe?“ Der Assistent kann nach Mengen fragen und das Python-Werkzeug zur Rezeptsuche aufrufen. Nach einem Werkzeugaufruf zeigt die Anwendung die berechneten Treffer direkt an. Die Interpretation der Texteingabe hängt vom verwendeten Textmodell ab.

„Welche Angebote passen zu meinen Einkäufen?“ und „Erstelle einen Wochenplan für 14 € für eine Person“ rufen im Premium-Test die lokale Angebots- und Planungslogik auf. Der Ablauf funktioniert auch ohne Sprachmodell. „Was sollte ich bald aufbrauchen?“ führt schon in der kostenlosen Basisversion zu Aufbrauchterminen und passenden Rezeptideen aus dem eigenen Vorrat.

Mengen aus dem Chat ersetzen für die genannte Zutat vorübergehend den gesamten gespeicherten Bestand in der jeweiligen Suche. Der Gesprächsverlauf lebt im Arbeitsspeicher. Ein Neuladen der Browserseite verwirft diese Angaben und verwendet wieder die aktuellen Einstellungen der manuellen Suche. Vorrats- und Preisänderungen werden über die entsprechenden Formulare gespeichert.

## Projektaufbau und Tests

- `app.py` startet die Anwendung unter Windows, macOS und Linux. `oberflaeche.py` enthält den HTTP-Server und den Start für Codespaces. Die Browseroberfläche liegt im Ordner `web/`.
- `kueche.py` enthält den SQLite-Speicherpfad, die Datenhaltung, Mengenberechnung, Budgetfilter und Sortierung.
- `katalog.py` enthält die kommentierten Rezept-, Ersatz- und Packungsdaten.
- `assistent.py` verbindet das lokale Sprachmodell mit der Rezeptsuche.
- `test_restekueche.py` prüft die fachlichen Regeln, Datenhaltung und KI-Werkzeuganbindung mit simulierten Modellantworten.

Die Tests lassen sich im Projektordner mit `python -m unittest -v` ausführen. Unter Windows liegt die eigene SQLite-Datenbank in `%LOCALAPPDATA%\Budget-Restekueche\kueche.sqlite3`. Auf anderen Systemen liegt sie unter `$XDG_DATA_HOME/Budget-Restekueche` beziehungsweise `~/.local/share/Budget-Restekueche`.
