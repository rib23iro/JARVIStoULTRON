"use strict";
// De webpagina van Ultron. Gegevens en sleutels blijven op de server.

const $ = (id) => document.getElementById(id);
let status = { ai: [], standaard: "", modules: [], modulefouten: {} };
let gesprekId = null;   // null = nieuw, nog leeg gesprek
let aantal = 0;         // aantal berichten in beeld
let bezig = false;
let beurt = 0;          // verandert bij elke wissel van gesprek; oude antwoorden worden dan genegeerd

async function api(pad, opties = {}) {
  let r;
  try {
    r = await fetch(pad, {
      method: opties.methode || "GET",
      headers: opties.data ? { "Content-Type": "application/json" } : {},
      body: opties.data ? JSON.stringify(opties.data) : undefined,
    });
  } catch {
    throw new Error("No connection to Ultron. Is your Mac on and is Ultron running?");
  }
  if (!r.ok) {
    const fout = await r.json().catch(() => ({}));
    if (r.status === 401 && pad !== "/api/login") toonLogin();
    const tekst = fout.fout || (typeof fout.detail === "string" ? fout.detail : "Something went wrong.");
    throw Object.assign(new Error(tekst), { code: r.status });
  }
  return opties.stroom ? r : r.json();
}

// ---------- De ring ----------
document.querySelectorAll(".ring").forEach((el) => el.append($("ring-tekening").content.cloneNode(true)));

// stand: "rust", "luistert", "denkt" of "spreekt"
function zetRing(stand) {
  document.body.dataset.ring = stand;
  const tempo = { rust: 1, luistert: 1.5, denkt: 5, spreekt: 2 }[stand];
  document.querySelectorAll(".ring .draait").forEach((el) =>
    el.getAnimations().forEach((beweging) => { beweging.playbackRate = tempo; }));
}

// ---------- De wereldbol in het hart van de ring ----------
(() => {
  const punt = (lengte, breedte) =>
    [Math.cos(breedte) * Math.cos(lengte), Math.sin(breedte), Math.cos(breedte) * Math.sin(lengte)];
  const lijnen = [];
  for (let i = 0; i < 12; i++) {
    lijnen.push(Array.from({ length: 25 }, (_, j) => punt((i / 12) * Math.PI * 2, (j / 24 - 0.5) * Math.PI)));
  }
  for (let i = 1; i < 8; i++) {
    lijnen.push(Array.from({ length: 37 }, (_, j) => punt((j / 36) * Math.PI * 2, (i / 8 - 0.5) * Math.PI)));
  }

  function teken(doek, tijd, licht) {
    const maat = doek.clientWidth;
    if (!maat) return;  // dit scherm staat niet in beeld
    const schaal = Math.min(devicePixelRatio || 1, 2);
    if (doek.width !== Math.round(maat * schaal)) doek.width = doek.height = Math.round(maat * schaal);
    const c = doek.getContext("2d"), r = maat * 0.38, kantel = 0.35, draai = tijd / 9000;
    const kleur = (a) => `rgb(${licht} / ${a})`;
    c.setTransform(schaal, 0, 0, schaal, maat / 2 * schaal, maat / 2 * schaal);
    c.clearRect(-maat / 2, -maat / 2, maat, maat);
    const plaats = ([x, y, z]) => {
      const x1 = x * Math.cos(draai) + z * Math.sin(draai), z1 = z * Math.cos(draai) - x * Math.sin(draai);
      return [x1 * r, (y * Math.cos(kantel) - z1 * Math.sin(kantel)) * r, y * Math.sin(kantel) + z1 * Math.cos(kantel)];
    };
    c.lineWidth = 1;
    for (const voor of [false, true]) {  // eerst de achterkant, vager
      c.beginPath();
      for (const lijn of lijnen) {
        let vorig = plaats(lijn[0]);
        for (let i = 1; i < lijn.length; i++) {
          const p = plaats(lijn[i]);
          if ((p[2] + vorig[2] > 0) === voor) { c.moveTo(vorig[0], vorig[1]); c.lineTo(p[0], p[1]); }
          vorig = p;
        }
      }
      c.strokeStyle = kleur(voor ? 0.55 : 0.18);
      c.stroke();
    }
    for (const [i, [breed, hoog, scheef, tempo]] of [[1.24, 0.34, -0.42, 5200], [1.2, 0.42, 0.5, -7400]].entries()) {
      c.save();
      c.rotate(scheef);
      c.beginPath();
      c.ellipse(0, 0, r * breed, r * hoog, 0, 0, Math.PI * 2);
      c.strokeStyle = kleur(0.3);
      c.stroke();
      const a = tijd / tempo + i * 2;
      c.beginPath();
      c.arc(Math.cos(a) * r * breed, Math.sin(a) * r * hoog, Math.max(1.5, maat / 110), 0, Math.PI * 2);
      c.fillStyle = "#fff";
      c.fill();
      c.restore();
    }
  }

  const tempo = { rust: 1, luistert: 1.6, denkt: 6, spreekt: 3 };  // de bol leeft mee met het gesprek
  let loop = 0, vorige = 0;
  const stap = (t) => {
    requestAnimationFrame(stap);
    if (t - vorige < 48) return;  // ongeveer 20 beelden per seconde spaart je Mac
    const stijl = getComputedStyle(document.documentElement);
    const stil = stijl.getPropertyValue("--beweging").trim() === "0" || matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!stil) loop += Math.min(t - vorige, 100) * (tempo[document.body.dataset.ring] || 1);
    vorige = t;
    for (const doek of document.querySelectorAll("canvas.wereld")) teken(doek, loop, stijl.getPropertyValue("--licht").trim());
  };
  requestAnimationFrame(stap);
})();

