"use strict";
// Het infoscherm. Toont elk paneel dat de server aanlevert; verzint zelf niets.

const Info = (() => {
  const maak = (soort, klasse, tekst) => {
    const el = document.createElement(soort);
    if (klasse) el.className = klasse;
    if (tekst !== undefined) el.textContent = tekst;
    return el;
  };
  let klok = 0, ophalen = 0, zichtbaar = false, getekend = "";

  // ---------- Panelen ----------
  // Een wijzer in de stijl van de grote ring: draaiende randen, streepjes en een gloeiende boog.
  function meter(regel) {
    const el = maak("div", `meter ${regel.stand}`);
    const wijzer = maak("div", "wijzer");
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 100 100");
    svg.setAttribute("aria-hidden", "true");
    for (const [klasse, r, streep] of [
      ["buiten draait traag", 48, "30 8 4 8"], ["streepjes", 42.5, "0.5 2"], ["baan", 35, "100 0"],
      ["boog", 35, `${regel.deel} 100`], ["binnen draait terug", 26, "18 15.33"],
    ]) {
      const c = document.createElementNS(ns, "circle");
      for (const [k, w] of Object.entries({ cx: 50, cy: 50, r, pathLength: 100, class: klasse, "stroke-dasharray": streep })) c.setAttribute(k, w);
      if (klasse === "boog") c.setAttribute("transform", "rotate(-90 50 50)");  // begint bovenaan
      svg.append(c);
    }
    wijzer.append(svg, maak("strong", "", regel.waarde));
    el.append(wijzer, maak("span", "", regel.naam));
    return el;
  }

  function regelEl(regel) {
    const el = maak(regel.link ? "a" : regel.gesprek_id ? "button" : "div", "regel");
    if (regel.link) el.href = regel.link;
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

  // Vaste plek per agent, ook zodra hij echt gekoppeld is. Onbekende agenten komen onderaan.
  const PLEK = { "saxo bank": "info-links", whoop: "info-links", shopify: "info-rechts", marketing: "info-rechts" };
  const WAT = {
    "saxo bank": "Your shares and investments",
    whoop: "Recovery, sleep and strain",
    shopify: "Sales and figures for your brand",
    marketing: "Creative ideas for your brand",
    reminders: "What Ultron remembers for you",
  };

  function teken(info) {
    const nieuw = JSON.stringify([info.panelen.filter((p) => p.agent), info.nog_niet_gekoppeld]);
    if (nieuw === getekend) return;
    getekend = nieuw;
    const delen = { "info-links": [], "info-rechts": [], "info-onder": [] };
    const zet = (titel, el) => {
      const sleutel = titel.toLowerCase();
      if (WAT[sleutel]) el.querySelector("h2").after(maak("p", "wat", WAT[sleutel]));
      delen[PLEK[sleutel] || "info-onder"].push(el);
    };
    for (const p of info.panelen) if (p.agent) zet(p.titel, paneelEl(p));
    for (const naam of info.nog_niet_gekoppeld) {
      const el = maak("section", "paneel later");
      el.append(maak("h2", "", naam), maak("p", "", "Not connected yet"));
      zet(naam, el);
    }
    const volgorde = Object.keys(WAT);
    const rang = (el) => volgorde.indexOf(el.querySelector("h2").textContent.toLowerCase());
    for (const [id, els] of Object.entries(delen)) $(id).replaceChildren(...els.sort((a, b) => rang(a) - rang(b)));
  }

  function toon(info) {
    teken(info);
    // Van de panelen die niet op het scherm staan, zie je hier alleen de problemen.
    const regels = info.panelen.filter((p) => !p.agent).flatMap((p) => p.regels);
    const probleem = regels.find((r) => r.stand === "fout") || regels.find((r) => r.stand === "let_op");
    const stand = probleem ? `Attention: ${probleem.naam}` : "All good";
    $("info-stand").className = probleem ? probleem.stand : "goed";
    $("info-stand").title = probleem ? probleem.waarde : "";
    if ($("info-stand").textContent !== stand) $("info-stand").textContent = stand;
  }

  async function ververs() {
    clearTimeout(ophalen);
    try {
      const info = await api("/api/info");
      if (zichtbaar) toon(info);
    } catch (fout) {
      $("info-stand").className = "fout";
      $("info-stand").textContent = fout.code ? fout.message : "No connection";
    }
    clearTimeout(ophalen);
    if (zichtbaar) ophalen = setTimeout(ververs, 5000);
  }

  function tik() {
    const nu = new Date();
    $("info-tijd").textContent = nu.toLocaleTimeString("en-GB");
    $("info-datum").textContent = nu.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  }

  // ---------- Uitzoomen ----------
  // De grote ring van het startscherm krimpt naar het midden; daarna verschijnt al het andere tegelijk.
  async function zoom(van) {
    const scherm = $("info"), knop = $("info-ring");
    scherm.classList.add("zoomt");
    scherm.scrollTop = 0;
    knop.style.opacity = 0;
    await Promise.race([ververs(), new Promise((r) => setTimeout(r, 600))]);
    knop.style.opacity = "";
    const naar = knop.getBoundingClientRect();
    if (zichtbaar && van?.width && naar.width) {
      const dx = van.x + van.width / 2 - (naar.x + naar.width / 2);
      const dy = van.y + van.height / 2 - (naar.y + naar.height / 2);
      const beweging = knop.animate(
        [{ transform: `translate(${dx}px, ${dy}px) scale(${van.width / naar.width})` }, { transform: "none" }],
        { duration: stil() ? 0 : 900, easing: "cubic-bezier(.7, 0, .2, 1)" });
      await Promise.race([beweging.finished.catch(() => {}), new Promise((r) => setTimeout(r, 1200))]);
    }
    scherm.classList.remove("zoomt");
  }
  const stil = () => getComputedStyle(document.documentElement).getPropertyValue("--beweging").trim() === "0"
    || matchMedia("(prefers-reduced-motion: reduce)").matches;

  return {
    zet(aan, van) {
      const was = zichtbaar;
      zichtbaar = aan;
      clearInterval(klok);
      clearTimeout(ophalen);
      if (!aan) return;
      tik();
      klok = setInterval(tik, 1000);
      if (van && !was) zoom(van); else ververs();
    },
    ververs,
  };
})();

// Alles is geladen: kijk of je al ingelogd bent en begin.
api("/api/ingelogd").then((s) => (s.ingelogd ? toonJarvis() : toonLogin())).catch((fout) => {
  toonLogin();
  $("login-fout").textContent = fout.message;
});
