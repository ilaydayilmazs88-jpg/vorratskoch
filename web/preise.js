"use strict";

let gefunden = [];
let vergleichProdukt = null;
let beobachtungen = [];
let preisVersion = 0;
let apfelOffen = false;
let apfelAnfrage = false;
const preisText = () => $("preisq").value.trim().toLowerCase();
const preisanforderungen = new Map();
const preisLaender = {DE:"Deutschland", AT:"Österreich", CH:"Schweiz"};

function preisFilter() {
    return Object.fromEntries(["land","region","stadt","von","bis"].map(name => [name, $("preis" + name).value.trim()]));
}

function filterBeschriftung({land = "DE", stadt, region, von, bis} = {}) {
    const zeitraum = [von && "ab " + anzeigeDatum(von), bis && "bis " + anzeigeDatum(bis)].filter(Boolean).join(" ");
    return [...new Set([preisLaender[land], stadt, region, zeitraum].filter(Boolean))].join(" · ");
}

function preisBetrag(preis, land) {
    return land === "CH" ? preis.toLocaleString("de-CH", {style:"currency", currency:"CHF"})
        : euro(Math.round(preis * 100));
}

function preisFilterGueltig() {
    const {von,bis} = preisFilter();
    if (!von || !bis || von <= bis) return true;
    if (lokal) preisansicht(false);
    $("preisfilter").open = true;
    $("preisinfo").textContent = "Das Startdatum muss vor oder am Enddatum liegen.";
    $("preisbis").focus();
    return false;
}

function warenbegriff(q) {
    const wort = q.trim().toLowerCase();
    return {äpfel:"apfel", tomate:"tomaten", ei:"eier", kartoffel:"kartoffeln"}[wort] || wort;
}

function produktFunde(q) {
    const code = gtin(q);
    const eingabe = code || q.trim().toLowerCase();
    const ware = warenbegriff(q);
    return [...markt, ...preisstand.produkte].filter(p => p.deutsch === true
        && (code ? p.code === code : p.name.toLowerCase().includes(eingabe)
            || p.suchbegriff && warenbegriff(p.suchbegriff) === ware));
}

async function onlineProdukte(q, land = "DE") {
    const offline = land === "DE" ? produktFunde(q) : [];
    try {
        const online = await api("preis-produkte", {q:gtin(q) || q, nur_deutsch:true, land});
        const produkte = [...new Map([...offline, ...online.filter(p => p.deutsch === true)].map(p => [p.code,p])).values()];
        return {produkte, fehler:false};
    } catch {
        return {produkte:offline, fehler:true};
    }
}

function beobachtetePreise(code, filter = {}) {
    const key = JSON.stringify([code,filter]);
    if (!preisanforderungen.has(key)) {
        preisanforderungen.set(key, api("preis-vergleich", {code,filter}).finally(() => preisanforderungen.delete(key)));
    }
    return preisanforderungen.get(key);
}

function anzeigeDatum(iso) {
    return iso ? iso.split("-").reverse().join(".") : "";
}
function heuteLokal() {
    const tag = new Date();
    return new Date(tag - tag.getTimezoneOffset() * 60000).toISOString().slice(0,10);
}

function preisansicht(istLokal) {
    const partner = istLokal === "partner";
    lokal = istLokal === true;
    preisVersion++;
    $("partner").hidden = !partner;
    $("packungsansicht").hidden = partner;
    $("preisplus").hidden = partner;
    $("partner-plan").hidden = !partner;
    for (const [id, aktiv] of [["markt", !partner && !lokal], ["lokal", lokal], ["partner-tab", partner]]) {
        $(id).classList.toggle("active", aktiv);
        $(id).setAttribute("aria-pressed", String(aktiv));
    }
    if (partner) {
        partnerLaden();
        return;
    }
    $("marktansicht").hidden = lokal;
    $("katalogansicht").hidden = !lokal;
    $("preisfilter").hidden = lokal;
    $("aktuell").textContent = lokal ? "Online vergleichen ↗" : "Suchen und vergleichen";
    $("preisinfo").textContent = lokal ? "Deine Packungsgrößen und Richtpreise für die Budgetsuche."
        : "Preisbeobachtungen mit Datum und Filiale · Open Prices und eigene Einträge";
    $("preis-zutaten").hidden = lokal;
    $("preis-lose").hidden = true;
    if (!lokal) zutatenVorschlag();
    priceRows();
}

