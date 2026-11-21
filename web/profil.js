"use strict";

function kontoAnzeigen() {
    const p = db.profil;
    $("profil-name").textContent = p.name || "Mein Profil";
    $("profil-oeffnen").setAttribute("aria-label", p.name ? "Profil von " + p.name : "Mein Profil");
    $("initialen").textContent = p.name.split(/\s+/u).filter(Boolean).slice(0, 2)
        .map(wort => Array.from(wort)[0]).join("").toLocaleUpperCase("de");
    $("initialen").hidden = !p.name;
    $("initialen").previousElementSibling.style.display = p.name ? "none" : "";
    $("profil-tarif").textContent = p.premium ? "Premium · Test aktiv" : "Basis · kostenlos";
    $("premium-label").textContent = p.premium ? "Mein Premium" : "Premium entdecken";
    $("profil-oeffnen").disabled = false;
    $("premium-oeffnen").disabled = false;
    $("bot").disabled = false;
    $("bot-premium").hidden = p.premium;
    $("bot").setAttribute("aria-label", p.premium ? "Kochassistent" : "Kochassistent · Premium");
    $("ollama").disabled = $("modell").disabled = $("ollama-pruefen").disabled = !p.premium;
    if (!p.premium) {
        $("ollama").checked = false;
        $("ollama-status").textContent = "Das optionale Sprachmodell gehört zum Premium-Test.";
    } else if (!$("ollama-status").dataset.geprueft) {
        $("ollama-status").textContent = "Prüfe, ob Ollama läuft und das eingetragene Modell installiert ist.";
    }
}

function profilOeffnen() {
    const p = db.profil;
    modal(`<h2 tabindex="-1" id="profil-titel">Mein Profil</h2>
        <form id="profil-form">
            <label>Anzeigename<input id="konto-name" autocomplete="nickname" maxlength="60" placeholder="Dein Name (optional)"></label>
            <small>Dein Name wird auf diesem Gerät gespeichert.</small>
            <button>Namen speichern</button>
        </form>`);
    $("konto-name").value = p.name;
    $("profil-titel").focus();
    $("profil-form").onsubmit = async e => {
        e.preventDefault();
        const form = e.currentTarget;
        const button = form.querySelector("button");
        button.disabled = true;
        try {
            db.profil = await api("profil", {name: $("konto-name").value});
            kontoAnzeigen();
            if (form.isConnected && $("dialog").open) $("dialog").close();
            notice("Anzeigename gespeichert.");
        } finally { button.disabled = false; }
    };
}

function premiumOeffnen() {
    const aktiv = db.profil.premium;
    modal(`<div class="premium-kopf">
            <h2>Vorratskoch Premium</h2>
            <p>Plane deine Woche mit dem, was du zu Hause hast.</p>
            <div class="tarifpreis"><strong>${euro(db.premium_preis)}</strong><span>pro Monat im geplanten Abo</span></div>
        </div>
        <dl class="premium-leistungen">
            <dt>Persönliche Angebote</dt><dd>Sieh, wo häufig gekaufte Lebensmittel günstiger erhältlich sind und ob dein Vorrat knapp ist.</dd>
            <dt>Wochenplan mit Einkaufsliste</dt><dd>Plane mit deinem Vorrat und passenden Partnerangeboten. Die Liste zeigt dir den Händler je Angebot und die geschätzte Ersparnis.</dd>
            <dt>Kochassistent</dt><dd>Rufe deinen Vorrat ab, vergleiche Preise und übernimm Angebote direkt im Chat. Für freie Rezeptfragen kannst du zusätzlich Ollama verwenden.</dd>
        </dl>
        <p class="konto-hinweis">${aktiv ? "Dein kostenloser Premium-Test ist auf diesem Gerät aktiv." : "Im Uni-Prototyp testest du Premium kostenlos. Es wird kein Abo abgeschlossen."}</p>
        ${aktiv ? '<div class="tarifaktionen"><button id="plan-oeffnen">Wochenplan erstellen</button><button class="soft" id="tarif-wechsel">Test beenden</button></div>'
                 : '<button class="tarif-cta" id="tarif-wechsel">Premium kostenlos testen</button>'}`);
    if (aktiv) $("plan-oeffnen").onclick = planOeffnen;
    const wechseln = $("tarif-wechsel");
    wechseln.onclick = async () => {
        wechseln.disabled = true;
        try {
            db.profil = await api("premium-test", {aktiv: !aktiv});
            if (!db.profil.premium) {
                partnerBeispiel = false;
                chatSichtbar(false);
                chatZuruecksetzen();
            }
            kontoAnzeigen();
            partnerLaden();
            if (wechseln.isConnected && $("dialog").open) {
                premiumOeffnen();
                ($("plan-oeffnen") || $("tarif-wechsel")).focus();
            }
            notice(db.profil.premium ? "Premium ist jetzt freigeschaltet." : "Du verwendest wieder die kostenlose Basisversion.");
        } finally { wechseln.disabled = false; }
    };
}

