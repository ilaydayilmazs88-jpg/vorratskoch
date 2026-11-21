"use strict";

let partnerDaten = null;
let partnerVersion = 0;
let partnerBeispiel = false;

async function partnerLaden(aktualisieren = false) {
    const version = ++partnerVersion;
    try {
        const stand = await api("partnerangebote", {aktualisieren, beispiel: partnerBeispiel});
        if (version !== partnerVersion) return;
        partnerDaten = stand;
        partnerZeigen();
    } catch (err) {
        if (version === partnerVersion) $("partner-stand").textContent = err.message;
    }
}

function partnerZeigen() {
    const {tipps, historie, beispielvorrat, geprueft, partner} = partnerDaten;
    const premium = db.profil.premium;
    const filter = $("partner-markt");
    if (filter.options.length === 1) {
        for (const name of partner) filter.add(new Option(name, name));
    }
    $("partner-stand").textContent = "Geprüft am " + new Date(geprueft).toLocaleString("de-DE", {
        dateStyle: "medium", timeStyle: "short"
    }) + " Uhr · Automatisch alle 15 Minuten bei laufendem Server";
    $("partner-demo").hidden = !premium;
    $("partner-demo").setAttribute("aria-pressed", String(partnerBeispiel));
    $("partner-demo").textContent = partnerBeispiel ? "Zu meinen Daten" : "Beispiel testen";
    $("partner-verlauf").hidden = !premium;
    $("einkauf-plus").hidden = partnerBeispiel;

    $("partner-beispiel").hidden = !premium || !partnerBeispiel;
    $("partner-beispiel").innerHTML = beispielvorrat.length ? '<strong>Beispielvorrat und Beispielkäufe aktiv</strong><p>'
        + beispielvorrat.map(b => esc(b.menge + " " + b.einheit + " " + b.name + (b.termin ? " (bis " + anzeigeDatum(b.termin) + ")" : ""))).join(" · ")
        + '</p>' : "";

    $("partner-tipps").innerHTML = premium
        ? tipps.map(t => `<article class="partner-karte"><small>Partner-Beispiel · ${esc(t.markt)}</small><h3>${esc(t.name)}</h3>
              <strong>${euro(t.preis)}</strong><small>${esc(t.packung + " " + t.einheit)} · ${euro(t.ersparnis)} unter deinem Richtpreis</small>
              <p>${t.einkaufstage} Kauftage · ${t.knapp ? (t.vorrat ? esc("Noch " + t.vorrat + " " + t.einheit + " im Vorrat") : "Kein Bestand") : "Vorrat reicht für mindestens eine Packung"}</p></article>`).join("")
            || '<div class="panel">Erfasse Käufe an zwei verschiedenen Tagen oder teste das Beispiel, um persönliche Angebote zu sehen.</div>'
        : '<div class="panel"><p>Premium findet Angebote für Produkte, die du regelmäßig kaufst, und berücksichtigt deinen Vorrat.</p><button class="soft" data-premium>Premium entdecken</button></div>';

    $("einkauf-historie").innerHTML = historie.map(e => `<div class="row"><div><b>${esc(e.name)}</b>
        <small>${anzeigeDatum(e.tag)}${e.markt ? " · " + esc(e.markt) : ""}</small></div>
        <span>${e.anzahl} × Packung</span>${e.id == null ? "" : `<button class="soft" data-einkauf-id="${e.id}" aria-label="Kauf von ${esc(e.name)} entfernen">Entfernen</button>`}</div>`).join("")
        || '<div class="empty">In den vergangenen 60 Tagen wurden noch keine Käufe erfasst.</div>';
    partnerVergleich();

    const schluessel = tipps.filter(t => t.knapp).map(t => [t.name, t.markt, t.preis, t.bis].join("|")).sort().join(";");
    const hinweis = $("angebots-punkt");
    if (!$("preise").hidden && !$("partner").hidden && !partnerBeispiel) sessionStorage.setItem("partner-gesehen", schluessel);
    const neu = premium && !partnerBeispiel && schluessel && sessionStorage.getItem("partner-gesehen") !== schluessel;
    hinweis.hidden = $("partner-tab-punkt").hidden = !neu;
    hinweis.closest("button").setAttribute("aria-label", neu ? "Einkauf & Preise, neue persönliche Angebote" : "Einkauf & Preise");
}