// ---------- Schermen ----------
function toonLogin() {
  beurt++;
  $("jarvis").hidden = true;
  $("berichten").replaceChildren();
  $("lijst").replaceChildren();
  $("login").hidden = false;
  Info.zet(false);
  Uitleg.dicht();
  Stem.uit();
  Herinneringen.zet(false);
  $("wachtwoord").focus();
}

async function toonJarvis() {
  $("login").hidden = true;
  $("jarvis").hidden = false;
  await laadStatus();
  await laadLijst();
  nieuwGesprek();
  kiesScherm();
  if (status.modules.includes("stem")) Stem.start();
}

// Het adres bepaalt het scherm (#info), zodat de terugknop van je telefoon ook werkt.
function kiesScherm() {
  if ($("jarvis").hidden) return;
  Uitleg.dicht();  // van scherm wisselen (of afscheid nemen) sluit ook de uitleg
  const info = location.hash === "#info" && status.modules.includes("infoscherm");
  // Waar de grote ring stond, vóór het scherm wisselt: daarvandaan zoomt hij uit.
  const van = info && !$("chat").hidden ? $("ring-knop").getBoundingClientRect() : null;
  $("chat").hidden = info;
  $("info").hidden = !info;
  Info.zet(info, van);
  zetRing(document.body.dataset.ring);  // een net zichtbare ring krijgt hetzelfde tempo
  if (!info) onderaan(true);
}
addEventListener("hashchange", kiesScherm);

function meld(tekst) {
  $("melding").textContent = tekst || "";
  $("melding").hidden = !tekst;
}

function zetBezig(aan) {
  bezig = aan;
  zetRing(aan ? "denkt" : Stem.ring());
  $("verstuur").hidden = aan;
  $("stop").hidden = !aan;
  $("ai").disabled = aan;
}

function menu(open) {
  document.body.classList.toggle("menu-open", open);
  $("zijbalk").inert = !open;
  $("waas").hidden = !open;
  $("menu").setAttribute("aria-expanded", open);
}

// ---------- AI-keuze ----------
async function laadStatus() {
  const gekozen = $("ai").value;
  status = await api("/api/status");
  $("ai").replaceChildren(...status.ai.map((a) => new Option(a.label, a.naam)));
  kiesAi(gekozen || status.standaard);
  $("ai").hidden = status.ai.length < 2;
  const stem = status.modules.includes("stem");
  document.body.classList.toggle("stem", stem);
  // Met de stem opent het infoscherm vanzelf na "Hey Ultron". Zonder stem is er een knop voor nodig.
  $("naar-info").hidden = stem || !status.modules.includes("infoscherm");
  document.querySelectorAll(".microfoon").forEach((knop) => { knop.hidden = !stem; });
  $("ring-knop").disabled = !stem;
  Herinneringen.zet(status.modules.includes("herinneringen"));
}

function kiesAi(naam) {
  if (status.ai.some((a) => a.naam === naam)) $("ai").value = naam;
  toonAiMelding();
}

