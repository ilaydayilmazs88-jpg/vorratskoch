"use strict";

let session = crypto.randomUUID();
const chatStart = "Frag mich nach deinem Vorrat, einem Preisvergleich oder einem Wochenplan.";

function chatSichtbar(sichtbar) {
    $("chat").hidden = !sichtbar;
    $("bot").setAttribute("aria-expanded", String(sichtbar));
    if (sichtbar) $("frage").focus();
}

$("bot").onclick = () => {
    if (!db.profil?.premium) return premiumOeffnen();
    chatSichtbar($("chat").hidden);
};
$("zu").onclick = () => chatSichtbar(false);

function chatZeile(typ, text) {
    const zeile = document.createElement("div");
    const inhalt = document.createElement("p");
    zeile.className = "chat-nachricht " + typ;
    inhalt.className = "chat-text";
    inhalt.textContent = text;
    zeile.append(inhalt);
    $("verlauf").append(zeile);
    $("verlauf").scrollTop = $("verlauf").scrollHeight;
    return zeile;
}

function chatZuruecksetzen() {
    session = crypto.randomUUID();
    $("frage").value = "";
    $("verlauf").replaceChildren();
    chatZeile("antwort", chatStart);
    $("chatmodus").textContent = "Premium · Vorratskoch";
}
$("chatneu").onclick = chatZuruecksetzen;

function chatErgebnisse(zeile, ergebnis) {
    const angebote = ergebnis.angebote || [];
    for (const [titel, treffer] of [
        ["Gemeldete Preise", angebote.filter(a => a.quelle !== "Partner-Beispiel")],
        ["Partner-Beispielangebote", angebote.filter(a => a.quelle === "Partner-Beispiel")]
    ]) {
        if (!treffer.length) continue;
        zeile.insertAdjacentHTML("beforeend", '<h4 class="chat-gruppentitel">' + titel + '</h4>'
            + treffer.map(a => {
                const preis = preisBetrag(a.preis / 100, a.land);
                const basis = a.basis === "Packung"
                    ? (a.packung ? a.packung + " " + a.einheit : "pro Packung") : "pro " + a.basis;
                const datum = a.datum ? anzeigeDatum(a.datum) : a.bis ? "bis " + anzeigeDatum(a.bis) : "";
                const quelle = [a.quelle, a.ort, datum].filter(Boolean).join(" · ");
                const filiale = a.filiale && a.filiale !== a.markt ? '<small>' + esc(a.filiale) + '</small>' : "";
                const aktionen = (a.packung || a.basis !== "Packung")
                    ? '<div class="chat-kartenaktionen">'
                        + (a.land === "CH" ? "" : '<button class="soft" data-angebot="' + esc(a.id) + '" data-ziel="katalog">In Preiskatalog</button>')
                        + '<button class="soft" data-angebot="' + esc(a.id) + '" data-ziel="vorrat">In Vorrat</button></div>' : "";
                return '<article class="chat-angebotskarte"><div class="chat-angebotkopf"><b>#' + a.nummer + ' ' + esc(a.markt)
                    + ' · ' + esc(a.name) + '</b><strong>' + esc(preis) + '</strong></div>' + filiale
                    + '<small>' + esc(basis + " · " + quelle) + '</small>' + aktionen + '</article>';
            }).join(""));
    }
    if (ergebnis.packungen?.length) {
        zeile.insertAdjacentHTML("beforeend", '<h4 class="chat-gruppentitel">Packungen</h4>' + ergebnis.packungen.map(p =>
            '<article class="chat-angebotskarte"><b>#' + p.nummer + ' ' + esc(p.name) + '</b><small>'
            + esc([p.marke, p.pack, "EAN " + p.code].filter(Boolean).join(" · "))
            + '</small><button class="soft" data-packung="' + esc(p.id) + '">Packung vergleichen</button></article>').join(""));
    }
    for (const button of zeile.querySelectorAll("[data-angebot]")) {
        button.onclick = () => chatSenden("", {typ:"uebernehmen", id:button.dataset.angebot, ziel:button.dataset.ziel});
    }
    for (const button of zeile.querySelectorAll("[data-packung]")) {
        button.onclick = () => chatSenden("", {typ:"packung", id:button.dataset.packung});
    }
}