function partnerVergleich() {
    if (!partnerDaten) return;
    const q = warenbegriff($("partner-q").value);
    const markt = $("partner-markt").value;
    const gruppen = new Map();
    for (const angebot of partnerDaten.angebote) {
        if (!warenbegriff(angebot.name).includes(q)) continue;
        if (!gruppen.has(angebot.name)) gruppen.set(angebot.name, []);
        gruppen.get(angebot.name).push(angebot);
    }
    $("partner-karten").innerHTML = [...gruppen].sort(([a], [b]) => a.localeCompare(b, "de")).map(([name, angebote]) => {
        const sortiert = angebote.sort((a, b) => a.preis - b.preis);
        const [erstes] = sortiert;
        return `<article class="partner-karte"><h3>${esc(name)}</h3>
            <small>${esc(erstes.packung + " " + erstes.einheit)} · Gültig bis ${anzeigeDatum(erstes.bis)}</small>
            <ul>${sortiert.filter(a => !markt || a.markt === markt).map(a => `<li><span>${esc(a.markt)}</span>
            <strong>${euro(a.preis)}</strong>${!markt && a.preis === erstes.preis ? '<small class="angebot-best">Günstigster</small>' : ''}</li>`).join("")}</ul></article>`;
    }).join("") || '<div class="panel">Kein Partner-Beispielangebot zu dieser Suche.</div>';
}

function kaufEintragen() {
    if (!db.profil.premium) return premiumOeffnen();
    modal(`<h2>Kauf eintragen</h2><form id="einkauf-form">
        <label>Produkt<select name="name" required><option value="">Bitte wählen</option>
        ${db.produkte.map(p => `<option value="${esc(p.name)}">${esc(p.name)} · ${p.packung} ${esc(p.einheit)}</option>`).join("")}</select></label>
        <div class="plan-felder"><label>Kaufdatum<input name="tag" type="date" max="${heuteLokal()}" value="${heuteLokal()}" required></label>
        <label>Packungen<input name="anzahl" type="number" min="1" max="100" required value="1"></label></div>
        <label>Händler<select name="markt"><option value="">Andere / keine Angabe</option>
        ${partnerDaten.partner.map(m => `<option>${esc(m)}</option>`).join("")}</select></label>
        <small>Der Kauf zählt für Empfehlungen. Vorratsmengen pflegst du unter „Mein Vorrat“.</small>
        <button>In Historie speichern</button></form>`);
    $("einkauf-form").onsubmit = async e => {
        e.preventDefault();
        const form = e.currentTarget, button = form.querySelector("button");
        button.disabled = true;
        try {
            await api("einkauf-speichern", Object.fromEntries(new FormData(form)));
            await partnerLaden();
            if (form.isConnected && $("dialog").open) $("dialog").close();
            notice("Kauf erfasst.");
        } finally {
            button.disabled = false;
        }
    };
}

$("partner-aktuell").onclick = async e => {
    const b = e.currentTarget;
    b.disabled = true;
    try { await partnerLaden(true); } finally { b.disabled = false; }
};
$("partner-demo").onclick = () => {
    partnerBeispiel = !partnerBeispiel;
    return partnerLaden();
};
$("partner-q").oninput = $("partner-markt").onchange = partnerVergleich;
$("einkauf-plus").onclick = kaufEintragen;
$("einkauf-historie").onclick = async e => {
    const b = e.target.closest("[data-einkauf-id]");
    if (!b || !confirm("Diesen Kauf aus deiner Historie entfernen?")) return;
    b.disabled = true;
    try {
        await api("einkauf-entfernen", {id: b.dataset.einkaufId});
        await partnerLaden();
    } finally {
        b.disabled = false;
    }
};
document.addEventListener("click", e => {
    if (e.target.closest("[data-premium]")) premiumOeffnen();
});