function toonAiMelding() {
  const ai = status.ai.find((a) => a.naam === $("ai").value);
  const kapot = Object.entries(status.modulefouten).map(([m, f]) => `Module ${m} is not working: ${f}`);
  if (!ai) kapot.push("No AI module is switched on in config/instellingen.ini.");
  meld([ai && ai.reden, ...kapot].filter(Boolean).join(" "));
}

// ---------- Berichten tonen ----------
// Alles gaat als gewone tekst op de pagina, dus een antwoord kan nooit code uitvoeren.
function opmaak(doel, tekst) {
  doel.replaceChildren();
  tekst.split(/```[^\n]*\n?/).forEach((deel, i) => {
    if (i % 2) {
      const pre = document.createElement("pre");
      const code = document.createElement("code");
      code.textContent = deel.replace(/\n$/, "");
      pre.append(code);
      doel.append(pre);
      return;
    }
    for (const stuk of deel.split(/(\*\*[^*\n]+\*\*|`[^`\n]+`)/)) {
      const vet = stuk.length > 4 && stuk.startsWith("**");
      const code = !vet && stuk.length > 2 && stuk.startsWith("`");
      if (!vet && !code) { doel.append(stuk); continue; }
      const el = document.createElement(vet ? "strong" : "code");
      el.textContent = vet ? stuk.slice(2, -2) : stuk.slice(1, -1);
      doel.append(el);
    }
  });
}

function voegToe(rol, tekst, ai) {
  aantal++;
  document.body.classList.remove("leeg");
  const el = document.createElement("div");
  el.className = `bericht ${rol}`;
  const inhoud = document.createElement("div");
  inhoud.className = "inhoud";
  if (rol === "user") inhoud.textContent = tekst; else opmaak(inhoud, tekst);
  el.append(inhoud);
  if (rol === "assistant") {
    const bron = document.createElement("div");
    bron.className = "bron";
    bron.textContent = (status.ai.find((a) => a.naam === ai) || { label: ai }).label;
    el.append(bron);
  }
  $("berichten").append(el);
  return inhoud;
}

function toonProbleem(tekst) {
  const el = document.createElement("div");
  el.className = "probleem";
  const p = document.createElement("p");
  p.className = "fout";
  p.textContent = tekst;
  const knop = document.createElement("button");
  knop.textContent = "Try again";
  knop.onclick = () => { if (!bezig) { el.remove(); vraag("", true); } };
  el.append(p, knop);
  $("berichten").append(el);
  onderaan(true);
}

function onderaan(altijd) {
  const b = $("berichten");
  if (altijd || b.scrollHeight - b.scrollTop - b.clientHeight < 140) b.scrollTop = b.scrollHeight;
}

// ---------- Gesprekken ----------
async function laadLijst() {
  const lijst = await api("/api/gesprekken");
  $("lijst").replaceChildren(...lijst.map((g) => {
    const rij = document.createElement("div");
    rij.className = "gesprek" + (g.id === gesprekId ? " actief" : "");
    const open = document.createElement("button");
    open.className = "open";
    open.textContent = g.titel;
    open.onclick = () => { menu(false); openGesprek(g.id); };
    const weg = document.createElement("button");
    weg.className = "weg";
    weg.textContent = "✕";
    weg.setAttribute("aria-label", `Delete ${g.titel}`);
    weg.onclick = () => verwijder(g);
    rij.append(open, weg);
    return rij;
  }));
}

function nieuwGesprek() {
  beurt++;
  gesprekId = null;
  aantal = 0;
  zetBezig(false);
  document.body.classList.remove("typen");
  $("titel").textContent = "";
  $("berichten").replaceChildren();
  document.body.classList.add("leeg");
  kiesAi(status.standaard);
  document.querySelectorAll(".gesprek.actief").forEach((e) => e.classList.remove("actief"));
  if (matchMedia("(hover: hover)").matches) $("tekst").focus();
}

async function openGesprek(id) {
  const mijn = ++beurt;
  try {
    const g = await api(`/api/gesprekken/${id}`);
    if (mijn !== beurt) return;
    gesprekId = id;
    aantal = 0;
    $("berichten").replaceChildren();
    $("titel").textContent = g.titel;
    kiesAi(g.ai);
    g.berichten.forEach((b) => voegToe(b.rol, b.tekst, b.ai));
    zetBezig(g.bezig);
    if (g.bezig) volg(id, mijn, g);
    else if (g.berichten.at(-1)?.rol === "user") toonProbleem("This question has not been answered yet.");
    onderaan(true);
    await laadLijst();
  } catch (fout) {
    if (mijn === beurt) meld(fout.message);
  }
}