function eigeneProdukte() {
    return (db.preisnotizen || []).map(n => ({code:n.code, name:n.name, pack:n.pack, land:n.land}));
}

function zutatenVorschlag() {
    const feld = $("preis-zutaten");
    const q = preisText().replace(/\s+rezept$/, "");
    const gericht = q && db.rezepte.find(r => r.name.toLowerCase() === q);
    feld.hidden = lokal || !gericht;
    if (!gericht) return;
    const zutaten = gericht.zutaten.map(z => z[0]);
    feld.innerHTML = '<b>Zutaten für ' + esc(gericht.name) + '</b><p>Wähle eine Zutat, um einzelne Packungen und Preise zu finden.</p>'
        + '<div class="switch">' + zutaten.map(n => '<button class="soft" data-zutat="' + esc(n) + '">' + esc(n) + '</button>').join("") + '</div>';
}
$("preis-zutaten").onclick = e => {
    const zutat = e.target.closest("[data-zutat]")?.dataset.zutat;
    if (!zutat) return;
    $("preisq").value = {Tomate:"Tomaten", Ei:"Eier", Öl:"Sonnenblumenöl"}[zutat] || zutat;
    $("preisq").dispatchEvent(new Event("input"));
    $("preisform").requestSubmit();
};

function produktListe() {
    const q = preisText();
    const start = preisFilter().land !== "DE" ? [] : q ? produktFunde(q) : preisstand.produkte.filter(p => p.deutsch === true);
    const rows = [...new Map([...start, ...gefunden].map(p => [p.code,p])).values()].slice(0,18);
    $("produktideen").innerHTML = rows.map((p,i) => '<button class="card" data-vergleich="' + i
        + '"><div><h3>' + esc(p.name) + '</h3><small>' + esc([p.marke,p.pack,"EAN "+p.code].filter(Boolean).join(" · "))
        + '</small><span class="vergleich-link">Preise vergleichen →</span></div></button>').join("")
        || '<div class="panel">Suche online nach dem genauen Produktnamen oder der EAN.</div>';
    $("produktideen").onclick = e => {
        const b = e.target.closest("[data-vergleich]");
        if (b) oeffneVergleich(rows[b.dataset.vergleich]);
    };
}

function priceRows() {
    if (!lokal) {
        produktListe();
        renderVergleich();
        return;
    }
    const q = preisText(), sort = $("preissort").value;
    const rows = db.produkte.filter(p => p.name.toLowerCase().includes(q)
        || (p.name === "Apfel" && warenbegriff(q) === "apfel"));
    rows.sort((a,b) => {
        if (sort === "preis") return (a.preis ?? Infinity) - (b.preis ?? Infinity) || a.name.localeCompare(b.name,"de");
        if (sort === "offen" && (a.preis == null) !== (b.preis == null)) return a.preis == null ? -1 : 1;
        return a.name.localeCompare(b.name,"de");
    });
    $("preiseListe").innerHTML = rows.map(p => {
        const name = esc(p.name);
        const quelle = db.preisquellen?.[p.name];
        const beschreibung = '<b>' + name + '</b><small>' + p.packung + ' ' + esc(p.einheit) + '</small>'
            + (quelle ? '<small>' + esc(quelle) + '</small>' : "");
        const preis = '<b>' + euro(p.preis) + '</b>';
        const apfel = p.name === "Apfel";
        const eintrag = apfel ? '<button type="button" class="apfel-eintrag" id="apfel-eintrag" aria-controls="apfel-katalog" aria-expanded="'
            + apfelOffen + '"><span>' + beschreibung + '</span>' + preis + '<span class="apfel-detailhinweis">Top 3 <span aria-hidden="true">⌄</span></span></button>'
            : '<div>' + beschreibung + '</div>' + preis;
        const aktionen = '<button class="soft" data-price="' + name + '">Bearbeiten</button>'
            + '<button class="soft" data-find="' + name + '">Rezepte</button>';
        const zeile = '<div class="row">' + eintrag + aktionen + '</div>';
        return apfel ? zeile + apfelKatalog() : zeile;
    }).join("")
        || '<div class="empty">Keine passenden Produkte im Preiskatalog.</div>';
}

