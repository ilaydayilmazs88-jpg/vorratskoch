"use strict";
const $ = id => document.getElementById(id);
const esc = v => String(v ?? "").replace(/[&<>"']/g, x => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
} [x]));
const euro = c => c == null ? "Preis offen" : (c / 100).toLocaleString("de-DE", {
    style: "currency",
    currency: "EUR"
});
let db = {
        produkte: [],
        bestand: [],
        rezepte: [],
        merkliste: {},
        sammlung: {},
        preisnotizen: []
    },
    basis = [],
    markt = [],
    lokal = true,
    budgetRows = [],
    scanner = null,
    scanVersion = 0;
let preisstand = {produkte:[], beobachtungen:{}, grundpreise:{}};
async function api(route, args = {}) {
    const r = await fetch("/api/" + route, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "X-Kueche": document.querySelector('meta[name="token"]').content
        },
        body: JSON.stringify(args)
    });
    if (r.status === 403) throw Error("Bitte die App-Seite nach dem Serverstart neu laden.");
    const data = await r.json();
    if (!r.ok) throw Error(data.error || "Anfrage fehlgeschlagen");
    return data;
}
let timer;

function notice(msg) {
    const target = $("dialog").open ? $("dialog") : document.body;
    target.append($("meldung"));
    $("meldung").textContent = msg;
    $("meldung").hidden = false;
    clearTimeout(timer);
    timer = setTimeout(() => $("meldung").hidden = true, 6500)
}
window.addEventListener("unhandledrejection", e => {
    notice(e.reason.message || String(e.reason));
    e.preventDefault()
});

function page(id) {
    document.querySelectorAll("main section").forEach(s => s.hidden = s.id !== id);
    document.querySelectorAll("nav button").forEach(b => {
        b.classList.toggle("active", b.dataset.page === id);
        if (b.dataset.page === id) b.setAttribute("aria-current", "page");
        else b.removeAttribute("aria-current");
    });
    if (id === "budget") searchBudget();
    if (id === "vorrat") stockRows();
    if (id === "preise" && !$("partner").hidden) partnerLaden();
    window.scrollTo(0, 0)
}
document.addEventListener("click", e => {
    const b = e.target.closest("[data-page]");
    if (b) {
        if (b.hasAttribute("data-reste")) $("prio").value = "Bald fällig";
        page(b.dataset.page);
    }
});

function modal(html) {
    $("inhalt").innerHTML = html;
    $("dialog").setAttribute("aria-label", $("inhalt").querySelector("h2")?.textContent || "Details");
    if (!$("dialog").open) $("dialog").showModal()
}

function stopScan() {
    scanVersion++;
    if (scanner) scanner.stop();
    scanner = null
}
$("close").onclick = () => $("dialog").close();
$("dialog").onclose = () => {
    stopScan();
    document.body.append($("meldung"))
};
async function refresh() {
    db = await api("daten");
    kontoAnzeigen();
    stockRows();
    priceRows();
    if (db.profil.premium || (!$("preise").hidden && !$("partner").hidden)) partnerLaden();
    await kostenLaden();
}

