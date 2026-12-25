"use strict";
// Praten met Jarvis. Geluid gaat alleen naar je eigen Jarvis-server en wordt nergens bewaard.

const Stem = (() => {
  const PER_SECONDE = 16000 / 512;               // blokjes geluid per seconde
  const blokken = (s) => Math.round(s * PER_SECONDE);
  let ctx = null, stroom = null, bron = null, knooppunt = null;
  let modus = "uit";        // "uit", "knop" (één vraag) of "wek" (wacht op Hey Jarvis)
  let doof = false;         // tijdens nadenken en praten luistert hij niet, ook niet naar zichzelf
  let aandacht = 0;         // zolang dit loopt is "Hey Jarvis" niet nodig
  let vervolg = 6;
  let ronde = 0;            // verandert bij stoppen; oud werk wordt dan genegeerd

  // ---------- Wanneer praat iemand? ----------
  let ruis, aanloop, opname, stil, luid;
  function begin() { aanloop = []; opname = null; stil = 0; luid = 0; }

  function hoor(blok) {
    if (modus === "uit" || doof) return;
    let som = 0;
    for (const m of blok) som += m * m;
    const sterkte = Math.sqrt(som / blok.length);
    const grens = Math.max(0.008, ruis * 3);
    document.documentElement.style.setProperty("--geluid", Math.min(1, sterkte * 9).toFixed(2));
    if (!opname) {
      aanloop.push(blok);
      if (aanloop.length > blokken(0.5)) aanloop.shift();
      luid = sterkte > grens ? luid + 1 : 0;
      if (luid < 4) {
        if (!luid) ruis = ruis * 0.95 + sterkte * 0.05;
        if (aandacht && !--aandacht) toonStand();
        else if (modus === "knop" && ++stil > blokken(8)) { zeg("Ik hoorde niets."); uit(); }
        return;
      }
      opname = aanloop;
      stil = 0;
      return;
    }
    opname.push(blok);
    stil = sterkte > grens ? 0 : stil + 1;
    const tevol = opname.length > blokken(28);
    if (tevol) ruis = Math.max(ruis, sterkte / 2);  // blijvend lawaai: grens omhoog
    if (stil > blokken(0.9) || tevol) klaar();
  }

  function klaar() {
    const stukken = opname;
    begin();
    if (!stukken || stukken.length < blokken(0.6)) return;
    const geluid = new Int16Array(stukken.length * 512);
    stukken.forEach((blok, i) => blok.forEach((m, j) => {
      geluid[i * 512 + j] = Math.max(-1, Math.min(1, m)) * 32767;
    }));
    verwerk(geluid);
  }

  async function verwerk(geluid) {
    const mijn = ronde;
    const wachtOpNaam = modus === "wek" && !aandacht;
    const knop = modus === "knop";
    doof = true;
    if (!wachtOpNaam) stand("Even denken…", "denkt");
    try {
      const r = await fetch(`/api/stem/luister${wachtOpNaam ? "?wekwoord=1" : ""}`, {
        method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: geluid,
      });
      const uitkomst = await r.json();
      if (mijn !== ronde) return;
      if (r.status === 401) return toonLogin();
      if (!r.ok) throw new Error(uitkomst.detail || uitkomst.fout || "Het luisteren lukte niet.");
      if (uitkomst.gewekt && uitkomst.tekst && !bezig) {
        aandacht = 0;
        if (knop) laatMicrofoonLos();
        location.hash = "";
        await beantwoord(uitkomst.tekst);
        if (mijn !== ronde) return;
        if (modus === "wek") aandacht = blokken(vervolg);
      } else if (uitkomst.gewekt && !uitkomst.tekst && wachtOpNaam) {
        piep();
        aandacht = blokken(8);
      } else if (knop) {
        zeg("Dat verstond ik niet. Probeer het nog eens.");
      }
    } catch (fout) {
      if (mijn !== ronde) return;
      zeg(fout.message);
    }
    if (knop) return uit();
    begin();
    doof = false;
    toonStand();
  }

  // ---------- Terugpraten ----------
  let tekst = "", rij = Promise.resolve(), speelt = null, praat = false;
  let antwoordRonde = -1;   // hoort bij het antwoord dat nu wordt voorgelezen

  async function beantwoord(vraagtekst) {
    const mijn = antwoordRonde = ronde;
    tekst = "";
    rij = Promise.resolve();
    stand("Even denken…", "denkt");
    await vraag(vraagtekst, false, true);
    if (mijn !== ronde) return;  // onderbroken: niets meer zeggen
    if (tekst.trim()) zegZin(tekst);
    tekst = "";
    await rij;
    if (mijn !== ronde) return;
    praat = false;
    await new Promise((r) => setTimeout(r, 300));  // laat de echo uitsterven
  }

  // Nieuwe stukjes antwoord: zodra er een zin af is, wordt die uitgesproken.
  function stuk(nieuw) {
    if (antwoordRonde !== ronde) return;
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
      stand("Tik op de ring om te stoppen", "spreekt");
      await new Promise((af) => {
        speelt = ctx.createBufferSource();
        speelt.buffer = geluid;
        speelt.connect(ctx.destination);
        speelt.onended = af;
        speelt.start();
      });
      speelt = null;
    }).catch((fout) => { if (mijn === ronde) zeg(fout.message); });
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

  // ---------- Aan en uit ----------
  function stand(uitleg, ring) {
    $("stem-stand").textContent = uitleg;
    if (ring) zetRing(ring);
  }
  const zeg = (uitleg) => meld(uitleg);

  function toonStand() {
    document.documentElement.style.setProperty("--geluid", 0);
    $("praat").setAttribute("aria-pressed", modus === "knop");
    $("wek").setAttribute("aria-pressed", modus === "wek");
    if (modus === "uit") stand("", bezig ? "denkt" : "rust");
    else if (modus === "knop" || aandacht) stand("Ik luister…", "luistert");
    else stand("Zeg \"Hey Jarvis\"", "rust");
  }

  function laatMicrofoonLos() {
    stroom?.getTracks().forEach((t) => t.stop());
    bron?.disconnect();
    knooppunt?.disconnect();
    stroom = bron = knooppunt = null;
  }

  function uit() {
    ronde++;
    modus = "uit";
    aandacht = 0;
    doof = praat = false;
    if (speelt) speelt.stop();
    laatMicrofoonLos();
    if (typeof bezig !== "undefined") toonStand();
  }

  async function aan(nieuw) {
    uit();
    const mijn = ronde;
    modus = nieuw;
    doof = true;
    meld("");
    stand("Even klaarzetten…");
    try {
      ctx ||= new AudioContext();
      const wakker = ctx.resume();  // moet meteen bij de klik gebeuren (iPhone)
      if (!navigator.mediaDevices) throw new Error("De microfoon werkt alleen via localhost of HTTPS.");
      const nieuweStroom = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (mijn !== ronde) { nieuweStroom.getTracks().forEach((t) => t.stop()); return; }
      stroom = nieuweStroom;
      await wakker;
      if (!ctx.metMicrofoon) { await ctx.audioWorklet.addModule("/microfoon.js"); ctx.metMicrofoon = true; }
      const { reden, vervolg_seconden } = await api("/api/stem");
      if (reden) throw new Error(reden);
      vervolg = vervolg_seconden;
      await api("/api/stem/klaarzetten", { methode: "POST" });
      if (mijn !== ronde) return;
      stroom.getTracks()[0].onended = () => { if (mijn === ronde && modus === "wek") { uit(); zeg("De microfoon is losgekoppeld."); } };
      bron = ctx.createMediaStreamSource(stroom);
      knooppunt = new AudioWorkletNode(ctx, "microfoon", { numberOfOutputs: 0 });
      knooppunt.port.onmessage = (e) => hoor(e.data);
      bron.connect(knooppunt);
      ruis = 0.003;
      begin();
      doof = false;
      toonStand();
    } catch (fout) {
      if (mijn !== ronde) return;
      uit();
      zeg({
        NotAllowedError: "Jarvis mag de microfoon nog niet gebruiken. Geef je browser toestemming en probeer het opnieuw.",
        NotFoundError: "Er is geen microfoon gevonden.",
      }[fout.name] || fout.message);
    }
  }

  // Ring of microfoonknop: praten, zin afronden, of Jarvis onderbreken.
  function druk() {
    if (praat || (modus !== "uit" && doof)) {
      const wek = modus === "wek";
      uit();
      if (bezig) $("stop").click();
      if (wek) aan("wek");
      return;
    }
    if (bezig) return;
    if (modus === "knop") { if (opname) klaar(); else uit(); return; }
    if (modus === "wek") { begin(); aandacht = blokken(8); toonStand(); return; }
    aan("knop");
  }

  $("praat").onclick = $("ring-knop").onclick = druk;
  $("wek").onclick = () => { if (modus === "wek") uit(); else aan("wek"); };

  return { stuk, uit, praat: () => praat };
})();