function preisSucheZuruecksetzen() {
    preisVersion++;
    gefunden = [];
    vergleichProdukt = null;
    beobachtungen = [];
    $("preis-lose").hidden = true;
    if (!lokal) $("preisinfo").textContent = "Für eine neue Abfrage wähle „Suchen und vergleichen“.";
    zutatenVorschlag();
    priceRows();
}
$("preisq").oninput = preisSucheZuruecksetzen;
$("preisfilter").oninput = () => {
    $("preisfilter-wert").textContent = filterBeschriftung(preisFilter());
    preisSucheZuruecksetzen();
};
$("lokal").onclick = () => preisansicht(true);
$("markt").onclick = () => preisansicht(false);
$("partner-tab").onclick = () => {
    if (!$("packungsansicht").hidden) $("partner-q").value = $("preisq").value.trim();
    preisansicht("partner");
};
$("preissort").onchange = priceRows;
$("angebotssort").onchange = renderVergleich;
$("ladenfilter").oninput = renderVergleich;

async function warenpreise(q, version, filter) {
    try {
        const gruppe = await api("preis-lose", {q,filter});
        if (version !== preisVersion || !gruppe) return;
        const apfel = warenbegriff(q) === "apfel";
        const sortiert = [...gruppe.preise].sort((a,b) => a.preis-b.preis || b.datum.localeCompare(a.datum));
        const nachKette = new Map();
        for (const zeile of sortiert) {
            const kette = zeile.kette || zeile.laden;
            if (!nachKette.has(kette)) nachKette.set(kette, zeile);
        }
        const zeilen = apfel
            ? [...nachKette.values(), ...gruppe.ketten.filter(kette => !nachKette.has(kette)).map(kette => ({kette}))]
            : sortiert.slice(0,10);
        const snapshot = gruppe.quelle === "gespeicherter Stand";
        const leer = gruppe.abruf_fehler ? "Die Onlineabfrage war gerade nicht verfügbar." : "Keine Grundpreismeldungen für diese Auswahl.";
        $("preis-lose").innerHTML = '<h3>' + esc(gruppe.name) + ' nach Grundpreis</h3>'
            + '<p class="meta">' + (snapshot ? "Gespeicherte Open-Prices-Meldungen" : "Open-Prices-Meldungen")
            + ' · ' + esc(filterBeschriftung(filter)) + ' · Preis pro ' + esc(gruppe.einheit) + '</p>'
            + (apfel ? '<div class="switch preisaktionen">' + (sortiert.length
                ? '<button type="button" data-apfel="speichern">Top 3 im Preiskatalog speichern</button>' : '')
                + '<button type="button" class="soft" data-apfel="laden">Aktualisieren</button></div>' : '')
            + (sortiert.length ? '<div class="rows">' + grundpreisZeilen(zeilen, gruppe.einheit) + '</div>'
                : '<p>' + leer + '</p>');
        $("preis-lose").hidden = false;
    } catch (err) {
        if (version === preisVersion) notice(err.message);
    }
}

function grundpreisZeilen(zeilen, einheit) {
    return zeilen.map(n => '<div class="row"><div><b>' + esc(n.kette || n.laden || "Laden unbekannt")
        + '</b><small>' + esc([...new Set([n.ort,n.region,anzeigeDatum(n.datum)].filter(Boolean))].join(" · ")) + '</small></div>'
        + (n.preis == null ? "<span>Keine Meldung</span>" : '<b>' + preisBetrag(n.preis, n.land) + ' / ' + esc(einheit)
            + '</b><a href="https://prices.openfoodfacts.org/prices/' + encodeURIComponent(n.id)
            + '" target="_blank" rel="noopener">Quelle ↗</a>') + '</div>').join("");
}