function settings() {
    return {
        budget: $("betrag").value,
        portionen: $("portionen").value,
        zeit: $("zeit").value,
        prioritaet: $("prio").value
    }
}
let searchVersion = 0;
async function searchBudget(merken = false) {
    const version = ++searchVersion;
    if (!$("budgetform").reportValidity()) return;
    const ohne = $("nullbudget").checked;
    let r;
    try {
        r = await api("suche", {...settings(), ohne_zukauf: ohne, vorgaben_merken: merken});
    } catch (err) {
        if (version === searchVersion) {
            $("budgetinfo").textContent = err.message;
            $("treffer").replaceChildren();
        }
        return;
    }
    if (version !== searchVersion) return;
    db.kochvorgaben = r.vorgaben;
    budgetRows = r.gerichte;
    if (ohne) {
        $("budgetinfo").textContent = budgetRows.length + " vollständig aus deinem Vorrat";
        if (!budgetRows.length) {
            $("treffer").innerHTML = '<div class="panel budget-leer"><b>'
                + (r.vorrat ? "Für diese Einstellung fehlen noch Zutaten." : "Dein Vorrat ist leer.")
                + '</b><p>' + (r.vorrat ? "Prüfe Mengen, Aufbrauchtermine oder die eingestellten Portionen." : "Trage ein, was du zu Hause hast. Danach kann die App passende Gerichte finden.")
                + '</p>' + (r.fast || []).map(p => '<p><b>' + esc(p.name) + '</b> · Es fehlt: '
                    + esc(p.zutaten.join(", ")) + '</p>').join("")
                + '<button data-page="vorrat">Zum Vorrat</button></div>';
            return;
        }
    }
    const bekannt = budgetRows.filter(x => x.preis != null).length;
    if (!ohne) $("budgetinfo").innerHTML = '<strong>' + bekannt + (bekannt === 1 ? ' Gericht' : ' Gerichte') + ' im Budget</strong>'
        + (budgetRows.length > bekannt ? ' · ' + (budgetRows.length - bekannt) + ' mit offenem Preis' : '');
    $("treffer").innerHTML = budgetRows.map((p, i) => '<button class="card" data-budget="' + i + '">' + illustration(db.rezepte.find(r => r.name === p.name)) + '<div><small>' + p.minuten + ' Min. · ' + p.aus_vorrat + (p.aus_vorrat === 1 ? ' Vorratszutat' : ' Vorratszutaten') + '</small><h3>' + esc(p.name) + '</h3><span class="kochpreis">' + (p.packungen ? euro(p.preis) + (p.preis == null ? '' : ' Zukauf') : 'Ohne Zukauf') + '</span>'
        + (p.dringend ? '<span class="plan-reste">' + p.dringend + ' bald fällige Vorratszutaten</span>' : '') + '</div></button>').join("")
        || '<div class="panel budget-leer"><h3>Kein Gericht für diese Auswahl</h3><p>' + (r.ab != null ? 'Der günstigste passende Zukauf liegt bei ' + euro(r.ab) + '.' : 'Prüfe dein Zeitlimit oder ergänze fehlende Vorräte.') + '</p><div class="switch">'
        + (r.ab != null ? '<button class="primaer" data-weiter-budget="' + r.ab + '">Gerichte für ' + euro(r.ab) + ' zeigen</button>' : '') + '<button class="soft" data-page="vorrat">Zum Vorrat</button></div></div>';
}
let vorherigesBudget;
$("nullbudget").onchange = () => {
    const ohne = $("nullbudget").checked, betrag = $("betrag");
    if (ohne) vorherigesBudget = betrag.value;
    betrag.value = ohne ? "0,00" : vorherigesBudget;
    betrag.disabled = ohne;
    searchBudget();
};
$("budgetform").onsubmit = e => {
    e.preventDefault();
    searchBudget(true);
};
$("treffer").onclick = e => {
    const weiter = e.target.closest("[data-weiter-budget]");
    if (weiter) {
        $("betrag").value = (Number(weiter.dataset.weiterBudget) / 100).toFixed(2).replace(".", ",");
        $("budgetform").requestSubmit();
        return;
    }
    const b = e.target.closest("[data-budget]");
    if (b) budgetDetails(budgetRows[b.dataset.budget]);
};
function budgetDetails(p) {
    const verbrauch = p.verbrauch.map(z => '<li><span>' + esc(z.name)
        + (z.ersatz_fuer ? '<small>Als Ersatz für ' + esc(z.ersatz_fuer) + '</small>' : '')
        + '</span><b>' + z.menge + ' ' + esc(z.einheit) + '</b></li>').join("");
    const einkauf = p.einkauf.map(z => '<li><span>' + esc(z.name) + '<small>'
        + z.anzahl + ' × ' + z.groesse + ' ' + esc(z.einheit) + '</small></span><b>' + euro(z.kosten) + '</b></li>').join("");
    modal('<h2>' + esc(p.name) + '</h2><p class="rezept-meta">' + p.minuten + ' Min. · '
        + p.portionen + (p.portionen === 1 ? ' Portion' : ' Portionen') + '</p>'
        + '<div class="gesamtkosten"><span>Geschätzter Zukauf</span><strong>' + euro(p.preis) + '</strong></div>'
        + (verbrauch ? '<h3>Aus deinem Vorrat</h3><ul class="zutatenliste">' + verbrauch + '</ul>' : '')
        + (einkauf ? '<h3>Einkaufsliste</h3><ul class="zutatenliste">' + einkauf + '</ul>' : '<p>Alle Zutaten sind im Vorrat.</p>')
        + (p.preis != null && p.originalpreis > p.preis ? '<p>Durch den Zutatentausch sparst du beim Zukauf ' + euro(p.originalpreis - p.preis) + '.</p>' : '')
        + '<h3>Zubereitung</h3><p>' + esc(p.anleitung) + '</p>');
}
function ingredients(m) {
    return Array.from({
        length: 20
    }, (_, i) => [m["strIngredient" + (i + 1)], m["strMeasure" + (i + 1)]]).filter(x => x[0]?.trim())
}

