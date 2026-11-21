"""Budget-Resteküche · Python-Desktopanwendung für Windows, macOS und Linux."""
from datetime import date
import os
import queue
import sqlite3
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText

from assistent import antwort
from kueche import (EINHEITEN, PRIORITAETEN, Speicher, datenpfad, datum, deutsches_datum,
                    details, euro, ganz, geld, schluessel, suchen)

PAPIER = "#f8f7f2"
DUNKEL = "#193d33"
GRUEN = "#27634f"
GRAU = "#52645b"
HELL = "#dbe8da"
WEISS = "#ffffff"
FONT = "Segoe UI"

def feld(parent, titel, widget, spalte):
    ttk.Label(parent, text=titel, style="Hint.TLabel").grid(row=0, column=spalte, sticky="w", padx=(0, 10))
    widget.grid(row=1, column=spalte, sticky="ew", padx=(0, 10), pady=(4, 0))

def tabelle(parent, spalten):
    box = ttk.Frame(parent)
    tree = ttk.Treeview(box, columns=[s[0] for s in spalten], show="headings", selectmode="browse")
    for key, label, breite in spalten:
        tree.heading(key, text=label)
        tree.column(key, width=breite, minwidth=45, stretch=key == spalten[0][0])
    scroll = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    tree.tag_configure("band", background="#f1f5ee")
    return box, tree

def textfeld(parent):
    return ScrolledText(parent, wrap="word", height=8, width=28, font=(FONT, 10),
                        bg=WEISS, fg=DUNKEL, relief="flat", padx=14, pady=12, state="disabled")

def anzeigen(widget, text):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.configure(state="disabled")

