"use strict";
// Praten met Ultron. Geluid gaat alleen naar je eigen Ultron-server en wordt nergens bewaard.
// Hij luistert vanzelf. "Hey Ultron" opent het infoscherm; daar begint elke vraag met "Ultron". Het sluit
// als je afscheid neemt of hem een tijd niets vraagt. Met altijd_naam = uit is de naam daar niet nodig.

const Stem = (() => {
  const PER_SECONDE = 16000 / 512;               // blokjes geluid per seconde
  const blokken = (s) => Math.round(s * PER_SECONDE);
  let ctx = null, stroom = null, bron = null, knooppunt = null;
  let modus = "uit";        // "uit", "wacht" (op Hey Ultron) of "gesprek"
  let doof = false;         // tijdens nadenken en praten luistert hij niet, ook niet naar zichzelf
  let probleem = "";        // waarom hij niet luistert
  let laatst = 0;           // wanneer je voor het laatst iets zei
  let minuten = 10;         // zo lang stilte sluit het gesprek; 0 = nooit
  let altijdNaam = true;
  let vrijNaVraag = true;   // stelt hij zelf een vraag, dan mag je antwoord 8 seconden zonder naam
  let isKlaar = false;      // alles is uitgesproken; wat je nu zegt is een antwoord en niet zijn eigen stem
  let vrijTot = 0;          // na alleen zijn naam mag je vraag er even zonder naam achteraan
  let sessie = 0;           // verandert bij aan en uit
  let ronde = 0;            // verandert ook bij onderbreken; oud werk wordt dan genegeerd
  let neemtAfscheid = false;  // je nam afscheid in je eigen woorden: na zijn antwoord sluit het gesprek
  let laatLos = null, overgenomen = false;

  // ---------- Wanneer praat iemand? ----------
  let ruis = 0.003, aanloop, opname, stil, luid, zonderNaam = false;
  function begin() { tijdens = ""; aanloop = []; opname = null; stil = 0; luid = 0; }

  // ---------- Meeluisteren terwijl hij nadenkt of praat ----------
  // "Ultron, stop", "Ultron, shorter" of "Ultron, <nieuwe vraag>". Zonder zijn naam gebeurt er niets.
  let antwoordt = false, mee = null, meeAanloop = [], meeLuid = 0, echo = 0;
  let tijdens = "";         // deze opname begon terwijl hij nog praatte: "gewekt" of "misschien"

  function vergeetMee() { mee = null; meeAanloop = []; meeLuid = 0; }

  function hoorMee(blok, sterkte) {
    // Een beetje van zijn eigen stem lekt soms in de microfoon; jij moet daar bovenuit komen.
    const grens = Math.max(0.008, ruis * 3, praat ? echo * 1.8 : 0);
    if (praat) echo = echo * 0.985 + sterkte * 0.015;
    if (!mee) {
      meeAanloop.push(blok);
      if (meeAanloop.length > blokken(0.5)) meeAanloop.shift();
      meeLuid = sterkte > grens ? meeLuid + 1 : 0;
      if (meeLuid >= 4) mee = { opname: meeAanloop, stil: 0, gevraagd: 0, onderweg: false, uitgepraat: isKlaar };
      return;
    }
    mee.opname.push(blok);
    mee.stil = sterkte > grens ? 0 : mee.stil + 1;
    if (mee.onderweg) return;
    const klaar = mee.stil > blokken(0.4), nieuw = mee.opname.length - mee.gevraagd;
    if (klaar && nieuw <= blokken(0.4)) return vergeetMee();  // alles al nagekeken: niet voor hem
    if (klaar ? mee.opname.length > blokken(0.8) : nieuw > blokken(1.6)) luisterNaam();
    else if (klaar) vergeetMee();
  }

  async function luisterNaam() {
    const mijn = ronde, dit = mee;
    dit.onderweg = true;
    dit.gevraagd = dit.opname.length;
    let gewekt = false;
    try {
      const r = await fetch("/api/stem/luister?wekwoord=1&kort=1&tijdens=1", {
        method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: naarGeluid(dit.opname),
      });
      gewekt = r.ok && (await r.json()).gewekt;
    } catch { /* dan praat hij gewoon door */ }
    if (mijn !== ronde || dit !== mee) return;
    dit.onderweg = false;
    if (gewekt) {
      onderbreek();           // meteen stil; daarna je zin rustig afmaken
      opname = dit.opname;
      stil = dit.stil;
      zonderNaam = false;
      tijdens = "gewekt";
      stand("Listening…", "luistert");
    } else if (dit.opname.length > blokken(4)) {  // hij hoeft alleen het laatste stukje te onthouden
      dit.opname = dit.opname.slice(-blokken(2));
      dit.gevraagd = Math.max(0, dit.opname.length - (dit.stil ? 0 : blokken(0.4)));
    }
  }

  function hoor(blok) {
    if (modus === "uit" || (doof && !antwoordt)) return;
    let som = 0;
    for (const m of blok) som += m * m;
    const sterkte = Math.sqrt(som / blok.length);
    if (doof) return hoorMee(blok, sterkte);
    const grens = Math.max(0.008, ruis * 3);
    if (magVrij()) document.documentElement.style.setProperty("--geluid", Math.min(1, sterkte * 9).toFixed(2));
    if (!opname) {
      aanloop.push(blok);
      if (aanloop.length > blokken(0.5)) aanloop.shift();
      luid = sterkte > grens ? luid + 1 : 0;
      if (luid < 4) {
        if (!luid) ruis = ruis * 0.95 + sterkte * 0.05;
        if (vrijTot && Date.now() > vrijTot) { vrijTot = 0; toonStand(); }
        if (modus === "gesprek" && minuten && Date.now() - laatst > minuten * 60000) sluit();
        return;
      }
      opname = aanloop;
      zonderNaam = magVrij();
      stil = 0;
      return;
    }
    opname.push(blok);
    stil = sterkte > grens ? 0 : stil + 1;
    const tevol = opname.length > blokken(28);
    if (tevol) ruis = Math.max(ruis, sterkte / 2);  // blijvend lawaai: grens omhoog
    if (stil > blokken(0.9) || tevol) klaar();
  }

  const magVrij = () => modus === "gesprek" && (!altijdNaam || Date.now() < vrijTot);

  function klaar() {
    const stukken = opname, onderbroken = tijdens;
    begin();
    if (!stukken || stukken.length < blokken(0.6)) return;
    verwerk(naarGeluid(stukken), onderbroken);
  }

  function naarGeluid(stukken) {
    const geluid = new Int16Array(stukken.length * 512);
    stukken.forEach((blok, i) => blok.forEach((m, j) => {
      geluid[i * 512 + j] = Math.max(-1, Math.min(1, m)) * 32767;
    }));
    return geluid;
  }

  async function verwerk(geluid, onderbroken = "") {
    const mijn = ronde;
    const wacht = modus === "wacht", metNaam = !zonderNaam;
    doof = true;
    try {
      const r = await fetch(`/api/stem/luister${metNaam ? `?wekwoord=1${wacht ? "" : "&kort=1"}${onderbroken ? "&tijdens=1" : ""}${onderbroken === "gewekt" ? "&gestopt=1" : ""}` : ""}`, {
        method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: geluid,
      });
      const uitkomst = await r.json();
      if (mijn !== ronde) return;
      if (r.status === 401) return toonLogin();
      if (!r.ok) throw new Error(uitkomst.detail || uitkomst.fout || "Listening failed.");
      probleem = "";
      if (uitkomst.gewekt || uitkomst.tekst) { laatst = Date.now(); vrijTot = 0; }
      if (uitkomst.afscheid) {
        if (!wacht) { toonGesprek(uitkomst.tekst, uitkomst.afscheid); await zeg(uitkomst.afscheid); }
        if (mijn !== ronde) return;
        sluit();
      } else {
        if (wacht && uitkomst.gewekt) open();
        if (uitkomst.gewekt && !uitkomst.tekst) { piep(); vrijTot = Date.now() + 8000; }
        if (uitkomst.tekst) { 
          neemtAfscheid = false;
          await beantwoord(uitkomst.tekst);
          if (mijn !== ronde) return;
          laatst = Date.now();
          if (neemtAfscheid) sluit();
          else if (vrijNaVraag && /\?["')\s]*$/.test(antwoord)) vrijTot = Date.now() + 8000;
        }
      }
    } catch (fout) {
      if (mijn !== ronde) return;
      probleem = fout instanceof TypeError ? "No connection to Ultron. Is it running?" : fout.message;
    }
    const nogBezig = mee;   // je begon te praten net voor hij klaar was: neem dat mee, anders mist hij de helft
    begin();
    vergeetMee();
    doof = false;
    if (nogBezig && modus === "gesprek") {
      opname = nogBezig.opname;
      stil = nogBezig.stil;
      zonderNaam = nogBezig.uitgepraat && magVrij();  // je antwoordde meteen na zijn vraag
      tijdens = zonderNaam ? "" : "misschien";
    }
    toonStand();
  }

  // ---------- Het gesprek ----------
  function open() {
    modus = "gesprek";
    if (!bezig) nieuwGesprek();
    toonGesprek("", "");
    location.hash = "info";
  }

  function sluit() {
    modus = "wacht";
    vrijTot = 0;
    if (!bezig) nieuwGesprek();  // het startscherm is weer alleen de ring
    location.hash = "";
    toonStand();
  }

  function toonGesprek(vraagtekst, antwoord) {
    $("info-vraag").textContent = vraagtekst;
    $("info-antwoord").textContent = antwoord;
    $("info-antwoord").scrollTop = $("info-antwoord").scrollHeight;
  }

  // ---------- Terugpraten ----------
  let vraagtekst = "", antwoord = "", tekst = "", rij = Promise.resolve(), speelt = null, praat = false;
  let antwoordRonde = -1;   // hoort bij het antwoord dat nu wordt voorgelezen

  async function beantwoord(nieuweVraag) {
    const mijn = ronde;
    vergeetMee();
    isKlaar = false;
    antwoordt = true;
    toonGesprek(nieuweVraag, "");
    stand("Thinking…", "denkt");
    while (bezig) {  // het vorige antwoord wordt nog afgerond
      await new Promise((r) => setTimeout(r, 100));
      if (mijn !== ronde) return;
    }
    antwoordRonde = mijn;
    vraagtekst = nieuweVraag;
    antwoord = tekst = "";
    rij = Promise.resolve();
    const mislukt = await vraag(vraagtekst, false, true);
    if (mijn !== ronde) return;  // onderbroken: niets meer zeggen
    if (tekst.trim()) zegZin(tekst);
    tekst = "";
    if (mislukt) toonGesprek(vraagtekst, [antwoord, mislukt].filter(Boolean).join("\n"));
    await uitgepraat(mijn);
    if (mijn === ronde) antwoordt = false;
  }

  // Iets dat hij alvast zegt terwijl hij nog zoekt. Het hoort niet bij het antwoord.
  function tussendoor(zin) {
    if (antwoordRonde !== ronde) return;
    toonGesprek(vraagtekst, zin);
    zegZin(zin);
  }

  async function zeg(zin) {
    const mijn = ronde;
    rij = Promise.resolve();
    zegZin(zin);
    await uitgepraat(mijn);
  }

  async function uitgepraat(mijn) {
    await rij;
    if (mijn !== ronde) return;
    praat = false;
    isKlaar = true;
    await new Promise((r) => setTimeout(r, 300));  // laat de echo uitsterven
  }

  // Nieuwe stukjes antwoord: zodra er een zin af is, wordt die uitgesproken.
  function stuk(nieuw) {
    if (antwoordRonde !== ronde) return;
    antwoord += nieuw;
    toonGesprek(vraagtekst, antwoord);
    tekst += nieuw;
    for (;;) {
      const einde = tekst.slice(20).search(/[.!?…:]["')]?\s|\n/);
      if (einde < 0 || (tekst.match(/```/g) || []).length % 2) return;
      const knip = 20 + einde + 2;
      zegZin(tekst.slice(0, knip));
      tekst = tekst.slice(knip);
    }
  }

  function zegZin(zin) {
    const mijn = ronde;
    const ophalen = api("/api/stem/spreek", { methode: "POST", data: { tekst: zin.slice(0, 2000) }, stroom: true })
      .then((r) => (r.status === 204 ? null : r.arrayBuffer()))
      .then((b) => b && ctx.decodeAudioData(b));
    ophalen.catch(() => {});
    rij = rij.then(async () => {
      if (mijn !== ronde) return;
      const geluid = await ophalen;
      if (!geluid || mijn !== ronde) return;
      praat = true;
      stand(antwoordt ? "Say \"Ultron, stop\" to interrupt" : "Ultron is speaking", "spreekt");
      Uitleg.zegt(zin);  // het scherm wijst de stap aan die hij nu vertelt
      await new Promise((af) => {
        speelt = ctx.createBufferSource();
        speelt.buffer = geluid;
        speelt.connect(ctx.destination);
        speelt.onended = af;
        speelt.start();
      });
      speelt = null;
    }).catch((fout) => { if (mijn === ronde) meld(fout.message); });
  }

  function piep() {
    [660, 880].forEach((toon, i) => {
      const o = ctx.createOscillator(), g = ctx.createGain(), t = ctx.currentTime + i * 0.12;
      o.frequency.value = toon;
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(0.12, t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + 0.12);
      o.connect(g).connect(ctx.destination);
      o.start(t);
      o.stop(t + 0.13);
    });
  }

  // Klik op de ring of de bol terwijl hij denkt of praat: hij stopt en luistert weer naar je.
  function onderbreek() {
    if (modus !== "gesprek" || !doof) return;
    ronde++;
    if (speelt) speelt.stop();
    if (bezig) $("stop").click();
    praat = antwoordt = false;
    vergeetMee();
    laatst = Date.now();
    begin();
    doof = false;
    toonStand();
  }

  // ---------- Aan en uit ----------
  function stand(uitleg, ring) {
    for (const id of ["stem-stand", "info-stem"]) if ($(id).textContent !== uitleg) $(id).textContent = uitleg;
    if (ring) zetRing(ring);
  }

  function toonStand() {
    document.documentElement.style.setProperty("--geluid", 0);
    document.querySelectorAll(".microfoon").forEach((knop) => {
      knop.setAttribute("aria-pressed", modus !== "uit");
      knop.textContent = modus === "uit" ? "Microphone off" : "Microphone on";
    });
    const ring = bezig ? "denkt" : magVrij() ? "luistert" : "rust";
    document.body.classList.toggle("stem-probleem", Boolean(probleem));
    stand(probleem || (modus === "uit" ? "" : magVrij() ? "Listening…" : modus === "gesprek" ? "Start your question with \"Ultron\"" : "Say \"Hey Ultron\""), ring);
  }

  function uit(reden = "") {
    sessie++;
    ronde++;
    modus = "uit";
    probleem = reden;
    vrijTot = 0;
    doof = praat = antwoordt = overgenomen = false;
    vergeetMee();
    if (speelt) speelt.stop();
    stroom?.getTracks().forEach((t) => t.stop());
    bron?.disconnect();
    knooppunt?.disconnect();
    stroom = bron = knooppunt = null;
    laatLos?.();
    laatLos = null;
    toonStand();
  }

  // Eén tabblad tegelijk luistert, anders krijg je dubbel antwoord. Het nieuwste wint.
  function pakBeurt(mijn) {
    navigator.locks?.request("ultron-microfoon", { steal: true }, () => new Promise((los) => {
      if (mijn === sessie) laatLos = los; else los();
    })).catch(() => {
      if (mijn !== sessie) return;
      uit("Ultron is listening in another tab.");
      overgenomen = true;
    });
  }

  // Sommige browsers laten geluid pas toe na een klik of toets. Dan is één keer, waar dan ook, genoeg.
  async function wekGeluid(mijn) {
    const probeer = () => Promise.race([ctx.resume(), new Promise((r) => setTimeout(r, 1000))]);
    await probeer();
    if (ctx.state === "running" || mijn !== sessie) return;
    document.body.classList.add("stem-probleem");
    stand("Your browser needs one click first, anywhere on the page");
    await new Promise((af) => {
      const soorten = ["pointerdown", "keydown"];
      const kijk = () => {
        if (ctx.state !== "running" && mijn === sessie) return;
        soorten.forEach((s) => removeEventListener(s, probeer, true));
        ctx.removeEventListener("statechange", kijk);
        af();
      };
      soorten.forEach((s) => addEventListener(s, probeer, true));
      ctx.addEventListener("statechange", kijk);
      kijk();
    });
  }

  async function aan() {
    uit();
    const mijn = sessie;
    modus = "wacht";
    doof = true;
    toonStand();
    stand("Getting ready…");
    try {
      if (!navigator.mediaDevices) throw new Error("The microphone only works via localhost or HTTPS.");
      ctx ||= new AudioContext();
      ctx.resume();  // op een iPhone moet dit meteen bij de klik gebeuren
      const nieuweStroom = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (mijn !== sessie) { nieuweStroom.getTracks().forEach((t) => t.stop()); return; }
      stroom = nieuweStroom;
      stroom.getTracks()[0].onended = () => { if (mijn === sessie) uit("The microphone was disconnected."); };
      pakBeurt(mijn);
      await wekGeluid(mijn);
      if (!ctx.metMicrofoon) { await ctx.audioWorklet.addModule("/microfoon.js"); ctx.metMicrofoon = true; }
      const server = await api("/api/stem");
      if (server.reden) throw new Error(server.reden);
      minuten = server.gesprek_minuten;
      altijdNaam = server.altijd_naam;
      vrijNaVraag = server.antwoord_zonder_naam;
      await api("/api/stem/klaarzetten", { methode: "POST" });
      if (mijn !== sessie) return;
      bron = ctx.createMediaStreamSource(stroom);
      knooppunt = new AudioWorkletNode(ctx, "microfoon", { numberOfOutputs: 0 });
      knooppunt.port.onmessage = (e) => hoor(e.data);
      bron.connect(knooppunt);
      begin();
      doof = false;
      toonStand();
    } catch (fout) {
      if (mijn !== sessie) return;
      uit({
        NotAllowedError: "Allow your browser to use the microphone, then click \"Microphone off\".",
        NotFoundError: "No microphone was found.",
      }[fout.name] || fout.message);
    }
  }

  const onthoud = (waarde) => { try { localStorage.setItem("microfoon", waarde); } catch { /* dan niet */ } };
  const uitgezet = () => { try { return localStorage.getItem("microfoon") === "uit"; } catch { return false; } };

  document.querySelectorAll(".microfoon").forEach((knop) => {
    knop.onclick = () => { if (modus === "uit") { onthoud("aan"); aan(); } else { onthoud("uit"); uit(); } };
  });
  $("ring-knop").onclick = () => { if (modus === "gesprek" && doof) onderbreek(); else location.hash = "info"; };
  $("info-ring").onclick = onderbreek;
  document.addEventListener("visibilitychange", () => { if (!document.hidden && overgenomen) aan(); });

  return {
    stuk,
    tussendoor,
    afscheid: () => { neemtAfscheid = true; },
    uit,
    start: () => { if (modus === "uit" && !uitgezet()) aan(); },
    ring: () => (praat ? "spreekt" : modus === "gesprek" && doof ? "denkt" : magVrij() ? "luistert" : "rust"),
  };
})();