function photo(m) {
    if (basis.some(x => x.idMeal === m.idMeal)) return "/fotos/" + encodeURIComponent(m.idMeal) + ".jpg";
    return /^https:\/\/www\.themealdb\.com\//.test(m.strMealThumb) ? m.strMealThumb + "/medium" : ""
}
const bilder = {
    Ei: "Eggs",
    Spinat: "Spinach",
    Tomate: "Tomatoes",
    Kartoffel: "Potatoes",
    Karotte: "Carrots",
    Reis: "Rice",
    Kürbis: "Pumpkin",
    Tofu: "Tofu",
    Brokkoli: "Broccoli",
    Couscous: "Couscous",
    Milch: "Milk",
    Banane: "Banana",
    Apfel: "Apples",
    Brot: "Bread",
    "Kidneybohnen (abgetropft)": "Kidney Beans",
    Zucchini: "Zucchini",
    Lauch: "Leek",
    Tiefkühlerbsen: "Peas",
    Haferflocken: "Oats"
};
function illustration(r) {
    const names = r.zutaten.map(z => bilder[z[0]]).filter(Boolean);
    const zutaten = names.length ? names.slice(0, 3).map(n => '<img alt="" src="/zutaten/' + encodeURIComponent(n) + '.png">').join("")
        : '<span>' + esc(r.zutaten.slice(0, 2).map(z => z[0]).join(" · ")) + '</span>';
    return '<div class="zutatenbild">' + zutaten + '</div>';
}

function stockRows() {
    const leer = db.bestand.length === 0;
    $("vorratstats").hidden = $("vorrat-filter").hidden = $("vorrat-kochen").hidden = leer;
    const q = $("lagerq").value.toLowerCase().trim();
    const filter = $("lagerfilter").value, sort = $("lagersort").value;
    const heute = heuteLokal(), grenze = new Date(heute + "T00:00:00Z");
    grenze.setUTCDate(grenze.getUTCDate() + 3);
    const bis = grenze.toISOString().slice(0, 10);
    function status(b) {
        if (!b.termin) return "ohne";
        if (b.termin < heute) return "vorbei";
        return b.termin <= bis ? "bald" : "spaeter";
    }
    const bald = db.bestand.filter(b => status(b) === "bald").length;
    $("vorrat-retten").hidden = !bald;
    const vorbei = db.bestand.filter(b => status(b) === "vorbei").length;
    $("vorratstats").innerHTML = [
        ["alle", "Vorratsposten", db.bestand.length], ["bald", "Bald aufbrauchen", bald],
        ["vorbei", "Termin vorbei", vorbei]
    ].map(([key, name, n]) => '<button class="stat" data-lagerfilter="' + key + '" aria-pressed="' + (filter === key)
        + '"><span>' + name + '</span><strong>' + n + '</strong></button>').join("");
    const rows = db.bestand.filter(b => b.name.toLowerCase().includes(q) && (filter === "alle" || status(b) === filter));
    if (sort === "name") rows.sort((a,b) => a.name.localeCompare(b.name,"de"));
    if (sort === "neu") rows.sort((a,b) => b.id - a.id);
    const labels = {ohne:"Ohne Termin", vorbei:"Termin vorbei", bald:"Bald aufbrauchen", spaeter:"Aufbrauchen bis"};
    $("lager").innerHTML = rows.map(b => {
        const state = status(b);
        return '<div class="row"><div><b>' + esc(b.name) + '</b><small><span class="status ' + state + '">'
            + labels[state] + '</span> ' + anzeigeDatum(b.termin) + '</small></div><b>' + b.menge + ' '
            + esc(db.produkte.find(p=>p.name===b.name)?.einheit) + '</b><button class="soft" data-edit="' + b.id
            + '">Bearbeiten</button></div>';
    }).join("") || (leer
        ? '<div class="empty"><h3>Was hast du zu Hause?</h3><p>Trage ein Lebensmittel mit seiner Menge ein. Die Budgetsuche berücksichtigt es beim nächsten Gericht.</p></div>'
        : '<div class="empty"><h3>Keine passenden Vorräte</h3><button class="soft" data-lager-reset>Alle Einträge zeigen</button></div>');
}
$("lagerq").oninput = stockRows;
$("lagerfilter").onchange = stockRows;
$("lagersort").onchange = stockRows;
$("vorratstats").onclick = e => {
    const key = e.target.closest("[data-lagerfilter]")?.dataset.lagerfilter;
    if (key) { $("lagerfilter").value = key; stockRows(); }
};