function apfelKatalog() {
    const liste = db.grundpreislisten?.apfel;
    const zeitpunkt = liste && new Date(liste.aktualisiert).toLocaleString("de-DE", {
        dateStyle: "medium", timeStyle: "short"
    });
    return '<div id="apfel-katalog" class="apfel-details"' + (apfelOffen ? '' : ' hidden') + '>'
        + '<h3>Äpfel · Top 3</h3>' + (liste
            ? '<p class="meta">' + (liste.quelle === "online" ? "Zuletzt aktualisiert" : "Zuletzt gespeichert")
                + ': <time datetime="' + esc(liste.aktualisiert) + '">'
                + esc(zeitpunkt) + '</time> · ' + esc(liste.quelle) + ' · ' + esc(filterBeschriftung(liste.filter)) + '</p>'
                + '<div class="rows">' + grundpreisZeilen(liste.top3, "kg") + '</div>'
            : '<p>Noch keine Apfelpreise gespeichert.</p>')
        + '<button type="button" class="soft" data-apfel="speichern"' + (apfelAnfrage ? ' disabled' : '') + '>'
        + (apfelAnfrage ? 'Apfelpreise werden geladen …' : liste ? 'Top 3 aktualisieren' : 'Top 3 abrufen und speichern')
        + '</button></div>';
}

async function apfelAktion(button) {
    if (button.disabled || apfelAnfrage) return;
    const imKatalog = Boolean(button.closest("#apfel-katalog"));
    const fokusVorher = document.activeElement === button;
    const beschriftung = button.textContent;
    const speichern = button.dataset.apfel === "speichern";
    let gespeichert = false;
    button.disabled = true;
    if (speichern) apfelAnfrage = true;
    if (imKatalog) button.textContent = "Apfelpreise werden geladen …";
    try {
        if (button.dataset.apfel === "laden") {
            const version = ++preisVersion;
            await warenpreise("Apfel", version, preisFilter());
            return;
        }
        const aktualisieren = imKatalog && Boolean(db.grundpreislisten?.apfel);
        const filter = aktualisieren ? db.grundpreislisten.apfel.filter || {land:"DE"} : preisFilter();
        const daten = await api("apfel-top3", {aktualisieren,filter});
        db.grundpreislisten.apfel = daten;
        gespeichert = true;
        notice(aktualisieren ? "Apfel-Top-3 aktualisiert" : "Apfel-Top-3 im Preiskatalog gespeichert");
    } catch (err) { notice(err.message || "Die Apfelpreise konnten nicht aktualisiert werden."); }
    finally {
        button.disabled = false;
        button.textContent = beschriftung;
        if (speichern) {
            apfelAnfrage = false;
            if (!imKatalog && gespeichert) {
                apfelOffen = true;
                $("preisq").value = "Apfel";
                preisansicht(true);
                $("apfel-eintrag").focus();
            } else if (imKatalog && (gespeichert || !button.isConnected)) {
                const apfelFokussiert = document.activeElement === $("apfel-eintrag");
                priceRows();
                if (apfelFokussiert) $("apfel-eintrag")?.focus();
                else if (fokusVorher && apfelOffen && document.activeElement === document.body)
                    $("apfel-katalog")?.querySelector("[data-apfel]").focus();
            }
        }
    }
}
$("preis-lose").onclick = e => {
    const button = e.target.closest("[data-apfel]");
    if (button) apfelAktion(button);
};

