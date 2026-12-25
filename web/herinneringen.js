"use strict";
// Toont herinneringen die afgaan, op elk scherm. De Mac zelf spreekt ze uit.

const Herinneringen = (() => {
  let aan = false, klok = 0, getoond = "";

  function toon(lijst) {
    if (JSON.stringify(lijst) === getoond) return;  // niet opnieuw voorlezen aan schermlezers
    getoond = JSON.stringify(lijst);
    $("meldingen").replaceChildren(...lijst.map((h) => {
      const el = document.createElement("div");
      el.className = "herinnering";
      const tijd = document.createElement("strong");
      tijd.textContent = h.tijd;
      const tekst = document.createElement("span");
      tekst.textContent = h.tekst;
      const knop = document.createElement("button");
      knop.className = "hoofdknop";
      knop.textContent = "Got it";
      knop.onclick = async () => {
        try { await api(`/api/herinneringen/${h.id}/gezien`, { methode: "POST" }); kijk(); } catch (fout) { meld(fout.message); }
      };
      el.append(tijd, tekst, knop);
      return el;
    }));
  }

  async function kijk() {
    clearTimeout(klok);
    if (!aan || document.hidden) return;
    try {
      const lijst = await api("/api/herinneringen/meldingen");
      if (aan) toon(lijst);
    } catch { /* de volgende keer beter; andere meldingen vertellen al dat de verbinding weg is */ }
    clearTimeout(klok);
    if (aan) klok = setTimeout(kijk, 5000);
  }
  document.addEventListener("visibilitychange", kijk);

  return {
    zet(nieuw) {
      aan = nieuw;
      if (aan) kijk(); else { clearTimeout(klok); toon([]); }
    },
  };
})();