function edit(b = {}, hinweis = "") {
    modal('<h2>' + (b.id ? 'Vorrat bearbeiten' : 'Lebensmittel hinzufügen') + '</h2><p>' + esc(hinweis) + '</p><form id="item"><label>Lebensmittel oder Rezeptzutat<input id="name" required maxlength="80" list="namen" value="' + esc(b.name) + '"></label><datalist id="namen">' + db.produkte.map(p => '<option value="' + esc(p.name) + '">').join("") + '</datalist><label>Vorhandene Menge<input type="number" id="menge" required min="1" value="' + esc(b.menge) + '"></label><label>Einheit<select id="unit">' + ["g", "ml", "Stk"].map(v => '<option>' + v + '</option>').join("") + '</select></label><label>Aufbrauchen bis<input id="termin" type="date" value="' + esc(b.termin) + '"></label><button>Speichern</button>' + (b.id ? '<button type="button" class="soft" id="del">Eintrag entfernen</button>' : '') + '</form>');
    const form = $("item");
    let preisfunde = [];
    if (b.produkt) {
        form.querySelector("button").textContent = "Im Vorrat speichern";
        if (b.packung) {
            form.querySelector("button").insertAdjacentHTML("beforebegin",
                '<p class="meta" id="vorrat-preisstatus" role="status"></p>'
                + '<label id="vorrat-preislabel" hidden>Richtpreis für die Packung<select id="richtpreis"></select></label>');
        }
        form.querySelector("button").insertAdjacentHTML("afterend",
            '<button type="button" id="andere-packung" class="soft">Andere Packung suchen</button>');
        $("andere-packung").onclick = () => produktDialog(b.produkt.name);
    }
    const sync = () => {
        let p = db.produkte.find(p => p.name.toLowerCase() === $("name").value.trim().toLowerCase());
        if (p) $("unit").value = p.einheit;
        $("unit").disabled = !!p;
        const feld = $("richtpreis");
        if (feld) {
            feld.disabled = $("name").value.trim() !== b.name || $("unit").value !== b.einheit;
            if (feld.disabled) feld.value = "";
        }
    };
    $("unit").value = b.einheit || "g";
    sync();
    $("name").oninput = sync;
    $("unit").onchange = sync;
    if (b.produkt && b.packung) {
        vorratspreise(b.produkt, form, (preise, meldung) => {
            preisfunde = preise.sort((a,b) => b.datum.localeCompare(a.datum) || a.preis-b.preis);
            const select = $("richtpreis");
            const bisher = select.value;
            select.replaceChildren(new Option("Ohne Richtpreis speichern", ""));
            for (const p of preisfunde) {
                const key = (p.eigen ? "eigen:" : "online:") + p.id;
                select.add(new Option(euro(Math.round(p.preis*100)) + " · "
                    + [p.laden,p.ort,anzeigeDatum(p.datum)].filter(Boolean).join(" · "), key));
            }
            select.value = [...select.options].some(o => o.value === bisher) ? bisher : "";
            $("vorrat-preislabel").hidden = !preisfunde.length;
            $("vorrat-preisstatus").textContent = meldung;
            sync();
        });
    }
    form.onsubmit = async e => {
        e.preventDefault();
        const submit = e.target.querySelector("button");
        if (submit.disabled) return;
        submit.disabled = true;
        const richtpreis = $("richtpreis");
        const fund = richtpreis && !richtpreis.disabled && preisfunde.find(p =>
            richtpreis.value === (p.eigen ? "eigen:" : "online:") + p.id);
        try {
            await api("speichern", {
                id: b.id,
                name: $("name").value,
                menge: $("menge").value,
                einheit: $("unit").value,
                termin: $("termin").value,
                packung: fund ? b.packung : undefined,
                preis: fund ? Number(fund.preis).toFixed(2) : undefined
            });
            $("dialog").close();
            await refresh();
            if (b.produkt) {
                $("lagerq").value = "";
                $("lagerfilter").value = "alle";
                $("lagersort").value = "neu";
                page("vorrat");
            }
            notice(fund ? "Vorrat und Richtpreis gespeichert" : "Vorrat gespeichert");
        } finally { submit.disabled = false; }
    };
    if (b.id) $("del").onclick = async () => {
        if (confirm(b.name + " aus dem Vorrat entfernen?")) {
            await api("entfernen", {
                id: b.id
            });
            $("dialog").close();
            await refresh()
        }
    };
}
$("hinzu").onclick = () => edit();
$("lager").onclick = e => {
    if (e.target.closest("[data-lager-reset]")) {
        $("lagerq").value = "";
        $("lagerfilter").value = "alle";
        stockRows();
        $("lagerq").focus();
        return;
    }
    const b = e.target.closest("[data-edit]");
    if (b) edit(db.bestand.find(x => x.id === Number(b.dataset.edit)))
};