$("preisform").onsubmit = async e => {
    e.preventDefault();
    if (!preisFilterGueltig()) return;
    const filter = preisFilter();
    const q = $("preisq").value.trim();
    if (q.length < 2) {
        $("preisinfo").textContent = "Gib einen Produktnamen oder eine EAN ein.";
        $("preisq").focus();
        return;
    }
    preisansicht(false);
    const version = ++preisVersion;
    const code = gtin(q);
    if (!code) warenpreise(q, version, filter);
    $("aktuell").disabled = true;
    $("preisinfo").textContent = "Online-Produktkataloge werden durchsucht …";
    try {
        const {produkte, fehler} = await onlineProdukte(q, filter.land);
        if (version !== preisVersion) return;
        if (code) {
            const [p] = produkte;
            const lokales = eigeneProdukte().find(p => p.code === code && p.land === filter.land);
            await oeffneVergleich(p || lokales || {code, name:"Produkt " + code});
            return;
        }
        gefunden = produkte;
        produktListe();
        zutatenVorschlag();
        if (fehler) {
            $("preisinfo").textContent = produkte.length ? "Gespeicherte Produkttreffer. Die Online-Abfrage hat gerade keine Antwort geliefert."
                : "Zur Suche liegt kein gespeicherter Treffer vor. Gib eine EAN ein oder versuche die Suche später erneut.";
        } else if (produkte.length) {
            $("preisinfo").textContent = produkte.length + " Packungen im Produktkatalog für " + preisLaender[filter.land]
                + ". Wähle eine Packung, um ihre Preismeldungen für Standort und Zeitraum zu sehen.";
        } else {
            $("preisinfo").textContent = "Keine Packung zum Suchbegriff gefunden. Suche nach einer Zutat oder gib die EAN ein.";
        }
    } finally { $("aktuell").disabled = false; }
};

async function oeffneVergleich(p) {
    if (!preisFilterGueltig()) return;
    const filter = preisFilter();
    const version = ++preisVersion;
    vergleichProdukt = p;
    $("preis-lose").hidden = true;
    $("ladenfilter").value = "";
    beobachtungen = [];
    renderVergleich();
    $("preisinfo").textContent = "Preismeldungen werden abgerufen · " + filterBeschriftung(filter);
    $("vergleich").scrollIntoView({block:"start", behavior:"smooth"});
    try {
        const ergebnis = await beobachtetePreise(p.code, filter);
        if (version !== preisVersion) return;
        beobachtungen = ergebnis.preise;
        $("preisinfo").textContent = ergebnis.quelle === "gespeicherter Stand" ? "Gespeicherte Preisbeobachtungen"
            : ergebnis.abruf_fehler ? "Die Onlineabfrage war gerade nicht verfügbar."
                : "Neueste Meldung je Filiale im gewählten Zeitraum.";
    } catch {
        if (version !== preisVersion) return;
        $("preisinfo").textContent = "Die Onlineabfrage ist fehlgeschlagen.";
    }
    renderVergleich();
}

function renderVergleich() {
    $("vergleich").hidden = !vergleichProdukt;
    if (!vergleichProdukt) return;
    const p = vergleichProdukt, q = $("ladenfilter").value.trim().toLowerCase();
    $("produktname").textContent = p.name;
    const filter = preisFilter();
    $("produktmeta").textContent = [p.marke,p.pack,"EAN " + p.code,filterBeschriftung(filter)].filter(Boolean).join(" · ");
    const ortGleich = (a,b) => !b || (a || "").localeCompare(b, "de", {sensitivity:"base"}) === 0;
    const eigene = (db.preisnotizen || []).filter(n => n.code === p.code && n.land === filter.land
        && ortGleich(n.ort,filter.stadt) && ortGleich(n.region,filter.region)
        && (!filter.von || n.datum >= filter.von) && (!filter.bis || n.datum <= filter.bis));
    const matching = [...beobachtungen, ...eigene].filter(n => [n.laden,n.ort,n.adresse].join(" ").toLowerCase().includes(q));
    const min = Math.min(...matching.map(r => +r.preis));
    const laeden = new Set(matching.map(r => r.filiale?.join(":") || [r.laden,r.ort].filter(Boolean).join(" · ")).filter(Boolean));
    $("preiskarten").innerHTML = '<div><span>Günstigste Meldung</span><strong>' + (matching.length ? preisBetrag(min, filter.land) : "–")
        + '</strong></div><div><span>Filialangaben</span><strong>' + laeden.size
        + '</strong></div><div><span>Preisbeobachtungen</span><strong>' + matching.length + '</strong></div>';
    const sort = $("angebotssort").value;
    matching.sort((a,b) => sort === "neu" ? b.datum.localeCompare(a.datum) || a.preis-b.preis : a.preis-b.preis || b.datum.localeCompare(a.datum));
    $("angebote").innerHTML = matching.map(n => '<div class="row"><div><b>' + esc(n.laden || "Laden unbekannt")
        + '</b><small>' + esc([n.adresse || n.ort,anzeigeDatum(n.datum),n.eigen?"Eigener Eintrag":"Open Prices"].filter(Boolean).join(" · "))
        + '</small></div><b>' + preisBetrag(n.preis, filter.land) + '</b>'
        + (n.eigen ? '<button class="soft" data-notiz="' + n.id + '">Bearbeiten</button>'
            : '<a target="_blank" rel="noopener" href="https://prices.openfoodfacts.org/prices/' + encodeURIComponent(n.id) + '">Quelle ↗</a>')
        + '</div>').join("") || '<div class="empty">Keine Preisbeobachtungen für diese Auswahl.</div>';
}
$("angebote").onclick = e => {
    const id = e.target.closest("[data-notiz]")?.dataset.notiz;
    if (id) notizDialog(db.preisnotizen.find(n => String(n.id) === id));
};