// Een antwoord volgen dat al liep, bijvoorbeeld na het ontgrendelen van je telefoon.
async function volg(id, mijn, g) {
  const el = voegToe("assistant", g.concept, g.ai);
  while (mijn === beurt) {
    if (g.concept) { opmaak(el, g.concept); zetRing("spreekt"); } else denkt(el);
    onderaan();
    await new Promise((r) => setTimeout(r, 1200));
    if (mijn !== beurt) return;
    try { g = await api(`/api/gesprekken/${id}`); } catch (fout) { meld(fout.message); continue; }
    if (!g.bezig && mijn === beurt) return openGesprek(id);
  }
}

function denkt(el) {
  const s = document.createElement("span");
  s.className = "denkt";
  s.textContent = "Ultron is thinking…";
  el.replaceChildren(s);
}

async function verwijder(g) {
  if (!confirm(`Permanently delete "${g.titel}"?`)) return;
  try {
    await api(`/api/gesprekken/${g.id}`, { methode: "DELETE" });
    if (g.id === gesprekId) nieuwGesprek();
    await laadLijst();
  } catch (fout) { meld(fout.message); }
}

// Ultron bedient het scherm omdat je erom vroeg ("put that away", "next step").
function bedien(wat, gesproken) {
  if (wat.doe === "dicht") Uitleg.dicht();
  if (wat.doe === "info") { Uitleg.dicht(); location.hash = "info"; }
  if (wat.doe === "stap") Uitleg.naar(wat.stap);
  if (wat.doe === "pauze" || wat.doe === "verder") Uitleg.pauze(wat.doe === "pauze");
  if (wat.doe === "afscheid") { if (gesproken) Stem.afscheid(); else Uitleg.dicht(); }
}

async function vraag(tekst, opnieuw = false, gesproken = false) {
  const mijn = beurt;
  const ai = $("ai").value;
  zetBezig(true);
  let beeld = false, bediend = false;
  let antwoord = "", probleem = "", klaar = false, begonnen = false, el = null;
  if (!opnieuw) voegToe("user", tekst, ai);
  el = voegToe("assistant", "", ai);
  denkt(el);
  onderaan(true);
  try {
    const r = await api("/api/berichten", { methode: "POST", stroom: true, data: { ai, tekst, gesprek_id: gesprekId, opnieuw, gesproken,
      scherm: Uitleg.open() ? "beeld" : location.hash === "#info" ? "info" : "start", stap: Uitleg.stap() } });
    const lezer = r.body.getReader();
    const vertaler = new TextDecoder();
    let rest = "";
    for (;;) {
      const { value, done } = await lezer.read();
      if (done) break;
      rest += vertaler.decode(value, { stream: true });
      const regels = rest.split("\n");
      rest = regels.pop();
      for (const deel of regels.filter(Boolean).map((x) => JSON.parse(x))) {
        if (mijn !== beurt) { lezer.cancel(); laadLijst().catch(() => {}); return; }
        if (deel.gesprek) {
          begonnen = true;
          gesprekId = deel.gesprek.id;
          $("titel").textContent = deel.gesprek.titel;
          laadLijst().catch(() => {});
        }
        if (deel.tussendoor && !antwoord) { el.replaceChildren(deel.tussendoor); if (gesproken) Stem.tussendoor(deel.tussendoor); }
        if (deel.scherm) { bediend = true; bedien(deel.scherm, gesproken); }
        if (deel.beeld) { beeld = true; Uitleg.toon(deel.beeld); }
        // Een ander onderwerp zonder beeld sluit het scherm. Een korter antwoord hoort bij het beeld dat er al staat.
        else if (deel.stuk && !beeld && !bediend) { if (deel.houd_beeld) Uitleg.kort(antwoord + deel.stuk); else if (!antwoord) Uitleg.dicht(); }
        if (deel.bron) el.nextElementSibling.textContent = deel.bron;
        if (deel.stuk) { if (!antwoord) zetRing("spreekt"); antwoord += deel.stuk; if (gesproken) Stem.stuk(deel.stuk); opmaak(el, antwoord); onderaan(); }
        if (deel.fout) probleem = deel.fout;
        if (deel.klaar) klaar = true;
      }
    }
  } catch (fout) {
    if (mijn !== beurt) return;
    if (!begonnen) {
      // Niet aangekomen: haal het weg en zet je tekst terug, zodat er niets verloren gaat.
      el.parentElement.remove();
      aantal--;
      if (!opnieuw) {
        $("berichten").lastElementChild?.remove();
        aantal--;
        $("tekst").value = tekst;
        groei();
      }
      zetBezig(false);
      meld(fout.message);
      return fout.message;
    }
  }
  if (mijn !== beurt) return;
  if (!klaar) return openGesprek(gesprekId);  // verbinding viel weg: verder volgen
  zetBezig(false);
  if (!antwoord) { el.parentElement.remove(); aantal--; probleem ||= "Stopped before there was an answer."; }
  if (probleem && antwoord) meld(probleem); else if (probleem) toonProbleem(probleem); else meld("");
  laadLijst().catch(() => {});
  return probleem;
}

