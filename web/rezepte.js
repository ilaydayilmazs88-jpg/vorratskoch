"use strict";

let rezeptModus = "international";
let onlineRezepte = null;
let webVersion = 0;
let sichtbar = 24;
let budgetPreise = new Map();
const schlagworte = {
    kartoffel: "potato", kartoffeln: "potato", reis: "rice", nudeln: "pasta",
    linsen: "lentil", suppe: "soup", salat: "salad", hähnchen: "chicken",
    tomate: "tomato", tomaten: "tomato", ei: "egg", eier: "egg", spinat: "spinach",
    käse: "cheese", pilze: "mushroom", gemüse: "vegetable", kürbis: "pumpkin",
    karotte: "carrot", bohnen: "beans", zwiebel: "onion", lachs: "salmon"
};
const kuechennamen = {Italian:"Italienisch", French:"Französisch", Indian:"Indisch", Chinese:"Chinesisch",
    British:"Britisch", Thai:"Thailändisch", Mexican:"Mexikanisch", Spanish:"Spanisch", Japanese:"Japanisch",
    German:"Deutsch", Greek:"Griechisch", Moroccan:"Marokkanisch", Turkish:"Türkisch", American:"US-amerikanisch",
    Algerian:"Algerisch", Argentina:"Argentinisch", Australian:"Australisch", Canadian:"Kanadisch", Egyptian:"Ägyptisch",
    Jamaican:"Jamaikanisch", Netherlands:"Niederländisch", Norway:"Norwegisch", Polish:"Polnisch", Russian:"Russisch",
    "Saudi Arabian":"Saudi-arabisch", Tunisian:"Tunesisch", Ukrainian:"Ukrainisch", Vietnamese:"Vietnamesisch"};
const kuechenAlias = {France:"French", India:"Indian", "United States":"American"};
const kategorienamen = {Beef:"Rind", Chicken:"Hähnchen", Dessert:"Dessert", Seafood:"Fisch & Meeresfrüchte",
    Vegetarian:"Vegetarisch", Vegan:"Vegan", Breakfast:"Frühstück", Side:"Beilage", Pasta:"Pasta", Soup:"Suppe",
    Starter:"Vorspeise", Pork:"Schwein", Lamb:"Lamm", Miscellaneous:"Weitere Gerichte"};

function rezeptOptionen(id, values, all) {
    const field = $(id), value = field.value;
    field.replaceChildren(new Option(all, ""), ...values.map(([key, name]) => new Option(name, key)));
    field.value = values.some(x => x[0] === value) ? value : "";
}

function rezeptDaten() {
    const merkliste = db.merkliste || {};
    const gemerkteOnline = Object.values(merkliste).filter(Boolean);
    const sammlung = db.sammlung || {};
    const welt = [...new Map([...basis, ...Object.values(sammlung).filter(Boolean), ...gemerkteOnline, ...(onlineRezepte || [])].map(m => [m.idMeal, m])).values()];
    const lokal = db.rezepte.map(r => ({
        key: "budget:" + r.name, name: r.name, typ: "budget", preis: budgetPreise.get(r.name), rezept:r,
        kueche: "", kategorie: "",
        text: [r.name, ...r.zutaten.flat()].join(" ").toLowerCase()
    }));
    if (rezeptModus === "budget") return lokal;
    const international = welt.map(m => ({
        key: "meal:" + m.idMeal, name: m.strMeal, typ:"welt", rezept:m, kueche:kuechenAlias[m.strArea] || m.strArea || "",
        kategorie:m.strCategory || "", text:[m.strMeal, ...ingredients(m).map(x => x[0])].join(" ").toLowerCase()
    }));
    if (rezeptModus === "gemerkt") return [...international, ...lokal].filter(r => Object.hasOwn(merkliste, r.key));
    if (rezeptModus === "sammlung") return [...international, ...lokal].filter(r => Object.hasOwn(sammlung, r.key));
    if (onlineRezepte) {
        const ids = new Set(onlineRezepte.map(m => m.idMeal));
        return international.filter(r => ids.has(r.rezept.idMeal));
    }
    return international;
}

const merkVorgaenge = new Set();

function rezeptBild(r) {
    if (r.typ === "budget") return illustration(r.rezept);
    if (r.rezept.typ === "rezeptlink") return '<div class="linkbild" aria-hidden="true">↗</div>';
    if (r.rezept.typ === "import") return /^https:\/\//.test(r.rezept.bild)
        ? '<img loading="lazy" src="' + esc(r.rezept.bild) + '" alt="">' : '<div class="linkbild" aria-hidden="true">↗</div>';
    return '<img loading="lazy" src="' + esc(photo(r.rezept)) + '" alt="">';
}