function notizDialog(n = {}) {
    const filter = preisFilter();
    const land = n.land || filter.land;
    modal('<h2>' + (n.id?"Preiseintrag bearbeiten":"Preisbeobachtung eintragen") + '</h2><form id="notizform">'
        + '<label>Produktname<input id="pn" maxlength="100" required value="' + esc(n.name) + '"></label>'
        + '<label>EAN<input id="ean" inputmode="numeric" pattern="[0-9]{8}|[0-9]{12,14}" maxlength="14" required value="' + esc(n.code) + '"></label>'
        + '<label>Packungsangabe<input id="np" maxlength="48" placeholder="z. B. 500 g" value="' + esc(n.pack) + '"></label>'
        + '<div class="dialog-spalten"><label>Laden / Filiale<input id="nl" maxlength="100" required value="' + esc(n.laden) + '"></label>'
        + '<label>Land<select id="nland">' + Object.entries(preisLaender).map(([code,name]) =>
            '<option value="' + code + '"' + (code === land ? ' selected' : '') + '>' + name + '</option>').join("")
        + '</select></label></div>'
        + '<div class="dialog-spalten"><label>Stadt<input id="no" maxlength="100" value="' + esc(n.ort ?? filter.stadt) + '"></label>'
        + '<label>Region<input id="nr" maxlength="100" value="' + esc(n.region ?? filter.region) + '"></label></div>'
        + '<div class="dialog-spalten"><label>Preis pro Packung <span id="nw"></span><input id="ng" inputmode="decimal" required value="' + esc(n.preis?.toFixed(2)) + '"></label>'
        + '<label>Erfasst am<input id="nd" type="date" required value="' + esc(n.datum || heuteLokal()) + '"></label></div>'
        + '<button>Preis speichern</button>' + (n.id?'<button type="button" id="notizdel" class="soft">Eintrag entfernen</button>':'') + '</form>');
    const setzeWaehrung = () => $("nw").textContent = $("nland").value === "CH" ? "(CHF)" : "(€)";
    $("nland").onchange = setzeWaehrung;
    setzeWaehrung();
    $("notizform").onsubmit = async e => {
        e.preventDefault();
        const submit = e.target.querySelector("button");
        if (submit.disabled) return;
        submit.disabled = true;
        const a = {id:n.id, code:$("ean").value, name:$("pn").value, pack:$("np").value, laden:$("nl").value,
            ort:$("no").value, land:$("nland").value, region:$("nr").value, preis:$("ng").value, datum:$("nd").value};
        try {
            db.preisnotizen = await api("preisnotiz", a);
            $("dialog").close();
            $("preisq").value = "";
            preisansicht(false);
            if (vergleichProdukt?.code !== a.code) await oeffneVergleich(a);
            else renderVergleich();
            notice("Preisbeobachtung gespeichert");
        } finally { submit.disabled = false; }
    };
    if (n.id) $("notizdel").onclick = async () => {
        if (!confirm("Diesen eigenen Preiseintrag entfernen?")) return;
        db.preisnotizen = await api("preisnotiz-entfernen", {id:n.id});
        $("dialog").close();
        priceRows();
    };
}
$("preisplus").onclick = () => notizDialog(vergleichProdukt || {code:gtin($("preisq").value)});
$("vergleichplus").onclick = () => notizDialog(vergleichProdukt);