class App:
    def __init__(self, root, speicher):
        self.root, self.speicher = root, speicher
        root.title("Budget-Resteküche")
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{min(1180, sw-40)}x{min(780, sh-90)}")
        root.minsize(min(820, sw-40), min(570, sh-90))
        self.stil()
        banner = tk.Frame(root, bg=DUNKEL)
        banner.pack(fill="x")
        tk.Label(banner, text="Budget-Resteküche", font=(FONT, 23, "bold"),
                 bg=DUNKEL, fg="#f7f6e9").pack(side="left", padx=22, pady=13)
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill="both", expand=True, padx=16, pady=(12, 6))
        self.tabs = []
        for titel in ("Rezepte finden", "Mein Vorrat", "Packungspreise", "KI-Assistent"):
            tab = ttk.Frame(self.notebook, padding=(14, 9))
            self.notebook.add(tab, text=titel)
            self.tabs.append(tab)
        self.status = tk.StringVar(value="Bereit")
        ttk.Label(root, textvariable=self.status, style="Hint.TLabel").pack(anchor="w", padx=23, pady=(0, 6))
        self.resultate, self.chats, self.chatstatus = {}, [], None
        self.post = queue.Queue()
        self.busy = False
        self.suchseite()
        self.vorratsseite()
        self.preisseite()
        self.chatseite()
        self.aktualisieren()
        root.protocol("WM_DELETE_WINDOW", self.schliessen)

    def stil(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        self.root.configure(bg=PAPIER)
        style.configure(".", font=(FONT, 10), background=PAPIER, foreground=DUNKEL)
        style.configure("TNotebook", background=PAPIER, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(16, 8), background="#e8ece4")
        style.map("TNotebook.Tab", background=[("selected", DUNKEL)], foreground=[("selected", WEISS)])
        style.configure("Title.TLabel", font=(FONT, 17, "bold"))
        style.configure("Hint.TLabel", foreground=GRAU)
        style.configure("TButton", padding=(10, 5))
        style.configure("Action.TButton", background=GRUEN, foreground=WEISS)
        style.map("Action.TButton", background=[("active", DUNKEL), ("disabled", GRAU)])
        style.configure("Treeview", background=WEISS, fieldbackground=WEISS, rowheight=28)
        style.configure("Treeview.Heading", background=HELL, padding=5, font=(FONT, 9, "bold"))
        style.map("Treeview", background=[("selected", GRUEN)], foreground=[("selected", WEISS)])
        style.configure("TEntry", fieldbackground=WEISS)
        style.configure("TCombobox", fieldbackground=WEISS)

    def aktion(self, funktion):
        try:
            funktion()
        except (ValueError, sqlite3.Error) as exc:
            messagebox.showerror("Eingabe prüfen", str(exc), parent=self.root)

    def titel(self, parent, titel, hinweis):
        ttk.Label(parent, text=titel, style="Title.TLabel").pack(anchor="w")
        ttk.Label(parent, text=hinweis, style="Hint.TLabel", wraplength=820).pack(anchor="w", pady=(2, 9))

    def suchseite(self):
        tab = self.tabs[0]
        self.titel(tab, "Was koche ich heute?", "Wähle Budget, Portionen und Priorität. Der Zukauf umfasst die ganzen Packungen, die dir für das Gericht fehlen.")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(0, 9))
        self.budget, self.port, self.zeit, self.prio = [tk.StringVar(value=v) for v in ("2,00", "1", "", PRIORITAETEN[0])]
        feld(row, "Zukaufbudget (€)", ttk.Entry(row, textvariable=self.budget, width=14), 0)
        feld(row, "Portionen", ttk.Spinbox(row, from_=1, to=20, width=7, textvariable=self.port), 1)
        feld(row, "Max. Minuten", ttk.Entry(row, textvariable=self.zeit, width=10), 2)
        feld(row, "Priorität", ttk.Combobox(row, textvariable=self.prio, values=PRIORITAETEN, state="readonly", width=13), 3)
        ttk.Button(row, text="Rezepte finden", style="Action.TButton", command=lambda: self.aktion(self.suche)).grid(row=1, column=4, sticky="s")
        self.info = tk.StringVar()
        resultbar = ttk.Frame(tab)
        resultbar.pack(fill="x", pady=(0, 8))
        ttk.Label(resultbar, textvariable=self.info, wraplength=560).pack(side="left")
        ttk.Button(resultbar, text="Vorrat erfassen", command=lambda: self.notebook.select(self.tabs[1])).pack(side="right")
        panes = ttk.Panedwindow(tab, orient="horizontal")
        panes.pack(fill="both", expand=True)
        box, self.liste = tabelle(panes, [("name", "Gericht", 200), ("geld", "Zukauf", 78), ("zeit", "Dauer", 65)])
        panes.add(box, weight=5)
        self.rezepttext = textfeld(panes)
        panes.add(self.rezepttext, weight=6)
        self.liste.bind("<<TreeviewSelect>>", lambda e: self.zeige_rezept())
        self.rezepttext.tag_configure("titel", font=(FONT, 14, "bold"), foreground=DUNKEL, spacing3=5)
        self.rezepttext.tag_configure("kopf", font=(FONT, 10, "bold"), foreground=GRUEN, spacing1=6)

    def suchwerte(self):
        return dict(budget=geld(self.budget.get()), portionen=ganz(self.port.get(), "Portionen", 20),
                    prioritaet=self.prio.get(), zeit=ganz(self.zeit.get(), "Zeitlimit", 1440) if self.zeit.get().strip() else None)

    def suche(self):
        erg = suchen(self.produkte, self.bestand, **self.suchwerte())
        self.liste.delete(*self.liste.get_children())
        self.resultate = {}
        for i, p in enumerate(erg.treffer + erg.unklar):
            key = str(i)
            self.resultate[key] = p
            self.liste.insert("", "end", iid=key, tags=("band",) if i % 2 else (),
                              values=(p.rezept.name, euro(p.preis) if p.preis is not None else "offen", f"{p.rezept.minuten} Min."))
        info = f"{len(erg.treffer)} im Budget · {erg.zu_teuer} über Budget · {len(erg.unklar)} mit offenem Preis"
        if not erg.treffer and erg.ab_preis is not None:
            info += f"  |  Günstigster bekannter Zukauf: {euro(erg.ab_preis)}"
        self.info.set(info)
        if self.resultate:
            self.liste.selection_set("0")
            self.zeige_rezept()
        else:
            hinweis = "Trage zuerst die Lebensmittel ein, die du zu Hause hast. Mit „Vorrat erfassen“ gelangst du zur Eingabe." if not self.bestand else "Prüfe dein Budget, das Zeitlimit oder ergänze deinen Vorrat."
            anzeigen(self.rezepttext, "Kein passendes Gericht.\n\n" + hinweis)
        self.status.set(f"Suche mit {len(self.bestand)} gespeicherten Vorratsposten · Preise sind lokale Schätzwerte.")

    def zeige_rezept(self):
        auswahl = self.liste.selection()
        if not auswahl or auswahl[0] not in self.resultate:
            return
        p = self.resultate[auswahl[0]]
        w = self.rezepttext
        w.configure(state="normal")
        w.delete("1.0", "end")
        w.insert("end", p.rezept.name + "\n", "titel")
        preis = euro(p.preis) if p.preis is not None else "unbekannt · Budget offen"
        w.insert("end", f"{p.portionen} Portion(en)   ·   {p.rezept.minuten} Minuten\nGeschätzter Zukauf: {preis}\nBald fällige Zutaten genutzt: {p.dringend}\n")
        w.insert("end", "\nVorrat und Einkauf\n", "kopf")
        w.insert("end", details(p, self.produkte) + "\n")
        w.insert("end", "\nZubereitung\n", "kopf")
        w.insert("end", p.rezept.anleitung)
        w.configure(state="disabled")

    def vorratsseite(self):
        tab = self.tabs[1]
        self.titel(tab, "Mein Vorrat", "Erfasse jede Packung separat, wenn die Termine unterschiedlich sind. „Bald fällig“ umfasst heute und die nächsten drei Tage. Vergangene Aufbrauchtermine werden bei der Suche ausgelassen.")
        row = ttk.Frame(tab)
        row.pack(fill="x")
        self.name, self.menge, self.einheit, self.termin = [tk.StringVar(value=v) for v in ("", "", "g", "")]
        self.namebox = ttk.Combobox(row, textvariable=self.name, width=26)
        feld(row, "Lebensmittel", self.namebox, 0)
        feld(row, "Menge", ttk.Entry(row, textvariable=self.menge, width=8), 1)
        feld(row, "Einheit", ttk.Combobox(row, textvariable=self.einheit, values=EINHEITEN, width=5, state="readonly"), 2)
        feld(row, "Aufbrauchen bis (TT.MM.JJJJ)", ttk.Entry(row, textvariable=self.termin, width=20), 3)
        for ev in ("<<ComboboxSelected>>", "<FocusOut>"):
            self.namebox.bind(ev, self.passende_einheit)
        aktionen = ttk.Frame(tab)
        aktionen.pack(fill="x", pady=(8, 10))
        self.speichertext = tk.StringVar(value="Hinzufügen")
        ttk.Button(aktionen, textvariable=self.speichertext, style="Action.TButton",
                   command=lambda: self.aktion(self.vorrat_speichern)).pack(side="left")
        ttk.Button(aktionen, text="Neuer Eintrag", command=self.neu).pack(side="left", padx=6)
        ttk.Button(aktionen, text="Entfernen", command=lambda: self.aktion(self.loeschen)).pack(side="left")
        box, self.lagerliste = tabelle(tab, [("name", "Lebensmittel", 250), ("menge", "Vorrat", 110), ("bis", "Aufbrauchen bis", 145), ("status", "Verwendung", 135)])
        box.pack(fill="both", expand=True)
        self.akt_id = None
        self.lagerliste.bind("<<TreeviewSelect>>", self.lager_auswahl)

    def passende_einheit(self, event=None):
        artikel = self.namen.get(schluessel(self.name.get()))
        if artikel:
            self.einheit.set(artikel.einheit)

    def neu(self):
        self.akt_id = None
        self.lagerliste.selection_remove(*self.lagerliste.selection())
        self.name.set("")
        self.menge.set("")
        self.einheit.set("g")
        self.termin.set("")
        self.speichertext.set("Hinzufügen")
        self.namebox.focus_set()

    def lager_auswahl(self, event=None):
        auswahl = self.lagerliste.selection()
        if not auswahl:
            return
        b = next((b for b in self.bestand if str(b.id) == auswahl[0]), None)
        if b:
            self.akt_id = b.id
            self.name.set(b.name)
            self.einheit.set(self.produkte[b.name].einheit)
            self.menge.set(str(b.menge))
            self.termin.set(deutsches_datum(b.termin) if b.termin else "")
            self.speichertext.set("Änderung speichern")

    def vorrat_speichern(self):
        self.speicher.speichern(self.name.get(), self.menge.get(), self.einheit.get(), self.termin.get(), self.akt_id)
        self.neu()
        self.aktualisieren()
        self.status.set("Vorrat gespeichert. Die Rezeptliste wurde aktualisiert.")

    def loeschen(self):
        if self.akt_id is None:
            raise ValueError("Bitte einen Vorratsposten auswählen.")
        if messagebox.askyesno("Eintrag entfernen", f"{self.name.get()} aus dem Vorrat entfernen?", parent=self.root):
            self.speicher.entfernen(self.akt_id)
            self.neu()
            self.aktualisieren()

    def preisseite(self):
        tab = self.tabs[2]
        self.titel(tab, "Packungspreise", "Starte mit Beispielpreisen oder trage Preise aus deinem Einkauf ein. Ein leeres Preisfeld bedeutet „Preis offen“.")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(0, 10))
        self.artikel, self.pack, self.preis = [tk.StringVar() for _ in range(3)]
        feld(row, "Produkt", ttk.Entry(row, textvariable=self.artikel, state="readonly", width=27), 0)
        self.packlabel = tk.StringVar(value="Packungsmenge")
        ttk.Label(row, textvariable=self.packlabel, style="Hint.TLabel").grid(row=0, column=1, sticky="w")
        ttk.Entry(row, textvariable=self.pack, width=13).grid(row=1, column=1, padx=(0, 10), pady=(4, 0))
        feld(row, "Packungspreis (€)", ttk.Entry(row, textvariable=self.preis, width=15), 2)
        ttk.Button(row, text="Preis speichern", style="Action.TButton", command=lambda: self.aktion(self.preis_speichern)).grid(row=1, column=3)
        box, self.preisliste = tabelle(tab, [("name", "Lebensmittel", 250), ("pack", "Packungsgröße", 150), ("preis", "Packungspreis", 150)])
        box.pack(fill="both", expand=True)
        self.preisliste.bind("<<TreeviewSelect>>", self.preis_auswahl)

    def preis_auswahl(self, event=None):
        s = self.preisliste.selection()
        if s:
            p = self.produkte[s[0]]
            self.artikel.set(p.name)
            self.pack.set(str(p.packung))
            self.packlabel.set(f"Packungsmenge ({p.einheit})")
            self.preis.set(euro(p.preis).split()[0] if p.preis is not None else "")

    def preis_speichern(self):
        if not self.artikel.get():
            raise ValueError("Bitte zuerst ein Produkt auswählen.")
        wert = geld(self.preis.get()) if self.preis.get().strip() else None
        self.speicher.preis_setzen(self.artikel.get(), self.pack.get(), wert)
        self.aktualisieren()
        self.status.set("Packungsgröße und Preis gespeichert.")

    def aktualisieren(self):
        self.produkte = self.speicher.produkte()
        self.namen = {schluessel(n): p for n, p in self.produkte.items()}
        self.bestand = self.speicher.bestand()
        self.namebox["values"] = list(self.produkte)
        self.lagerliste.delete(*self.lagerliste.get_children())
        for i, b in enumerate(self.bestand):
            tage = (date.fromisoformat(b.termin) - date.today()).days if b.termin else None
            status = "Verfügbar"
            if tage is not None and tage < 0:
                status = "Termin vorbei"
            elif tage is not None and tage <= 3:
                status = "Bald fällig"
            self.lagerliste.insert("", "end", iid=str(b.id), tags=("band",) if i%2 else (),
                                   values=(b.name, f"{b.menge} {self.produkte[b.name].einheit}", deutsches_datum(b.termin), status))
        self.preisliste.delete(*self.preisliste.get_children())
        for i, p in enumerate(self.produkte.values()):
            self.preisliste.insert("", "end", iid=p.name, tags=("band",) if i%2 else (),
                                   values=(p.name, f"{p.packung} {p.einheit}", "offen" if p.preis is None else euro(p.preis)))
        if self.produkte:
            self.preisliste.selection_set(self.artikel.get() or next(iter(self.produkte)))
            self.preis_auswahl()
        try:
            self.suche()
        except ValueError:
            self.resultate.clear()
            self.liste.delete(*self.liste.get_children())
            self.info.set("Sucheinstellungen prüfen und erneut suchen.")
            anzeigen(self.rezepttext, "")

    def chatseite(self):
        tab = self.tabs[3]
        self.titel(tab, "Mit dem Kochassistenten suchen", "Der optionale Assistent nutzt Ollama auf diesem Rechner. Mengen aus dem Chat gelten nur für die Unterhaltung. Die Suche startet mit den Einstellungen unter „Rezepte finden“.")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(0, 8))
        ttk.Label(row, text="Lokales Modell").pack(side="left")
        self.modell = tk.StringVar(value=os.environ.get("RESTEKUECHE_MODELL", "qwen3:4b"))
        ttk.Entry(row, textvariable=self.modell, width=24).pack(side="left", padx=8)
        self.reset = ttk.Button(row, text="Neue Unterhaltung", command=self.chat_neu)
        self.reset.pack(side="right")
        self.protokoll = textfeld(tab)
        self.protokoll.pack(fill="both", expand=True)
        eingabe = ttk.Frame(tab)
        eingabe.pack(fill="x", pady=(8, 0))
        self.frage = tk.StringVar()
        entry = ttk.Entry(eingabe, textvariable=self.frage)
        entry.pack(side="left", fill="x", expand=True, ipady=4)
        entry.bind("<Return>", lambda e: self.aktion(self.senden))
        self.absenden = ttk.Button(eingabe, text="Senden", style="Action.TButton", command=lambda: self.aktion(self.senden))
        self.absenden.pack(side="right", padx=(8, 0))
        self.chat_neu()

    def chat_neu(self):
        self.chats = []
        self.chatstatus = None
        self.frage.set("")
        anzeigen(self.protokoll, "Was möchtest du kochen?\n\nBeispiel: „Ich habe 2 Eier und 100 g Spinat. Was kann ich für höchstens 2 € in 20 Minuten kochen?“")

    def sagen(self, rolle, text):
        w = self.protokoll
        w.configure(state="normal")
        w.insert("end", f"\n\n{rolle}\n{text}")
        w.see("end")
        w.configure(state="disabled")

    def senden(self):
        if self.busy:
            return
        frage, modell = self.frage.get().strip(), self.modell.get().strip()
        if not frage or not modell:
            raise ValueError("Bitte eine Frage und den lokalen Modellnamen eingeben.")
        zustand = self.chatstatus or self.suchwerte()
        produkte, bestand, historie = self.produkte.copy(), list(self.bestand), list(self.chats)
        self.frage.set("")
        self.sagen("Du", frage)
        self.busy = True
        self.absenden.state(["disabled"])
        self.reset.state(["disabled"])
        self.status.set("Der lokale Assistent verarbeitet deine Anfrage …")
        def arbeiten():
            try:
                ret = antwort(frage, modell, historie, zustand, produkte, bestand)
                self.post.put((True, ret))
            except Exception as exc:
                self.post.put((False, str(exc)))
        threading.Thread(target=arbeiten, daemon=True).start()
        self.root.after(100, self.chat_pruefen)

    def chat_pruefen(self):
        try:
            ok, ret = self.post.get_nowait()
        except queue.Empty:
            self.root.after(100, self.chat_pruefen)
            return
        self.busy = False
        self.absenden.state(["!disabled"])
        self.reset.state(["!disabled"])
        if ok:
            text, messages, self.chatstatus, _ = ret
            self.chats.extend(messages)
            self.sagen("Kochassistent", text)
            self.status.set("Antwort erhalten.")
        else:
            self.sagen("Verbindung oder Anfrage prüfen", ret)
            self.status.set("Die manuelle Rezeptsuche ist verfügbar.")

    def schliessen(self):
        self.speicher.db.close()
        self.root.destroy()

def main():
    root = tk.Tk()
    try:
        speicher = Speicher(datenpfad())
    except (OSError, sqlite3.Error) as exc:
        messagebox.showerror("Datenbank öffnen", str(exc), parent=root)
        root.destroy()
        return
    App(root, speicher)
    root.mainloop()

if __name__ == "__main__":
    from oberflaeche import main as browser_start
    browser_start()