function groei() {
  const t = $("tekst");
  t.style.height = "auto";
  t.style.height = `${t.scrollHeight + 2}px`;
}

// ---------- Knoppen ----------
$("login-form").onsubmit = async (e) => {
  e.preventDefault();
  $("login-fout").textContent = "";
  try {
    await api("/api/login", { methode: "POST", data: { wachtwoord: $("wachtwoord").value } });
    $("wachtwoord").value = "";
    await toonJarvis();
  } catch (fout) { $("login-fout").textContent = fout.message; }
};
$("uitloggen").onclick = async () => {
  try { await api("/api/uitloggen", { methode: "POST" }); menu(false); toonLogin(); } catch (fout) { meld(fout.message); }
};
$("invoer").onsubmit = (e) => {
  e.preventDefault();
  const tekst = $("tekst").value.trim();
  if (!tekst || bezig) return;
  $("tekst").value = "";
  groei();
  vraag(tekst);
};
$("tekst").oninput = groei;
$("tekst").onkeydown = (e) => {
  // Op de computer verstuurt Enter; op de telefoon maakt Enter een nieuwe regel.
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing && matchMedia("(hover: hover)").matches) {
    e.preventDefault();
    $("invoer").requestSubmit();
  }
};
$("stop").onclick = () => {
  if (gesprekId) api(`/api/gesprekken/${gesprekId}/stop`, { methode: "POST" }).catch((f) => meld(f.message));
};
// Met de stem is het lege startscherm alleen de ring; wil je typen, dan komt de tekstbalk erbij.
function typen() {
  menu(false);
  nieuwGesprek();
  document.body.classList.add("typen");
  location.hash = "";
  $("tekst").focus();
}
$("nieuw").onclick = typen;
$("nieuw-onder").onclick = () => { menu(false); nieuwGesprek(); };
$("naar-info").onclick = () => { location.hash = "info"; };
$("naar-chat").onclick = () => { if (!bezig) nieuwGesprek(); location.hash = ""; };
$("snel-nieuw").onclick = typen;
$("snel-gesprekken").onclick = () => { menu(true); laadLijst().catch(() => {}); };
$("snel-backup").onclick = async () => {
  try {
    const { tijd } = await api("/api/backup", { methode: "POST" });
    $("snel-melding").textContent = `Backup made at ${tijd}.`;
    Info.ververs();
  } catch (fout) { $("snel-melding").textContent = fout.message; }
};
$("menu").onclick = () => { menu(true); laadLijst().catch(() => {}); };
$("waas").onclick = () => menu(false);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") menu(false); });

let vorigeAi = "";
$("ai").onfocus = () => { vorigeAi = $("ai").value; };
$("ai").onchange = async () => {
  const ai = status.ai.find((a) => a.naam === $("ai").value);
  if (ai.betaald && !confirm("Claude costs a small amount per message. Your messages and the earlier part of this conversation will be sent to Anthropic. Continue?")) {
    $("ai").value = vorigeAi;
  }
  vorigeAi = $("ai").value;
  await laadStatus().catch((f) => meld(f.message));
};

// Terug in de app: toon wat er intussen op je andere apparaat is gebeurd.
document.addEventListener("visibilitychange", () => {
  if (!$("jarvis").hidden && !$("info").hidden) Info.zet(!document.hidden);
  if (document.hidden || $("jarvis").hidden || bezig) return;
  laadStatus().catch((f) => meld(f.message));
  if (gesprekId) openGesprek(gesprekId); else laadLijst().catch(() => {});
});

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