function packungsmenge(produkt) {
    const valid = (n, unit) => {
        const mengen = {g:[1,"g"], kg:[1000,"g"], ml:[1,"ml"], cl:[10,"ml"], l:[1000,"ml"], stk:[1,"Stk"], stück:[1,"Stk"]};
        const einheit = mengen[String(unit || "").toLowerCase()];
        const menge = Number(String(n).replace(",", ".")) * (einheit?.[0] || 0);
        return Number.isSafeInteger(menge) && menge > 0
            ? {menge, einheit:einheit[1]} : null;
    };
    const quantity = valid(produkt.menge, produkt.einheit);
    if (quantity) return quantity;
    const text = String(produkt.pack || "").toLowerCase().trim();
    const normal = text.match(/^(\d+(?:[,.]\d+)?)\s*(kg|g|ml|cl|l|stk|stück)\b/);
    const multi = text.match(/^(\d+)\s*[x×]\s*(\d+(?:[,.]\d+)?)\s*(kg|g|ml|cl|l)\b/);
    if (multi) return valid(Number(multi[1]) * Number(multi[2].replace(",", ".")), multi[3]);
    return normal ? valid(normal[1], normal[2]) : null;
}

function produktUebernehmen(p) {
    const name = p.name.trim().slice(0,80);
    const einheit = db.produkte.find(n => n.name.toLowerCase() === name.toLowerCase())?.einheit;
    const pack = packungsmenge(p);
    const menge = !einheit || pack?.einheit === einheit ? pack?.menge : undefined;
    const hinweis = [p.pack,"EAN " + p.code, menge ? "" : "Trage die vorhandene Menge ein."].filter(Boolean).join(" · ");
    edit({name, menge, einheit:einheit || pack?.einheit, packung:menge, produkt:p}, hinweis);
}

async function vorratspreise(p, form, anzeigen) {
    const eigene = (db.preisnotizen || []).filter(n => n.code === p.code && n.land === "DE");
    let bisher = preisstand.beobachtungen[p.code] || markt.filter(n => n.code === p.code);
    anzeigen([...bisher, ...eigene], "Preismeldungen werden geprüft …");
    try {
        const aktuelle = await beobachtetePreise(p.code);
        if (!$("dialog").open || $("item") !== form) return;
        if (aktuelle.preise.length) bisher = aktuelle.preise;
        anzeigen([...bisher, ...eigene], bisher.length || eigene.length ? "Preis für dieselbe Packung übernehmen (optional)."
            : "Für diese Packung liegt kein deutscher Preis vor. Du kannst sie direkt speichern.");
    } catch {
        if ($("dialog").open && $("item") === form)
            anzeigen([...bisher, ...eigene], "Die Preisabfrage ist gerade nicht verfügbar. Du kannst das Produkt speichern.");
    }
}
$("vergleich-vorrat").onclick = () => {
    if (vergleichProdukt) produktUebernehmen(vergleichProdukt);
};

