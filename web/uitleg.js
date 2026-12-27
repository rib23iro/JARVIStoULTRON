"use strict";
// Het uitlegscherm: links de stappen, in het midden het beeld, rechts de feiten.
// Alles van buiten (ook Wikipedia) gaat als gewone tekst op de pagina.

const Uitleg = (() => {
  const vak = (id) => document.getElementById(id);
  const STAP_DUUR = 7000;  // zo lang blijft een stap staan als er niet wordt voorgelezen
  let beeld = null, nu = 0, pauze = false, sinds = 0, gesproken = 0, loop = 0, tijd = 0, vorige = 0;

  function maak(soort, tekst, klas) {
    const el = document.createElement(soort);
    if (tekst) el.textContent = tekst;
    if (klas) el.className = klas;
    return el;
  }

  function kies(n) {
    if (!beeld) return;
    nu = (n + beeld.stappen.length) % beeld.stappen.length;
    sinds = 0;
    [...vak("uitleg-stappen").children].forEach((el, i) => el.classList.toggle("nu", i === nu));
    vak("uitleg-stappen").children[nu].scrollIntoView({ block: "nearest" });
    [...vak("uitleg-balk").children].forEach((el, i) => { el.className = i === nu ? "nu" : i < nu ? "gehad" : ""; });
    vak("uitleg-nu").textContent = beeld.stappen[nu].tekst;
  }

  function toon(nieuw) {
    if (nieuw.opnieuw || (nieuw.scene === "simulatie" && beeld?.titel !== nieuw.titel)) tijd = -1500;  // een nieuwe scène begint bij het begin
    beeld = nieuw;
    pauze = false;
    gesproken = 0;
    vak("uitleg-titel").textContent = beeld.titel;
    vak("uitleg-onder").textContent = beeld.onder;
    vak("uitleg-pauze").textContent = "Pause";
    vak("uitleg-stappen").replaceChildren(...beeld.stappen.map((stap, i) => {
      const li = maak("li"), knop = maak("button", "", "paneel"), kop = maak("strong");
      kop.append(maak("em", String(i + 1).padStart(2, "0")), stap.kop);
      knop.append(kop, maak("span", stap.tekst));
      knop.onclick = () => { kies(i); zetPauze(true); };
      li.append(knop);
      return li;
    }));
    vak("uitleg-balk").replaceChildren(...beeld.stappen.map(() => maak("i")));
    const feiten = beeld.feiten.map((feit) => {
      const el = maak("div", "", "paneel");
      el.append(maak("span", feit.kop), maak("strong", feit.waarde));
      return el;
    });
    if (beeld.bron?.url.startsWith("https://en.wikipedia.org/")) {
      const link = maak("a", beeld.bron.naam, "paneel");
      link.href = beeld.bron.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      feiten.push(link);
    }
    vak("uitleg-feiten").replaceChildren(...feiten);
    const plaatje = vak("uitleg-plaatje");
    plaatje.hidden = !beeld.plaatje;
    plaatje.alt = beeld.plaatje ? `Picture of ${beeld.titel}` : "";
    if (beeld.plaatje) plaatje.src = beeld.plaatje; else plaatje.removeAttribute("src");
    vak("uitleg-podium").classList.toggle("met-plaatje", Boolean(beeld.plaatje));
    vak("uitleg").classList.toggle("kaart", beeld.scene === "kaart");  // een kaart toont alle regels tegelijk
    vak("uitleg").hidden = false;
    kies(0);
    if (!loop) loop = requestAnimationFrame(stap);
  }

  // Het korte antwoord komt onder het beeld; het beeld zelf blijft staan.
  function kort(tekst) {
    if (!beeld) return;
    zetPauze(false);
    gesproken = performance.now();
    sinds = -STAP_DUUR;
    vak("uitleg-nu").textContent = tekst;
  }

  function dicht() {
    beeld = null;
    vak("uitleg").hidden = true;
    cancelAnimationFrame(loop);
    loop = 0;
  }

  // Ultron begint aan een zin: wijs de stap aan waar die bij hoort.
  function zegt(zin) {
    if (!beeld) return;
    gesproken = performance.now();
    if (pauze) return;
    const begin = zin.trim().slice(0, 24);
    const i = beeld.stappen.findIndex((s) => s.tekst.includes(begin) || zin.includes(s.tekst.slice(0, 24)));
    if (i >= 0) kies(i);
  }

  function zetPauze(aan) {
    pauze = aan;
    vak("uitleg-pauze").textContent = aan ? "Play" : "Pause";
  }

  // ---------- Tekenen ----------
  let c, licht, b, h, m;  // tekenvlak, kleur, breedte, hoogte en maat
  const rood = (a) => `rgb(${licht} / ${a})`;
  const grijs = (a) => `rgb(170 172 182 / ${a})`;

  function cirkel(x, y, r, lijn, vul, dikte = 1, streep = [], draai = 0) {
    c.beginPath();
    c.arc(x, y, r, 0, Math.PI * 2);
    if (vul) { c.fillStyle = vul; c.fill(); }
    if (!lijn) return;
    c.setLineDash(streep);
    c.lineDashOffset = draai;
    c.lineWidth = dikte;
    c.strokeStyle = lijn;
    c.stroke();
    c.setLineDash([]);
  }

  function lijn(x1, y1, x2, y2, kleur, dikte = 1, punt = false) {
    c.beginPath();
    c.moveTo(x1, y1);
    c.lineTo(x2, y2);
    c.strokeStyle = c.fillStyle = kleur;
    c.lineWidth = dikte;
    c.stroke();
    if (!punt) return;
    const a = Math.atan2(y2 - y1, x2 - x1), p = Math.max(6, m * 0.018);
    c.beginPath();
    c.moveTo(x2, y2);
    c.lineTo(x2 - p * Math.cos(a - 0.45), y2 - p * Math.sin(a - 0.45));
    c.lineTo(x2 - p * Math.cos(a + 0.45), y2 - p * Math.sin(a + 0.45));
    c.fill();
  }

  function woord(tekst, x, y, kleur = "#ececee", grootte = 1) {
    c.font = `600 ${Math.max(10, m * 0.028 * grootte)}px "Avenir Next", system-ui, sans-serif`;
    c.textAlign = "center";
    c.textBaseline = "middle";
    c.fillStyle = kleur;
    c.fillText(tekst, x, y);
  }

  // Draaiende ringen, zoals rond de grote ring van Ultron.
  function ringen(x, y, r, t) {
    cirkel(x, y, r, grijs(0.35), null, 5, [2, 9], t / 90);
    cirkel(x, y, r * 1.06, rood(0.7), null, 1.5, [r * 1.4, r * 0.6], -t / 40);
    cirkel(x, y, r * 0.93, rood(0.3), null, 1, [r * 0.3, r * 0.2], t / 60);
  }

  function aarde(t) {
    const x = b / 2, y = h / 2, rx = Math.min(b * 0.39, h * 0.8), ry = Math.min(h * 0.3, rx * 0.85);
    ringen(x, y, m * 0.2, t);
    cirkel(x, y, rx, null, null);
    c.beginPath();
    c.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
    c.strokeStyle = nu === 2 ? rood(0.95) : grijs(0.4);
    c.lineWidth = nu === 2 ? 3 : 1;
    c.stroke();
    for (const [naam, dx, dy] of [["JUNE", -1, 0], ["SEPTEMBER", 0, 1], ["DECEMBER", 1, 0], ["MARCH", 0, -1]]) {
      cirkel(x + dx * rx, y + dy * ry, 3, null, grijs(0.8));
      woord(naam, x + dx * rx, dy ? y + dy * (ry + m * 0.125) : y + m * 0.115, grijs(nu === 4 || nu === 2 ? 1 : 0.5), 0.8);
    }
    const zon = c.createRadialGradient(x, y, 0, x, y, m * 0.14);
    zon.addColorStop(0, "#fff6e0");
    zon.addColorStop(0.35, "#ffb347");
    zon.addColorStop(1, "rgb(255 90 40 / 0)");
    cirkel(x, y, m * 0.14, null, zon);
    woord("SUN", x, y + m * 0.11);

    const hoek = -t / 2600;  // tegen de klok in, gezien vanaf de noordpool
    const ax = x + Math.cos(hoek) * rx, ay = y + Math.sin(hoek) * ry, r = m * (nu >= 3 ? 0.085 : 0.05);
    const naarZon = Math.atan2(y - ay, x - ax);
    cirkel(ax, ay, r, null, "#1c2c44");
    c.beginPath();  // de helft die naar de zon staat is dag
    c.arc(ax, ay, r, naarZon - Math.PI / 2, naarZon + Math.PI / 2);
    c.fillStyle = "#5aa8ff";
    c.fill();
    const kantel = 23.4 * Math.PI / 180, sx = Math.sin(kantel), sy = -Math.cos(kantel);
    // Een puntje op de aarde dat meedraait: jouw plek, afwisselend in het licht en in het donker.
    const spin = t / 450, voor = Math.cos(spin);
    if (voor > 0) {
      const u = Math.sin(spin) * r * 0.85;
      cirkel(ax + u * Math.cos(kantel), ay + u * Math.sin(kantel), Math.max(2, r * 0.1), null, "#fff");
    }
    cirkel(ax, ay, r, "#cfe4ff", null, 1);
    lijn(ax - sx * r * 1.6, ay - sy * r * 1.6, ax + sx * r * 1.6, ay + sy * r * 1.6, nu === 4 ? "#fff" : grijs(0.7), nu === 4 ? 2.5 : 1);
    woord("N", ax + sx * r * 1.95, ay + sy * r * 1.95, grijs(1), 0.8);
    if (nu !== 0) woord("EARTH", ax, ay + r * 1.9);

    if (nu === 0) {
      const d = Math.hypot(x - ax, y - ay), lang = Math.min(d * 0.5, m * 0.2);
      lijn(ax + Math.cos(naarZon) * r * 1.3, ay + Math.sin(naarZon) * r * 1.3,
        ax + Math.cos(naarZon) * (r * 1.3 + lang), ay + Math.sin(naarZon) * (r * 1.3 + lang), rood(1), 3, true);
      woord("GRAVITY", ax + Math.cos(naarZon) * (r + lang * 0.7) + m * 0.13, ay + Math.sin(naarZon) * (r + lang * 0.7), rood(1));
    }
    if (nu === 1) {
      let dx = Math.sin(hoek) * rx, dy = -Math.cos(hoek) * ry;
      const l = Math.hypot(dx, dy);
      dx /= l; dy /= l;
      lijn(ax + dx * r * 1.3, ay + dy * r * 1.3, ax + dx * (r + m * 0.17), ay + dy * (r + m * 0.17), "#fff", 3, true);
      woord("SPEED", ax + dx * (r + m * 0.21), ay + dy * (r + m * 0.21));
    }
    if (nu === 3) {
      c.beginPath();
      c.arc(ax, ay, r * 1.3, -t / 300, -t / 300 + 4.2);
      c.strokeStyle = rood(1);
      c.lineWidth = 3;
      c.stroke();
    }
  }

  function beurs(t) {
    const r = m * 0.11, y = h * 0.34;
    const plek = { bedrijf: [b * 0.17, y], beurs: [b * 0.5, y], jij: [b * 0.83, y] };
    const vakje = ([x, yy], naam, onder, aan) => {
      ringen(x, yy, r, aan ? t * 2 : t / 4);
      cirkel(x, yy, r * 0.82, aan ? rood(1) : grijs(0.5), aan ? rood(0.28) : "rgb(20 20 24 / .9)", aan ? 3 : 1);
      woord(naam, x, yy);
      woord(onder, x, yy + r * 1.35, grijs(1), 0.8);
    };
    const stroom = (van, naar, verschuif, tekst, kleur, aan) => {
      const x1 = van[0] + Math.sign(naar[0] - van[0]) * r * 1.15, x2 = naar[0] - Math.sign(naar[0] - van[0]) * r * 1.15;
      const yy = van[1] + verschuif;
      lijn(x1, yy, x2, yy, aan ? rood(0.8) : grijs(0.3), aan ? 2 : 1, true);
      for (let i = 0; i < 3; i++) {
        const f = (t / 1800 + i / 3) % 1;
        cirkel(x1 + (x2 - x1) * f, yy, Math.max(2, m * (aan ? 0.012 : 0.007)), null, aan ? kleur : grijs(0.6));
      }
      woord(tekst, (x1 + x2) / 2, yy + Math.sign(verschuif) * m * 0.04, aan ? "#ececee" : grijs(0.8), 0.8);
    };
    vakje(plek.bedrijf, "COMPANY", "sells shares", nu === 0);
    vakje(plek.beurs, "EXCHANGE", "buyers meet sellers", nu === 1 || nu === 2);
    vakje(plek.jij, "YOU", "through a broker", nu === 2 || nu === 4);
    stroom(plek.bedrijf, plek.beurs, -r * 0.35, "shares", "#fff", nu === 0);
    stroom(plek.beurs, plek.bedrijf, r * 0.35, "money", "#5fe0a8", nu === 0);
    stroom(plek.jij, plek.beurs, -r * 0.35, "money", "#5fe0a8", nu === 2);
    stroom(plek.beurs, plek.jij, r * 0.35, "shares", "#fff", nu === 2);

    // Een voorbeeldlijn: geen echte koersen.
    const x0 = b * 0.14, x1 = b * 0.86, y0 = h * 0.9, hoog = h * 0.24, aan = nu === 3 || nu === 4;
    lijn(x0, y0, x1, y0, grijs(0.4));
    lijn(x0, y0, x0, y0 - hoog, grijs(0.4));
    const koers = (f) => 0.3 + 0.35 * f + 0.17 * Math.sin(f * 11) + 0.09 * Math.sin(f * 29 + 2);
    const tot = (t / 6000) % 1.25;
    c.beginPath();
    let laatste = [x0, y0 - koers(0) * hoog];
    for (let f = 0; f <= Math.min(tot, 1); f += 0.01) {
      laatste = [x0 + (x1 - x0) * f, y0 - koers(f) * hoog];
      c.lineTo(...laatste);
    }
    c.strokeStyle = aan ? rood(1) : grijs(0.55);
    c.lineWidth = aan ? 3 : 1.5;
    c.stroke();
    cirkel(...laatste, Math.max(3, m * 0.01), null, "#fff");
    woord("PRICE (example, not real)", (x0 + x1) / 2, y0 + m * 0.045, grijs(1), 0.8);
    if (nu === 3) {
      const koop = Math.sin(t / 900) > 0;
      woord(koop ? "MORE BUYERS ▲" : "MORE SELLERS ▼", b * 0.5, y0 - hoog - m * 0.035, koop ? "#5fe0a8" : rood(1));
    }
  }

  // Voor onderwerpen uit Wikipedia: ringen rond het plaatje, of om de titel als er geen plaatje is.
  function wiki(t) {
    const x = b / 2, y = h / 2, r = m * 0.44;
    ringen(x, y, r, t);
    cirkel(x, y, r * 0.8, grijs(0.2), null, 1, [3, 12], -t / 70);
    for (let i = 0; i < beeld.stappen.length; i++) {
      const a = (i / beeld.stappen.length) * Math.PI * 2 - Math.PI / 2 + t / 9000;
      const px = x + Math.cos(a) * r, py = y + Math.sin(a) * r;
      cirkel(px, py, i === nu ? m * 0.022 : m * 0.01, rood(1), i === nu ? rood(0.9) : "#0b0b0d", 1.5);
    }
    if (!beeld.plaatje) {
      cirkel(x, y, r * 0.55, rood(0.5), rood(0.08), 2);
      const woorden = beeld.titel.toUpperCase().split(" ");
      woorden.forEach((w, i) => woord(w, x, y + (i - (woorden.length - 1) / 2) * m * 0.075, "#ececee", 1.9));
    }
  }

  const simulatie = (t) => Simulatie.teken({ c, b, h, t, licht, rood, grijs, beeld, nu });
  const SCENES = { aarde, beurs, wiki, kaart: wiki, simulatie };

  function stap(moment) {
    loop = beeld ? requestAnimationFrame(stap) : 0;
    if (!beeld || moment - vorige < 32) return;  // ongeveer 30 beelden per seconde
    const verstreken = Math.min(moment - vorige, 100);
    vorige = moment;
    const stijl = getComputedStyle(document.documentElement);
    const stil = stijl.getPropertyValue("--beweging").trim() === "0" || matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!stil && !pauze) tijd += verstreken;
    // Vanzelf doorbladeren, maar niet terwijl hij voorleest.
    if (!pauze && document.body.dataset.ring !== "spreekt" && moment - gesproken > 2000 && nu < beeld.stappen.length - 1) {
      sinds += verstreken;
      if (sinds > STAP_DUUR) kies(nu + 1);
    }
    const doek = vak("uitleg-doek"), schaal = Math.min(devicePixelRatio || 1, 2);
    b = doek.clientWidth;
    h = doek.clientHeight;
    if (!b || !h) return;
    if (doek.width !== Math.round(b * schaal) || doek.height !== Math.round(h * schaal)) {
      doek.width = Math.round(b * schaal);
      doek.height = Math.round(h * schaal);
    }
    m = Math.min(b, h * 1.4);
    if (beeld.scene === "wiki" || beeld.scene === "kaart") m = Math.min(b, h);
    c = doek.getContext("2d");
    licht = stijl.getPropertyValue("--licht").trim();
    c.setTransform(schaal, 0, 0, schaal, 0, 0);
    c.clearRect(0, 0, b, h);
    SCENES[beeld.scene]?.(tijd + 1500);
  }

  vak("uitleg-dicht").onclick = () => { if (bezig || Stem.ring() === "spreekt") vak("info-ring").click(); dicht(); };
  vak("uitleg-vorige").onclick = () => { zetPauze(true); kies(nu - 1); };
  vak("uitleg-volgende").onclick = () => { zetPauze(true); kies(nu + 1); };
  vak("uitleg-pauze").onclick = () => zetPauze(!pauze);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && beeld) vak("uitleg-dicht").click(); });

  return {
    toon, kort, dicht, zegt,
    open: () => (beeld ? (beeld.scene === "kaart" ? "kaart" : "beeld") : ""),
    stap: () => nu,
    naar: (n) => { zetPauze(false); kies(n); gesproken = performance.now(); },
    pauze: zetPauze,
  };
})();