function chatEntwurf(zeile, entwurf) {
    const vorrat = entwurf.ziel === "vorrat";
    const quelle = [entwurf.quelle, entwurf.markt, anzeigeDatum(entwurf.datum)
        || (entwurf.bis ? "bis " + anzeigeDatum(entwurf.bis) : "")].filter(Boolean).join(" · ");
    const form = document.createElement("form");
    form.className = "chat-entwurf";
    form.innerHTML = '<small>' + esc(quelle) + '</small>' + (vorrat
        ? '<label>Menge (' + esc(entwurf.einheit) + ')<input name="menge" type="number" min="1" max="1000000" required value="' + entwurf.menge + '"></label>'
          + '<label>Aufbrauchen bis (optional)<input name="termin" type="date"></label>'
        : '<p><b>' + euro(entwurf.preis) + '</b> für ' + entwurf.menge + ' ' + esc(entwurf.einheit)
          + (entwurf.umgerechnet ? ' · aus Grundpreis umgerechnet' : '') + '</p>')
        + '<button>' + (vorrat ? "Im Vorrat speichern" : "Als Richtpreis speichern") + '</button>';
    form.onsubmit = async e => {
        e.preventDefault();
        const b = form.querySelector("button");
        if ($("chat-senden").disabled) return;
        b.disabled = true;
        try {
            const r = await chatSenden("", {typ:"speichern", id:entwurf.id, ...Object.fromEntries(new FormData(form))});
            if (r?.gespeichert) form.remove();
        } finally {
            b.disabled = false;
        }
    };
    zeile.append(form);
}

function chatAntwort(zeile, r) {
    zeile.querySelector(".chat-text").textContent = r.text;
    chatErgebnisse(zeile, r);
    if (r.entwurf) chatEntwurf(zeile, r.entwurf);
    if (r.katalog) {
        zeile.insertAdjacentHTML("beforeend", '<details><summary>Alle Katalogpreise</summary><pre>'
            + esc(r.katalog.join("\n")) + '</pre></details>');
    }
    if (r.plan) {
        zeile.insertAdjacentHTML("beforeend", '<details><summary>Plan und Einkaufsliste</summary>'
            + '<div class="chat-plan-inhalt">' + planInhalt(r.plan, r.tage) + '</div></details>');
    }
    if (r.modellfehler) {
        $("ollama").checked = false;
        $("ollama-status").textContent = "Ollama konnte diese Anfrage nicht beantworten. Vorratskoch hat lokal geantwortet.";
    }
}

async function chatSenden(frage, befehl) {
    const senden = $("chat-senden");
    if (!db.profil?.premium || senden.disabled) return;
    senden.disabled = true;
    const aktuelleSession = session;
    if (frage) chatZeile("frage", frage);
    const warten = chatZeile("antwort", befehl?.typ === "speichern" ? "Wird gespeichert …" : "Ich prüfe das …");
    let umfangreich = false;
    try {
        const r = await api("chat", {...settings(), frage, befehl, session, preisfilter:preisFilter(),
            modell:$("modell").value, ollama:$("ollama").checked, beispiel:partnerBeispiel});
        if (session !== aktuelleSession) return;
        chatAntwort(warten, r);
        umfangreich = (r.angebote?.length || 0) + (r.packungen?.length || 0) > 2;
        $("chatmodus").textContent = r.modus === "Ollama" ? "Premium · Ollama" : "Premium · " + r.modus;
        if (r.gespeichert) refresh().catch(err => notice(err.message));
        return r;
    } catch (err) {
        warten.querySelector(".chat-text").textContent = err.message;
    } finally {
        senden.disabled = false;
        $("verlauf").scrollTop = umfangreich ? warten.offsetTop - 8 : $("verlauf").scrollHeight;
    }
}

for (const button of document.querySelectorAll("[data-frage]")) {
    button.onclick = () => chatSenden(button.dataset.frage);
}
$("chatform").onsubmit = e => {
    e.preventDefault();
    const feld = $("frage"), frage = feld.value.trim();
    if (!frage || $("chat-senden").disabled) return;
    feld.value = "";
    chatSenden(frage);
};

async function ollamaPruefen() {
    const modell = $("modell").value.trim(), button = $("ollama-pruefen"), status = $("ollama-status");
    if (!db.profil?.premium || button.disabled) return;
    button.disabled = true;
    status.textContent = "Ollama wird geprüft …";
    try {
        const ergebnis = await api("ollama-status", {modell});
        if (modell !== $("modell").value.trim() || !db.profil.premium) return;
        status.dataset.geprueft = ergebnis;
        if (ergebnis !== "bereit") $("ollama").checked = false;
        status.textContent = {
            bereit: "Ollama läuft. " + modell + " ist installiert.",
            modell: "Ollama läuft. Wähle ein installiertes Modell oder lade " + modell + ".",
            dienst: "Ollama antwortet lokal nicht. Starte die Ollama-App. Die Schnellauswahl ist sofort verfügbar."
        }[ergebnis];
    } catch (err) {
        $("ollama").checked = false;
        status.textContent = err.message;
    } finally {
        button.disabled = !db.profil.premium;
    }
}
$("ollama-pruefen").onclick = ollamaPruefen;
$("ollama").onchange = () => {
    if ($("ollama").checked) ollamaPruefen();
};
$("modell").oninput = () => {
    $("ollama").checked = false;
    $("ollama-status").textContent = "Prüfe das geänderte Modell, bevor du es verwendest.";
};