function produktDialog(q = "") {
    modal('<h2>Produkt online finden</h2><form id="vorrat-onlineform">'
        + '<label>Produktname oder EAN<input id="vorrat-q" type="search" minlength="2" required value="' + esc(q) + '"></label>'
        + '<button>Produkt suchen</button></form><p id="vorrat-netzinfo" role="status"></p><div id="vorrat-treffer" class="rows" hidden></div>');
    const form = $("vorrat-onlineform");
    form.onsubmit = async e => {
        e.preventDefault();
        const submit = form.querySelector("button"), q = $("vorrat-q").value.trim();
        if (q.length < 2 || submit.disabled) return;
        submit.disabled = true;
        $("vorrat-netzinfo").textContent = "Packungen werden gesucht …";
        function anzeigen(produkte, meldung) {
            if (!$("dialog").open || $("vorrat-onlineform") !== form) return;
            const feld = $("vorrat-treffer");
            $("vorrat-netzinfo").textContent = meldung;
            feld.hidden = !produkte.length;
            feld.innerHTML = produkte.map((p,i) => '<div class="row"><div><b>' + esc(p.name)
                + '</b><small>' + esc([p.pack,p.marke,"EAN " + p.code].filter(Boolean).join(" · "))
                + '</small></div><button type="button" class="soft" data-uebernehmen="' + i + '">Zum Vorrat</button></div>').join("");
            feld.scrollTop = 0;
            feld.onclick = ev => {
                const index = ev.target.closest("[data-uebernehmen]")?.dataset.uebernehmen;
                if (index !== undefined) produktUebernehmen(produkte[Number(index)]);
            };
        }
        const cache = [...new Map(produktFunde(q).map(p => [p.code,p])).values()];
        anzeigen(cache, cache.length ? "Gespeicherte Treffer · Online-Abfrage läuft …" : "Packungen werden gesucht …");
        try {
            const {produkte, fehler} = await onlineProdukte(q);
            anzeigen(produkte, produkte.length
                ? fehler ? "Wähle eine Packung aus den gespeicherten deutschen Treffern." : "Wähle die passende Packung für den deutschen Markt."
                : fehler ? "Für diese Suche sind keine Treffer gespeichert. Du kannst eine EAN eingeben oder den Eintrag manuell anlegen."
                    : "Keine deutschsprachige Packung für den deutschen Markt gefunden. Versuche einen anderen Begriff oder lege den Eintrag manuell an.");
        } finally { submit.disabled = false; }
    };
    $("vorrat-q").focus();
}
$("vorrat-online").onclick = () => produktDialog();

function katalogDialog(p = null) {
    modal('<h2>' + (p?esc(p.name):"Produkt anlegen") + '</h2><form id="pf">'
        + (p ? "" : '<label>Produktname<input id="kname" required maxlength="80"></label><label>Einheit<select id="keinheit"><option>g</option><option>ml</option><option>Stk</option></select></label>')
        + '<label>Packungsgröße' + (p?" ("+esc(p.einheit)+")":"") + '<input id="pack" type="number" min="1" required value="' + esc(p?.packung) + '"></label>'
        + '<label>Preis pro Packung (€)<input id="pp" inputmode="decimal" value="' + (p?.preis==null?"":(p.preis/100).toFixed(2))
        + '" placeholder="Offen lassen, falls unbekannt"></label><button>Speichern</button></form>');
    $("pf").onsubmit = async e => {
        e.preventDefault();
        const button = e.target.querySelector("button");
        button.disabled = true;
        try {
            await api(p?"preis":"produkt-anlegen", {name:p?.name || $("kname").value, einheit:p?.einheit || $("keinheit").value,
                packung:$("pack").value, preis:$("pp").value});
            $("dialog").close();
            await refresh();
            notice("Preiskatalog gespeichert");
        } finally { button.disabled = false; }
    };
}
$("produktplus").onclick = () => katalogDialog();
$("preiseListe").onclick = e => {
    if (e.target.closest("#apfel-eintrag")) {
        apfelOffen = !apfelOffen;
        $("apfel-eintrag").setAttribute("aria-expanded", String(apfelOffen));
        $("apfel-katalog").hidden = !apfelOffen;
        if (apfelOffen && !db.grundpreislisten?.apfel)
            apfelAktion($("apfel-katalog").querySelector("[data-apfel]"));
        return;
    }
    const preisaktion = e.target.closest("[data-apfel]");
    if (preisaktion) {
        apfelAktion(preisaktion);
        return;
    }
    const name = e.target.closest("[data-find]")?.dataset.find;
    if (name) {
        page("entdecken");
        $("entq").value = name;
        modus(true);
        return;
    }
    const edit = e.target.closest("[data-price]")?.dataset.price;
    if (edit) katalogDialog(db.produkte.find(p=>p.name===edit));
};