function rezeptkarte(r) {
    const zusatz = r.typ === "budget"
        ? [r.rezept.minuten + " Min.", r.preis == null ? "Zukaufpreis offen" : euro(r.preis) + " Zukauf für 1 Portion"]
        : [kuechennamen[r.kueche] || r.kueche, kategorienamen[r.kategorie] || r.kategorie, r.rezept.quellname];
    const bild = rezeptBild(r);
    const gemerkt = Object.hasOwn(db.merkliste || {}, r.key);
    const add = (onlineRezepte || rezeptModus === "sammlung") ? kochbuchKnopf(r.key) : "";
    return '<article class="rezeptkarte"><button class="card" data-gericht="' + esc(r.key) + '">' + bild
        + '<div class="karteninhalt"><small>' + esc(zusatz.filter(Boolean).join(" · ")) + '</small><h3>' + esc(r.name) + '</h3></div></button>'
        + '<button class="merken' + (gemerkt ? " gespeichert" : "") + '" data-merken="' + esc(r.key) + '" aria-pressed="' + gemerkt
        + '" aria-label="' + esc(r.name) + (gemerkt ? ' aus Merkliste entfernen' : ' merken') + '"'
        + (merkVorgaenge.has(r.key) ? " disabled" : "") + '>' + (gemerkt ? "♥" : "♡") + '</button>' + add + '</article>';
}

function kochbuchKnopf(key) {
    const gespeichert = Object.hasOwn(db.sammlung || {}, key);
    return '<button type="button" class="soft kochbuchaktion" data-kochbuch="' + esc(key) + '">'
        + (gespeichert ? "✓ Im Kochbuch" : "+ Ins Kochbuch übernehmen") + '</button>';
}

function renderRezepte() {
    const alle = rezeptDaten();
    const optionen = (field, labels) => [...new Set(alle.map(r => r[field]).filter(Boolean))]
        .map(k => [k, labels[k] || k]).sort((a,b) => a[1].localeCompare(b[1], "de"));
    rezeptOptionen("kueche", optionen("kueche", kuechennamen), "Alle Küchen");
    rezeptOptionen("kategorie", optionen("kategorie", kategorienamen), "Alle");
    for (const id of ["kueche", "kategorie"]) $(id).closest("label").hidden = $(id).options.length <= 1;
    const q = $("entq").value.trim().toLowerCase().replace(/\s+rezept$/, "");
    const qWelt = q.split(/\s+/).map(w => schlagworte[w] || w).join(" ");
    const kueche = $("kueche").value, kategorie = $("kategorie").value;
    const rows = alle.filter(r => (!kueche || r.kueche === kueche) && (!kategorie || r.kategorie === kategorie)
        && (onlineRezepte || !q || r.text.includes(q) || (r.typ === "welt" && qWelt.split(" ").every(w => r.text.includes(w)))));
    const sort = $("rezeptsort").value;
    if (sort === "az") rows.sort((a,b) => a.name.localeCompare(b.name, "de"));
    if (sort === "beliebt") rows.sort((a,b) => (db.aufrufe?.[b.key] || 0) - (db.aufrufe?.[a.key] || 0) || a.name.localeCompare(b.name,"de"));
    if (sort === "preis") rows.sort((a,b) => (a.preis ?? Infinity) - (b.preis ?? Infinity) || a.name.localeCompare(b.name,"de"));
    if (sort === "zeit") rows.sort((a,b) => a.rezept.minuten - b.rezept.minuten);
    $("galerietitel").textContent = onlineRezepte ? "Suchergebnisse"
        : ({gemerkt:"Meine Merkliste", sammlung:"Mein Kochbuch"}[rezeptModus] || "Alle Rezepte");
    $("anzahl").textContent = rows.length + (rows.length === 1 ? " Rezept" : " Rezepte");
    $("galerie").innerHTML = rows.slice(0, sichtbar).map(rezeptkarte).join("") ||
        '<div class="panel">' + (rezeptModus === "gemerkt" && !q ? "Mit dem Herz legst du ein Rezept auf deine Merkliste."
            : rezeptModus === "sammlung" && !q ? "Online-Rezepte kannst du hier mit „Ins Kochbuch übernehmen“ ablegen."
            : "Keine passenden Rezepte. Passe Suchbegriff oder Filter an.") + '</div>';
    $("mehr").hidden = sichtbar >= rows.length;
    $("empfehlungen").hidden = rezeptModus !== "international" || q || onlineRezepte !== null || kueche || kategorie;
    if (!$("empfehlungen").hidden) {
        const tag = Math.floor(Date.now() / 86400000);
        const picks = Array.from({length:3}, (_,i) => alle[(tag * 3 + i * 11) % alle.length]).filter(Boolean);
        $("toprezepte").innerHTML = picks.map(rezeptkarte).join("");
    }
}

