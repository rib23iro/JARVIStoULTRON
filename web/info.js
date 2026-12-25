"use strict";
// Het infoscherm. Toont elk paneel dat de server aanlevert; verzint zelf niets.

const Info = (() => {
  const maak = (soort, klasse, tekst) => {
    const el = document.createElement(soort);
    if (klasse) el.className = klasse;
    if (tekst !== undefined) el.textContent = tekst;
    return el;
  };
  let klok = 0, ophalen = 0, tekenen = 0, zichtbaar = false;

  // ---------- Panelen ----------
  function meter(regel) {
    const el = maak("div", "meter");
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 80 80");
    svg.setAttribute("aria-hidden", "true");
    for (const [klasse, streep] of [["baan", "100 0"], [`stand ${regel.stand}`, `${regel.deel} 100`]]) {
      const c = document.createElementNS(ns, "circle");
      for (const [k, w] of Object.entries({ cx: 40, cy: 40, r: 34, pathLength: 100, class: klasse, "stroke-dasharray": streep })) c.setAttribute(k, w);
      svg.append(c);
    }
    el.append(svg, maak("strong", "", regel.waarde), maak("span", "", regel.naam));
    return el;
  }

  function regelEl(regel) {
    const el = maak(regel.gesprek_id ? "button" : "div", "regel");
    if (regel.stand) el.append(maak("i", `bol ${regel.stand}`));
    const tekst = maak("div", "regel-tekst");
    tekst.append(maak("strong", "", regel.naam), maak("span", "", regel.waarde));
    if (regel.deel !== null) {
      const balk = maak("div", "balk");
      const vulling = maak("div", regel.stand);
      vulling.style.width = `${regel.deel}%`;
      balk.append(vulling);
      tekst.append(balk);
    }
    el.append(tekst);
    if (regel.gesprek_id) el.onclick = () => { location.hash = ""; openGesprek(regel.gesprek_id); };
    return el;
  }

  function paneelEl(paneel) {
    const el = maak("section", "paneel");
    el.dataset.naam = paneel.naam;
    el.append(maak("h2", "", paneel.titel));
    const inhoud = maak("div", paneel.vorm === "meters" ? "meters" : "regels");
    const vorm = paneel.vorm === "meters" ? (r) => (r.deel === null ? regelEl(r) : meter(r)) : regelEl;
    inhoud.append(...paneel.regels.map(vorm));
    el.append(inhoud);
    return el;
  }

  function toon(info) {
    const oud = document.activeElement?.closest?.(".paneel");
    const plek = oud && [oud.dataset.naam, [...oud.querySelectorAll("button")].indexOf(document.activeElement)];
    const vast = { ai: "info-links", systeem: "info-links", meldingen: "info-rechts", kosten: "info-rechts" };
    const delen = { "info-links": [], "info-rechts": [], "info-onder": [] };
    for (const p of info.panelen) delen[vast[p.naam] || "info-onder"].push(paneelEl(p));
    for (const [id, els] of Object.entries(delen)) $(id).replaceChildren(...els);
    if (plek) document.querySelectorAll(`[data-naam="${plek[0]}"] button`)[plek[1]]?.focus();
    $("info-later").replaceChildren(...info.nog_niet_gekoppeld.map((naam) => {
      const el = maak("section", "paneel later");
      el.append(maak("h2", "", naam), maak("p", "", "Nog niet gekoppeld"));
      return el;
    }));
    const regels = info.panelen.flatMap((p) => p.regels);
    const probleem = regels.find((r) => r.stand === "fout") || regels.find((r) => r.stand === "let_op");
    const stand = probleem ? `Let op: ${probleem.naam}` : "Alles in orde";
    $("info-stand").className = probleem ? probleem.stand : "goed";
    if ($("info-stand").textContent !== stand) $("info-stand").textContent = stand;
  }

  async function ververs() {
    clearTimeout(ophalen);
    try {
      const info = await api("/api/info");
      if (zichtbaar) toon(info);
    } catch (fout) {
      $("info-stand").className = "fout";
      $("info-stand").textContent = fout.code ? fout.message : "Geen verbinding";
    }
    clearTimeout(ophalen);
    if (zichtbaar) ophalen = setTimeout(ververs, 5000);
  }

  function tik() {
    const nu = new Date();
    $("info-tijd").textContent = nu.toLocaleTimeString("nl-NL");
    $("info-datum").textContent = nu.toLocaleDateString("nl-NL", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  }

  // ---------- Draaiende bol ----------
  const lijnen = [];
  for (let i = 0; i < 12; i++) {
    lijnen.push(Array.from({ length: 25 }, (_, j) => punt((i / 12) * Math.PI * 2, (j / 24 - 0.5) * Math.PI)));
  }
  for (let i = 1; i < 8; i++) {
    lijnen.push(Array.from({ length: 37 }, (_, j) => punt((j / 36) * Math.PI * 2, (i / 8 - 0.5) * Math.PI)));
  }
  function punt(lengte, breedte) {
    return [Math.cos(breedte) * Math.cos(lengte), Math.sin(breedte), Math.cos(breedte) * Math.sin(lengte)];
  }

  function bol(tijd) {
    const doek = $("bol");
    const schaal = Math.min(devicePixelRatio || 1, 2);
    const b = doek.clientWidth, h = doek.clientHeight;
    if (!b || !h) return;
    if (doek.width !== Math.round(b * schaal) || doek.height !== Math.round(h * schaal)) {
      doek.width = Math.round(b * schaal);
      doek.height = Math.round(h * schaal);
    }
    const c = doek.getContext("2d");
    const stijl = getComputedStyle(document.documentElement);
    const licht = stijl.getPropertyValue("--licht").trim();
    const geluid = Number(stijl.getPropertyValue("--geluid")) || 0;
    const kleur = (a) => `rgb(${licht} / ${a})`;
    c.setTransform(schaal, 0, 0, schaal, b / 2 * schaal, h / 2 * schaal);
    c.clearRect(-b / 2, -h / 2, b, h);
    const r = Math.min(h * 0.27, b * 0.27) * (1 + geluid * 0.08);
    const gloed = c.createRadialGradient(0, 0, r * 0.2, 0, 0, r * 1.3);
    gloed.addColorStop(0, kleur(0.05));
    gloed.addColorStop(0.72, kleur(0.24));
    gloed.addColorStop(1, kleur(0));
    c.fillStyle = gloed;
    c.fillRect(-b / 2, -h / 2, b, h);

    const boog = (straal, van, lang, breed, stijlkleur, streep = []) => {
      c.beginPath();
      c.arc(0, 0, r * straal, van, van + lang);
      c.lineWidth = breed;
      c.strokeStyle = stijlkleur;
      c.setLineDash(streep);
      c.stroke();
      c.setLineDash([]);
    };
    const grijs = (a) => `rgb(155 157 168 / ${a})`, vol = Math.PI * 2;
    boog(1.18, 0, vol, 1, grijs(0.35));
    boog(1.34, tijd / 4000, vol * 0.3, 3, kleur(0.85));
    boog(1.34, tijd / 4000 + Math.PI, vol * 0.18, 3, kleur(0.85));
    boog(1.45, -tijd / 9000, vol, 6, grijs(0.45), [1.5, 7]);
    boog(1.6, tijd / 7000, vol * 0.62, 1.5, kleur(0.55));
    boog(1.6, tijd / 7000 + vol * 0.7, vol * 0.2, 1.5, grijs(0.7));
    boog(1.73, -tijd / 12000, vol * 0.12, 4, grijs(0.55));
    boog(1.73, -tijd / 12000 + Math.PI, vol * 0.12, 4, grijs(0.55));

    const draai = tijd / 9000, kantel = 0.35;
    const plaats = ([x, y, z], hoek) => {
      const x1 = x * Math.cos(hoek) + z * Math.sin(hoek), z1 = z * Math.cos(hoek) - x * Math.sin(hoek);
      return [x1 * r, (y * Math.cos(kantel) - z1 * Math.sin(kantel)) * r, y * Math.sin(kantel) + z1 * Math.cos(kantel)];
    };
    c.lineWidth = 1;
    for (const voor of [false, true]) {
      c.beginPath();
      for (const lijn of lijnen) {
        let vorig = plaats(lijn[0], draai);
        for (let i = 1; i < lijn.length; i++) {
          const p = plaats(lijn[i], draai);
          if ((p[2] + vorig[2] > 0) === voor) { c.moveTo(vorig[0], vorig[1]); c.lineTo(p[0], p[1]); }
          vorig = p;
        }
      }
      c.strokeStyle = kleur(voor ? 0.6 : 0.18);
      c.stroke();
    }
    for (const [i, [breed, hoog, scheef, tempo]] of [[1.32, 0.34, -0.42, 5200], [1.26, 0.42, 0.5, -7400]].entries()) {
      c.save();
      c.rotate(scheef);
      c.beginPath();
      c.ellipse(0, 0, r * breed, r * hoog, 0, 0, Math.PI * 2);
      c.strokeStyle = kleur(0.3);
      c.stroke();
      const a = tijd / tempo + i * 2;
      c.beginPath();
      c.arc(Math.cos(a) * r * breed, Math.sin(a) * r * hoog, 3.5, 0, Math.PI * 2);
      c.fillStyle = "#fff";
      c.fill();
      c.restore();
    }
  }

  let loop = 0;
  function animeer() {
    cancelAnimationFrame(tekenen);
    const stil = getComputedStyle(document.documentElement).getPropertyValue("--beweging").trim() === "0"
      || matchMedia("(prefers-reduced-motion: reduce)").matches;
    let vorige = -100;
    const tempo = { rust: 1, luistert: 1.6, denkt: 6, spreekt: 3 };  // de bol leeft mee met het gesprek
    const stap = (t) => {
      if (!zichtbaar) return;
      if (t - vorige > 48) {
        if (!stil) loop += Math.min(t - vorige, 100) * tempo[document.body.dataset.ring];
        bol(loop);
        vorige = t;
      }  // ongeveer 20 beelden per seconde spaart je Mac
      if (!stil) tekenen = requestAnimationFrame(stap);
    };
    tekenen = requestAnimationFrame(stap);
  }
  addEventListener("resize", () => { if (zichtbaar) animeer(); });

  return {
    zet(aan) {
      zichtbaar = aan;
      clearInterval(klok);
      clearTimeout(ophalen);
      if (!aan) return;
      tik();
      klok = setInterval(tik, 1000);
      ververs();
      animeer();
    },
    ververs,
  };
})();

// Alles is geladen: kijk of je al ingelogd bent en begin.
api("/api/ingelogd").then((s) => (s.ingelogd ? toonJarvis() : toonLogin())).catch((fout) => {
  toonLogin();
  $("login-fout").textContent = fout.message;
});