function gtin(s) {
    s = s.trim();
    if (/^\d{8}$|^\d{12,14}$/.test(s)) return s;
    return s.match(/(?:\/01\/|\(01\))(\d{14})(?:\D|$)/)?.[1] || s.match(/\/product\/(\d{8,14})(?:\D|$)/)?.[1]
}
async function lookup(s) {
    const code = gtin(s);
    if (!code) throw Error("QR-Code ohne Produktnummer. Bitte den EAN-Code der Packung scannen.");
    stopScan();
    const version = scanVersion;
    $("scanmsg").textContent = "Produkt wird gesucht …";
    let p;
    try {
        p = await api("produkt", {
            code
        })
    } catch {}
    if (version !== scanVersion || !$("dialog").open) return;
    let n = p?.product_name_de || p?.product_name || "",
        m = Number(p?.product_quantity),
        unit = p?.product_quantity_unit;
    edit({
        name: n,
        menge: m > 0 && ["g", "ml"].includes(unit) ? m : "",
        einheit: unit === "ml" ? "ml" : "g"
    }, n ? "Produkt erkannt. Für Rezepttreffer kannst du den Namen einer passenden Katalogzutat wählen. Packungsmenge prüfen." : "Kein Produkt abrufbar. Bitte Name und Menge der Packung ergänzen.")
}
$("scan").onclick = () => {
    modal('<h2>Packung scannen</h2><p>Barcode oder QR-Code mit Produktnummer vor die Kamera halten. Ein USB-Scanner kann die Nummer direkt eingeben.</p><video id="video" muted playsinline></video><p id="scanmsg"></p><button id="cam">Kamera starten</button><form id="lookup"><label>EAN oder Produkt-QR<input id="code" required autofocus></label><button>Produkt suchen</button></form>');
    $("lookup").onsubmit = e => {
        e.preventDefault();
        lookup($("code").value)
    };
    $("cam").onclick = async () => {
        const v = ++scanVersion;
        $("cam").disabled = true;
        try {
            if (!window.ZXingBrowser) await new Promise((ok, no) => {
                let s = document.createElement("script");
                s.src = "/zxing.min.js";
                s.onload = ok;
                s.onerror = no;
                document.head.append(s)
            });
            if (v !== scanVersion) return;
            const ctrl = await new ZXingBrowser.BrowserMultiFormatReader().decodeFromVideoDevice(undefined, $("video"), (res, err, c) => {
                if (res && v === scanVersion) {
                    c.stop();
                    lookup(res.getText()).catch(ex => notice(ex.message))
                }
            });
            if (v !== scanVersion) ctrl.stop();
            else scanner = ctrl
        } catch {
            if ($("cam")) {
                $("cam").disabled = false;
                $("scanmsg").textContent = "Kamera nicht verfügbar. Bitte Kamerazugriff erlauben oder Produktnummer eingeben."
            }
        }
    }
};

async function start() {
    [basis, markt, preisstand] = await Promise.all(["entdecken","preisfunde","preisstand"].map(n => fetch("/" + n + ".json").then(r=>r.json())));
    $("heroimg").src = photo(basis[0]);
    db = await api("daten");
    if (db.version !== 13) {
        $("versionshinweis").hidden = false;
        document.querySelector("main").inert = true;
        return;
    }
    kontoAnzeigen();
    $("portionen").value = db.kochvorgaben.portionen;
    $("betrag").value = (db.kochvorgaben.budget / 100).toFixed(2).replace(".", ",");
    modus(false);
    preisansicht(false);
    stockRows();
    page("entdecken");
    if (db.profil.premium) partnerLaden();
    setInterval(() => {
        if (db.profil.premium || (!$("preise").hidden && !$("partner").hidden)) partnerLaden();
    }, 60000);
    await kostenLaden();
}
document.addEventListener("DOMContentLoaded", start);