function modus(local) {
    rezeptModus = local === true ? "budget" : ["gemerkt","sammlung"].includes(local) ? local : "international";
    webVersion++;
    onlineRezepte = null;
    sichtbar = 24;
    $("rezeptstatus").textContent = "";
    for (const [id, modus] of [["ideen","international"],["eigene","budget"],["gemerkt","gemerkt"],["sammlung","sammlung"]]) {
        $(id).classList.toggle("active", rezeptModus === modus);
        $(id).setAttribute("aria-pressed", String(rezeptModus === modus));
    }
    $("kueche").value = "";
    $("kategorie").value = "";
    const optionen = [["auswahl","Empfohlen"],["az","Name A–Z"],["beliebt","Bei mir häufig geöffnet"]];
    if (rezeptModus === "budget") optionen.push(["preis","Zukaufpreis"],["zeit","Kochzeit"]);
    $("rezeptsort").replaceChildren(...optionen.map(([v,l]) => new Option(l,v)));
    renderRezepte();
}

async function kostenLaden() {
    const result = await api("suche", {budget:"100000", portionen:"1", zeit:"", prioritaet:"Günstig"});
    budgetPreise = new Map(result.gerichte.map(p => [p.name,p.preis]));
    if (rezeptModus === "budget" || rezeptModus === "gemerkt") renderRezepte();
}

$("ideen").onclick = () => modus(false);
$("eigene").onclick = () => modus(true);
$("gemerkt").onclick = () => {
    $("entq").value = "";
    modus("gemerkt");
};
$("sammlung").onclick = () => {
    $("entq").value = "";
    modus("sammlung");
};
$("entq").oninput = () => {
    webVersion++;
    onlineRezepte = null;
    sichtbar = 24;
    $("rezeptstatus").textContent = "";
    renderRezepte();
};
for (const field of ["kueche","kategorie","rezeptsort"]) $(field).onchange = () => {
    sichtbar = 24;
    renderRezepte();
};
$("mehr").onclick = () => { sichtbar += 24; renderRezepte(); };

$("entform").onsubmit = async e => {
    e.preventDefault();
    const q = $("entq").value.trim();
    if (q.length < 2) {
        $("rezeptstatus").textContent = "Gib einen Gerichtsnamen oder eine Zutat ein.";
        $("entq").focus();
        return;
    }
    if (/^https?:\/\//i.test(q)) {
        await linkImportieren(q);
        return;
    }
    modus(false);
    const version = ++webVersion;
    $("websuche").disabled = true;
    $("rezeptstatus").textContent = "Online-Quellen werden durchsucht und Rezepte auf vollständige Daten geprüft …";
    try {
        const rows = await api("rezepte", {q});
        if (version !== webVersion) return;
        if (rows.length) {
            onlineRezepte = rows;
            $("rezeptstatus").textContent = "Die angezeigten Online-Rezepte kannst du direkt ins Kochbuch übernehmen.";
            renderRezepte();
        } else {
            $("rezeptstatus").textContent = "Kein importierbarer Online-Treffer. Du kannst einen anderen Suchbegriff oder einen Rezeptlink eingeben.";
        }
    } catch {
        if (version === webVersion) $("rezeptstatus").textContent = "Die Online-Suche konnte nicht abgeschlossen werden.";
    } finally {
        $("websuche").disabled = false;
    }
};

async function linkImportieren(url) {
    const button = $("websuche");
    button.disabled = true;
    $("rezeptstatus").textContent = "Zutaten und Anleitung werden geladen …";
    try {
        const rezept = await api("import-vorschau", {url});
        if ($("entq").value.trim() !== url) return;
        const key = "meal:" + rezept.idMeal;
        $("rezeptstatus").textContent = "Rezept geprüft. In der Vorschau kannst du es übernehmen.";
        modal(importVorschau(rezept) + kochbuchKnopf(key));
        $("inhalt").querySelector("[data-kochbuch]").onclick = async ev => {
            await speichereKochbuch(ev.currentTarget, {key, typ:"welt", rezept});
            $("dialog").close();
            $("sammlung").click();
        };
    } catch (err) {
        if ($("entq").value.trim() === url) $("rezeptstatus").textContent = err.message;
    } finally { button.disabled = false; }
}