function planOeffnen() {
    if (!db.profil.premium) return premiumOeffnen();
    const p = db.kochvorgaben;
    modal(`<h2>Einkauf und Woche planen</h2>
        <p class="meta">${partnerBeispiel ? "Beispielvorrat und Beispielkäufe" : "Dein Vorrat und deine Einkaufshistorie"} · Einkauf heute mit Partner-Beispielangeboten</p>
        <form id="wochenplan-form">
            <label>Zukaufbudget für den gesamten Plan (€)<input name="budget" id="plan-budget" inputmode="decimal" required value="${(Math.min(p.budget * 7, 10000000) / 100).toFixed(2).replace(".", ",")}"></label>
            <div class="plan-felder">
                <label>Tage ab heute<input name="tage" type="number" min="1" max="7" required value="7"></label>
                <label>Portionen pro Tag<input name="portionen" type="number" min="1" max="20" required value="${p.portionen}"></label>
            </div>
            <button>Plan berechnen</button>
        </form><div id="plan-ergebnis" aria-live="polite"></div>`);
    $("plan-budget").focus();
    $("wochenplan-form").onsubmit = async e => {
        e.preventDefault();
        const form = e.currentTarget, button = form.querySelector("button");
        const args = Object.fromEntries(new FormData(form)), ziel = $("plan-ergebnis");
        button.disabled = true;
        try {
            ziel.textContent = "Plan wird berechnet …";
            const plan = await api("wochenplan", {...args, beispiel: partnerBeispiel});
            ziel.innerHTML = planInhalt(plan, Number(args.tage));
        } catch (err) {
            ziel.textContent = err.message;
        } finally { button.disabled = false; }
    };
}

function planInhalt(plan, anzahlTage) {
    if (!plan.mahlzeiten.length) return "<p>Mit diesem Vorrat und Budget konnte kein Gericht mit bekanntem Zukaufpreis geplant werden.</p>";
    const tage = plan.mahlzeiten.map(m => {
        const tag = new Date(m.tag + "T12:00:00").toLocaleDateString("de-DE", {weekday:"short", day:"numeric", month:"numeric"});
        return `<details><summary><small>${esc(tag)} · ${m.minuten} Min.</small> <b>${esc(m.name)}</b>
            ${m.bald.length ? '<small class="plan-reste">Bald fällige Zutaten: ' + esc(m.bald.join(", ")) + '</small>' : ''}</summary>
            <pre>${esc(m.zutaten)}</pre><p>${esc(m.anleitung)}</p></details>`;
    }).join("");
    const gruppen = new Map();
    for (const zeile of plan.einkauf) {
        const name = zeile.markt || "Eigene Richtpreise";
        if (!gruppen.has(name)) gruppen.set(name, []);
        gruppen.get(name).push(zeile);
    }
    const liste = [...gruppen].map(([markt, produkte]) => `<h4>${esc(markt)} · ${euro(produkte.reduce((s, p) => s + p.preis, 0))}</h4>
        <ul>${produkte.map(p => `<li><span>${esc(p.name)} · ${p.anzahl} × ${p.packung} ${esc(p.einheit)}
        ${p.bis ? `<small>Beispielangebot bis ${anzeigeDatum(p.bis)}${p.ersparnis == null ? "" : " · " + euro(p.ersparnis) + " günstiger"}</small>` : ""}</span>
        <b>${euro(p.preis)}</b></li>`).join("")}</ul>`).join("");
    const zusaetzlich = plan.optionale_nachkaeufe.map(p => `<li><span>${esc(p.name)} · ${esc(p.markt)}<small>${p.einkaufstage} Kauftage · wenig Vorrat</small></span><b>${euro(p.preis)}</b></li>`).join("");
    return `<h3>${plan.mahlzeiten.length} von ${anzahlTage} Tagen geplant</h3>
        <div class="gesamtkosten"><span>Zukauf für die Gerichte</span><strong>${euro(plan.kosten)}</strong></div>
        ${plan.ersparnis ? `<p><b>${euro(plan.ersparnis)} günstiger</b> für dieselben Packungen gegenüber bekannten Katalogrichtpreisen.</p>` : ""}
        ${tage}<h3>Einkaufsliste</h3><p class="meta">Einkauf am ${anzeigeDatum(plan.kaufdatum)} · Partner-Beispielangebote und eigene Richtpreise</p>
        ${liste || '<p>Alle Zutaten sind im Vorrat.</p>'}
        ${zusaetzlich ? '<h3>Optional nachkaufen</h3><p class="meta">Aus deiner Einkaufshistorie. Diese Packungen kommen zum Planbetrag hinzu.</p><ul>' + zusaetzlich + '</ul>' : ''}`;
}

$("profil-oeffnen").onclick = profilOeffnen;
$("premium-oeffnen").onclick = premiumOeffnen;
$("partner-plan").onclick = planOeffnen;