function importVorschau(r) {
    const istImport = r.typ === "import";
    const url = istImport ? r.quellURL : "https://www.themealdb.com/meal/" + encodeURIComponent(r.idMeal);
    const quelle = istImport ? r.quellname : "TheMealDB · Englisch";
    const zutaten = istImport ? r.zutaten : ingredients(r).map(([n,v]) => [v,n].filter(Boolean).join(" "));
    return rezeptBild({typ:"welt",rezept:r}) + "<h2>" + esc(r.strMeal) + "</h2><small>" + esc([quelle,r.portionen].filter(Boolean).join(" · "))
        + "</small><h3>Zutaten</h3><ul>" + zutaten.map(z=>"<li>" + esc(z) + "</li>").join("")
        + "</ul><h3>Zubereitung</h3><pre>" + esc(r.strInstructions) + '</pre><p><a href="' + esc(url)
        + '" target="_blank" rel="noopener noreferrer">Originalrezept ↗</a></p>';
}

async function speichereKochbuch(b, row) {
    if (!row || b.disabled || Object.hasOwn(db.sammlung, row.key)) return;
    b.disabled = true;
    try {
        const result = await api("ins-kochbuch", {key:row.key, merken:true, daten:row.typ === "welt" ? row.rezept : undefined});
        db.sammlung[row.key] = result[row.key];
        b.textContent = "✓ Im Kochbuch";
        notice("Rezept mit Zutaten und Zubereitung gespeichert");
        renderRezepte();
    } finally { b.disabled = false; }
}

async function rezeptAktion(e) {
    const add = e.target.closest("[data-kochbuch]");
    if (add) {
        await speichereKochbuch(add, rezeptDaten().find(r => r.key === add.dataset.kochbuch));
        return;
    }
    const b = e.target.closest("[data-merken]");
    if (b) {
        const key = b.dataset.merken;
        if (merkVorgaenge.has(key)) return;
        const row = rezeptDaten().find(r => r.key === key);
        if (!row) return;
        const vorher = db.merkliste[key];
        const merken = !Object.hasOwn(db.merkliste, key);
        merkVorgaenge.add(key);
        if (merken) db.merkliste[key] = row.typ === "welt" ? row.rezept : null;
        else delete db.merkliste[key];
        renderRezepte();
        try {
            const gespeichert = await api("merken", {key, merken, daten: row.typ === "welt" && merken ? row.rezept : undefined});
            if (merken) db.merkliste[key] = gespeichert[key];
            notice(merken ? "Zur Merkliste hinzugefügt" : "Aus der Merkliste entfernt");
        } catch (err) {
            if (merken) delete db.merkliste[key];
            else db.merkliste[key] = vorher;
            notice("Speichern fehlgeschlagen. " + err.message);
        } finally {
            merkVorgaenge.delete(key);
            renderRezepte();
            document.querySelector('[data-merken="' + CSS.escape(key) + '"]')?.focus({preventScroll:true});
        }
        return;
    }
    const key = e.target.closest("[data-gericht]")?.dataset.gericht;
    const row = rezeptDaten().find(r => r.key === key);
    if (!row) return;
    api("rezeptaufruf", {key}).then(anzahl => {
        db.aufrufe ??= {};
        db.aufrufe[key] = Math.max(anzahl, db.aufrufe[key] || 0);
        if ($("rezeptsort").value === "beliebt") renderRezepte();
    }).catch(() => {});
    const r = row.rezept;
    if (row.typ === "budget") {
        modal(rezeptBild(row) + "<h2>" + esc(r.name) + "</h2><small>" + r.minuten + " Min. · Zutaten für eine Portion</small><ul>"
            + r.zutaten.map(([n,m,...ersatz]) => "<li>" + m + " " + esc(db.produkte.find(p => p.name === n)?.einheit) + " " + esc(n)
            + (ersatz.length ? " · alternativ " + esc(ersatz.join(" / ")) : "") + "</li>").join("")
            + "</ul><p>" + esc(r.anleitung) + '</p><button id="plan">Zukauf für meinen Vorrat berechnen</button>');
        const berechnen = $("plan");
        berechnen.onclick = async () => {
            const s = settings(), result = await api("suche", {...s, budget:"100000", zeit:""});
            const t = result.gerichte.find(p => p.name === r.name);
            if (t && $("dialog").open && berechnen.isConnected) budgetDetails(t);
        };
    } else if (r.typ === "rezeptlink") {
        modal("<h2>" + esc(r.strMeal) + "</h2><p>" + esc(r.strInstructions) + '</p>'
            + '<a href="' + esc(r.quellURL) + '" target="_blank" rel="noopener noreferrer">Rezept auf ' + esc(r.quellname) + ' öffnen ↗</a>');
    } else {
        modal(importVorschau(r));
    }
    if (r.typ !== "rezeptlink") {
        $("inhalt").insertAdjacentHTML("beforeend", kochbuchKnopf(key));
        $("inhalt").querySelector("[data-kochbuch]").onclick = e => speichereKochbuch(e.currentTarget,row);
    }
}
$("galerie").onclick = rezeptAktion;
$("toprezepte").onclick = rezeptAktion;
