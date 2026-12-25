"use strict";
// Tekent een scène uit losse voorwerpen. modules/simulatie.py bepaalt wat er staat en wat het doet.
// Elke plek is een functie van de tijd (in seconden): er wordt niets onthouden, dus pauze en sneller werken vanzelf.

const Simulatie = (() => {
  const TAU = Math.PI * 2;
  let c, b, h, T, e, gy, rood, grijs, beeld, os, info;  // e = maat van een gewoon voorwerp (straal), gy = hoogte van de grond
  const G = 9;                                      // zwaartekracht, in voorwerpen per seconde²
  const gok = (n) => { const x = Math.sin(n * 127.1 + 11.7) * 43758.5; return x - Math.floor(x); };
  const klem = (x, a, z) => Math.min(z, Math.max(a, x));

  // ---------- Waar is het? ----------
  function straal(o) { return o.maat * e * (o.doet === "baan" ? info.krimp[o.doel] ?? 1 : 1); }

  function rust(o) {
    const r = straal(o);
    if (o.op !== undefined && o.op !== null) {
      const onder = os[o.op], p = plaats(onder), R = straal(onder);
      if (o.ligging === "inside") return { x: p.x, y: p.y };
      if (o.ligging === "under") return { x: p.x + R * 0.5, y: Math.min(gy - r, p.y + R + r) };
      return { x: p.x + (gok(o.id) - 0.5) * R * 0.3, y: p.y - R * 0.9 - r * (o.ligging === "above" ? 1.8 : 0.85) };
    }
    const vrij = beeld.achtergrond === "ruimte" || beeld.achtergrond === "leeg" || beeld.achtergrond === "onderwater";
    const y = vrij ? h * 0.92 - (o.y ?? 0.5) * h * 0.84 : gy - r * (o.plek === "zee" ? 0.55 : 0.95) - (o.y ?? 0) * (gy - h * 0.08);
    return { x: (o.x ?? 0.5) * b, y: Math.max(r * 1.1, y) };
  }

  function baan(o) {
    const d = os[o.doel], rd = straal(d), r = straal(o), n = info.banen[o.doel], genest = d.doet === "baan";
    if (o.teken === "elektron") {
      const kantel = (o.baan * Math.PI) / Math.max(n, 1), a = T * 2.4 + o.baan * 2.1, R = Math.min(b, h) * 0.38;
      const x = Math.cos(a) * R, y = Math.sin(a) * R * 0.34;
      return { dx: x * Math.cos(kantel) - y * Math.sin(kantel), dy: x * Math.sin(kantel) + y * Math.cos(kantel), rx: R, ry: R * 0.34, kantel, z: Math.sin(a) };
    }
    const f = o.baan / n, land = beeld.achtergrond === "land" || beeld.achtergrond === "nacht" || beeld.achtergrond === "zee";
    let rx, ry;
    if (genest) rx = ry = rd * 1.5 + r + (o.baan - 1) * r * 2.4;
    else {
      const ruimte = Math.max(info.nestmaat[o.doel] || 0, r) + 4;
      rx = rd + r + 6 + Math.max(0, b * 0.48 - ruimte - rd - r - 6) * f;
      ry = land ? rx * 0.3 : rd + r + 4 + Math.max(0, h * 0.46 - ruimte - rd - r - 4) * f;
      rx = Math.min(rx, ry * (land ? 9 : 1.7));
    }
    // Verder weg gaat langzamer, zoals bij echte planeten (derde wet van Kepler).
    const w = genest ? 2.6 / o.baan : 0.55 * Math.pow(Math.max(f, 0.15), -1.5) * (n > 3 ? 0.35 : 1);
    const a = -T * w * (o.vaart || 1) - o.id * 2.1;
    return { dx: Math.cos(a) * rx, dy: Math.sin(a) * ry, rx, ry, kantel: 0, z: Math.sin(a) };
  }

  function stuit(t, hoog) {  // valt van `hoog`, en houdt na elke stuit 72% van zijn snelheid
    let duur = Math.sqrt((2 * hoog) / G), v = G * duur;
    if (t < duur) return hoog - 0.5 * G * t * t;
    t -= duur;
    for (let i = 0; i < 7; i++) {
      v *= 0.82;
      duur = (2 * v) / G;
      if (t < duur) return v * t - 0.5 * G * t * t;
      t -= duur;
    }
    return 0;
  }

  // Geeft x, y, draai (hoek), s (grootte), en voor sommige bewegingen extra gegevens.
  function plaats(o) {
    if (info.klaar[o.id]) return info.klaar[o.id];
    const p = bereken(o);
    info.klaar[o.id] = { draai: 0, s: 1, zicht: 1, ...p };
    return info.klaar[o.id];
  }

  function bereken(o) {
    const r = straal(o), t = T * (o.vaart || 1), p = rust(o);
    if (o.doet === "baan" && os[o.doel]) {
      const d = plaats(os[o.doel]), q = baan(o);
      return { x: d.x + q.dx, y: d.y + q.dy, z: q.z, baan: { ...q, x: d.x, y: d.y }, richting: Math.sign(-q.z) || 1 };
    }
    switch (o.doet) {
      case "opstijgen": {
        const u = (t + o.nr) % 7 - 1.1, d = u > 0 ? 0.5 * 2.4 * u * u * e : 0, op = p.y - d;
        return { x: p.x + (u > -0.6 && u < 0.6 ? Math.sin(t * 50) * 1.5 : 0), y: op, stuw: u > -0.7 ? klem(u + 0.7, 0, 1) : 0, zicht: op < -r * 3 ? 0 : klem((u + 1.1) * 3, 0, 1), omhoog: true };
      }
      case "vallen": {
        const boven = r * 1.2, onder = beeld.achtergrond === "ruimte" ? h + r * 2 : gy - r * 0.95, u = (t + o.nr * 0.7) % 3.4 - 0.5;
        const d = u > 0 ? 0.5 * G * u * u * e : 0;
        return { x: p.x, y: Math.min(onder, boven + d), draai: Math.min(d, onder - boven) / (e * 6) };
      }
      case "stuiteren": {
        const muren = os.filter((x) => x.teken === "muur").map((x) => x.x * b), hoog = ((gy - r * 2.4) / e) * 0.75, y = gy - r - stuit((t + o.nr * 0.4) % 9, hoog) * e;
        if (muren.length < 2) return { x: p.x, y };
        const links = Math.min(...muren) + e * 0.5 + r, breed = Math.max(...muren) - e * 0.5 - r - links, f = ((t * 0.42 + o.nr * 0.3) % 2 + 2) % 2;
        return { x: links + breed * (f < 1 ? f : 2 - f), y, draai: f * 6 };
      }
      case "springen": { const f = (t * 1.15 + o.nr * 0.3) % 1; return { x: p.x, y: p.y - 4 * f * (1 - f) * e * 2, draai: Math.sin(t * 3.6) * 0.12 }; }
      case "slingeren": return { ...p, draai: 0.65 * Math.cos(t * 1.9 + o.nr) };
      case "draaien": return { ...p, draai: t * 1.1, wentelt: true };
      case "ontploffen": {
        if (o.teken === "vulkaan" || o.teken === "vuur") return p;
        const u = (t + o.nr) % 4.6;
        return { x: p.x + (u > 0.8 && u < 1.6 ? Math.sin(t * 60) * 3 : 0), y: p.y, zicht: u < 1.6 ? 1 : 0, knal: u - 1.6 };
      }
      case "botsen": {
        const d = os[o.doel];
        if (!d) return p;
        const q = rust(d), u = t % 5, raak = 1.9, samen = d.doet === "botsen", zij = Math.sign(q.x - p.x) || 1;
        const midden = samen ? (p.x + q.x) / 2 : q.x, eind = midden - zij * (samen ? r : (r + straal(d)) * 0.8);
        const f = Math.min(1, u / raak), x = p.x + (eind - p.x) * f * f, na = Math.max(0, u - raak);
        const terug = (1 - Math.exp(-na * 3)) * e * 0.9, y = p.y + (samen ? 0 : (q.y - p.y) * f * f);
        return { x: x - zij * terug, y: y - Math.max(0, na * (0.8 - na) * 2.2) * e, draai: -zij * terug / e * 0.35, richting: zij,
          raak: na > 0 && (!samen || o.id < o.doel) ? { x: midden - (samen ? 0 : zij * straal(d) * 0.8), y, t: na } : null };
      }
      case "naar": {  // rustig vertrekken, rustig aankomen, even blijven staan
        const d = os[o.doel];
        if (!d) return p;
        const q = plaats(d), f = klem(((t + o.nr * 0.8) % 8 - 0.6) / 5.2, 0, 1), g = f * f * (3 - 2 * f), hoek = Math.atan2(q.y - p.y, q.x - p.x);
        const L = Math.max(0, Math.hypot(q.x - p.x, q.y - p.y) - straal(d) - r * 0.8);
        return { x: p.x + Math.cos(hoek) * L * g, y: p.y + Math.sin(hoek) * L * g, richting: Math.sign(q.x - p.x) || 1, koers: hoek };
      }
      case "volgen": {
        const d = os[o.doel];
        if (!d) return p;
        const q = plaats(d), kant = q.richting || 1, los = r + straal(d) + e * (0.5 + 0.35 * Math.sin(t * 1.3)) + o.nr * r * 1.6;
        return { x: q.x - kant * los, y: o.plek === "grond" && beeld.achtergrond === "land" ? p.y - Math.abs(Math.sin(t * 7)) * r * 0.2 : q.y, richting: kant };
      }
      case "zweven": return { x: p.x + Math.sin(t * 0.7 + o.id) * e * 0.5, y: p.y + Math.sin(t * 1.1 + o.id * 2) * e * 0.35, draai: Math.sin(t * 0.6 + o.id) * 0.08 };
      case "groeien": case "krimpen": {
        const f = Math.min(1, (t % 6) / 4.5), s = o.doet === "groeien" ? 0.25 + 1.15 * f : 1.3 - 1.1 * f;
        return { x: p.x, y: o.plek === "grond" && gy < h ? p.y + r * 0.95 * (1 - s) : p.y, s };
      }
      case "kloppen": { const f = (t * 1.15) % 1, slag = Math.exp(-((f - 0.12) ** 2) / 0.004) + 0.6 * Math.exp(-((f - 0.36) ** 2) / 0.004); return { ...p, s: 1 + 0.16 * slag }; }
      case "zinken": { const f = klem((t % 11 - 1) / 8, 0, 1); return { x: p.x, y: p.y + f * f * (h - gy + r * 2.4), draai: Math.min(0.75, f * 1.5), zinkt: true }; }
      case "rijden": {
        const kant = o.kant === "left" ? -1 : 1, breed = b + r * 4, gang = o.plek === "lucht" ? 0.15 : 0.13;
        const f = (((o.x ?? 0.5) * 0.6 + t * gang + o.nr * 0.17) % 1 + 1) % 1, hup = o.teken === "emoji" && o.plek !== "lucht" ? Math.abs(Math.sin(t * 7)) * r * 0.05 : 0;
        return { x: kant > 0 ? f * breed - r * 2 : b + r * 2 - f * breed, y: p.y - hup + (o.plek === "lucht" ? Math.sin(t * 1.3) * r * 0.2 : 0), richting: kant, draai: o.teken === "bal" ? kant * f * breed / r : 0 };
      }
      default: return p;
    }
  }

  // ---------- Tekenen ----------
  function rond(x, y, r, vul, lijn, dikte = 1) {
    c.beginPath();
    c.arc(x, y, Math.max(0, r), 0, TAU);
    if (vul) { c.fillStyle = vul; c.fill(); }
    if (lijn) { c.strokeStyle = lijn; c.lineWidth = dikte; c.stroke(); }
  }
  function vlak(punten, vul, lijn, dikte = 1) {
    c.beginPath();
    punten.forEach(([x, y]) => c.lineTo(x, y));
    c.closePath();
    if (vul) { c.fillStyle = vul; c.fill(); }
    if (lijn) { c.strokeStyle = lijn; c.lineWidth = dikte; c.stroke(); }
  }
  function bol(x, y, r, stops) {
    const g = c.createRadialGradient(x - r * 0.3, y - r * 0.35, r * 0.05, x, y, r);
    stops.forEach(([plek, kleur]) => g.addColorStop(plek, kleur));
    rond(x, y, r, g);
  }
  function gloed(x, y, r, kleur) {  // kleur als "r g b"
    const g = c.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, `rgb(${kleur} / .55)`);
    g.addColorStop(1, `rgb(${kleur} / 0)`);
    rond(x, y, r, g);
  }
  // De schaduwkant wijst van de zon af, als er een zon is.
  function schaduw(x, y, r) {
    const zon = os.find((o) => o.teken === "zon"), q = zon ? plaats(zon) : { x: x - r, y: y - r }, a = Math.atan2(q.y - y, q.x - x);
    const g = c.createRadialGradient(x + Math.cos(a) * r * 0.7, y + Math.sin(a) * r * 0.7, r * 0.2, x + Math.cos(a) * r * 0.4, y + Math.sin(a) * r * 0.4, r * 1.55);
    g.addColorStop(0, "rgb(255 255 255 / .18)");
    g.addColorStop(0.45, "rgb(0 0 0 / .05)");
    g.addColorStop(1, "rgb(0 0 0 / .8)");
    rond(x, y, r, g);
  }
  function vlammen(x, y, r, kracht = 1, omlaag = false) {
    c.globalCompositeOperation = "lighter";
    for (let i = 0; i < 16; i++) {
      const f = (T * (1.1 + gok(i) * 0.7) + gok(i + 50)) % 1, kant = (gok(i + 9) - 0.5) * r * 1.1 * (1 - f * 0.7), kl = f < 0.35 ? "255 210 90" : f < 0.7 ? "255 130 40" : "255 50 50";
      rond(x + kant + Math.sin(T * 6 + i) * r * 0.06, y + (omlaag ? 1 : -1) * f * r * 1.9 * kracht, r * 0.36 * (1 - f) * (0.6 + 0.4 * kracht), `rgb(${kl} / ${0.6 * (1 - f)})`);
    }
    c.globalCompositeOperation = "source-over";
  }
  function rook(x, y, r, n = 9, tempo = 0.28) {
    for (let i = 0; i < n; i++) {
      const f = (T * tempo + i / n) % 1;
      rond(x + Math.sin(i * 3 + f * 4) * r * 0.5 * f + f * r * 0.5, y - f * r * 3, r * (0.2 + f * 0.6), `rgb(150 150 160 / ${0.28 * (1 - f)})`);
    }
  }
  function knal(x, y, r, u) {
    if (u < 0 || u > 2.4) return;
    c.globalCompositeOperation = "lighter";
    if (u < 0.5) gloed(x, y, r * (1.2 + u * 5), "255 190 90");
    rond(x, y, r * u * 3.4, null, `rgb(255 120 70 / ${klem(0.8 - u * 0.7, 0, 1)})`, 2.5);
    for (let i = 0; i < 38; i++) {
      const a = gok(i) * TAU, v = r * (1.2 + gok(i + 70) * 3.6), wrijving = 1 - Math.exp(-u * 1.8);
      rond(x + Math.cos(a) * v * wrijving, y + Math.sin(a) * v * wrijving + 0.5 * e * 1.4 * u * u, Math.max(1, r * 0.11 * (1 - u / 2.4)), `rgb(255 ${90 + gok(i + 5) * 150} 60 / ${1 - u / 2.4})`);
    }
    c.globalCompositeOperation = "source-over";
  }

  const prenten = new Map();  // een emoji één keer groot tekenen, eventueel in een andere kleur
  function prent(emoji, kleur) {
    const naam = emoji + (kleur || "");
    if (prenten.has(naam)) return prenten.get(naam);
    const doek = document.createElement("canvas"), k = doek.getContext("2d");
    doek.width = doek.height = 320;
    k.font = '240px "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", sans-serif';
    k.textAlign = "center";
    k.textBaseline = "middle";
    k.fillStyle = "#e6e6ea";
    k.fillText(emoji, 160, 172);
    if (kleur) {
      k.globalCompositeOperation = "source-atop";
      k.globalAlpha = 0.6;
      k.fillStyle = kleur;
      k.fillRect(0, 0, 320, 320);
    }
    if (prenten.size > 60) prenten.clear();
    prenten.set(naam, doek);
    return doek;
  }
  // Apple tekent bijna alles met de neus naar links; deze kijken naar rechtsboven.
  const SCHUIN = new Set(["🚀", "✈️"]);

  const TEKEN = {
    emoji(o, p, r) {
      c.save();
      c.translate(p.x, p.y);
      let hoek = p.draai;
      if (SCHUIN.has(o.emoji)) hoek += p.koers !== undefined ? p.koers + Math.PI / 4 : p.omhoog ? -Math.PI / 4 : p.richting < 0 ? -Math.PI * 0.75 : p.richting ? Math.PI / 4 : 0;
      if (o.doet === "slingeren") c.translate(0, -r);
      c.rotate(hoek);
      if (o.doet === "slingeren") c.translate(0, r);
      if (p.richting > 0 && !SCHUIN.has(o.emoji)) c.scale(-1, 1);
      c.drawImage(prent(o.emoji, o.kleur), -r * 1.33, -r * 1.33, r * 2.66, r * 2.66);
      c.restore();
    },
    zon(o, p, r) {
      const k = o.kleur || "#ffb347";
      gloed(p.x, p.y, r * (2 + 0.08 * Math.sin(T * 2)), "255 140 50");
      for (let i = 0; i < 14; i++) {
        const a = i / 14 * TAU + T * 0.12, l = 1.16 + 0.1 * Math.sin(T * 2.3 + i * 2);
        c.beginPath(); c.moveTo(p.x + Math.cos(a) * r * 1.06, p.y + Math.sin(a) * r * 1.06); c.lineTo(p.x + Math.cos(a) * r * l, p.y + Math.sin(a) * r * l);
        c.strokeStyle = "rgb(255 170 80 / .6)"; c.lineWidth = 2; c.stroke();
      }
      bol(p.x, p.y, r, [[0, "#fff8e6"], [0.45, k], [1, "#e2552a"]]);
    },
    planeet(o, p, r, basis) {
      c.save();
      rond(p.x, p.y, r, o.kleur || basis);
      c.clip();
      const n = r > 22 ? 6 : 4;
      for (let i = 0; i < n; i++) {
        c.fillStyle = i % 2 ? "rgb(255 255 255 / .13)" : "rgb(0 0 0 / .13)";
        const y = p.y - r + (2 * r * i) / n + Math.sin(T * 0.5 + i) * r * 0.04;
        c.fillRect(p.x - r, y, r * 2, r / n);
      }
      const vlek = ((T * 0.3) % 2 - 1) * r * 1.4;
      c.beginPath(); c.ellipse(p.x + vlek, p.y + r * 0.3, r * 0.24, r * 0.12, 0, 0, TAU); c.fillStyle = "rgb(0 0 0 / .2)"; c.fill();
      c.restore();
      schaduw(p.x, p.y, r);
    },
    saturnus(o, p, r, basis) {
      const ring = (van, tot) => { for (const [f, k, d] of [[1.55, "rgb(224 197 138 / .8)", 0.18], [1.95, "rgb(190 170 130 / .55)", 0.13]]) {
        c.beginPath(); c.ellipse(p.x, p.y, r * f * 0.92, r * f * 0.3, -0.3, van, tot); c.strokeStyle = k; c.lineWidth = r * d; c.stroke(); } };
      ring(Math.PI, TAU);
      TEKEN.planeet(o, p, r * 0.8, basis);
      ring(0, Math.PI);
    },
    aarde(o, p, r) {
      gloed(p.x, p.y, r * 1.4, "80 160 255");
      c.save();
      rond(p.x, p.y, r, o.kleur || "#2c78d8");
      c.clip();
      // Vlekken land die over de bol schuiven; geen echte landkaart.
      for (const [lengte, breedte, w, l] of [[0, -0.35, 0.42, 0.3], [0.5, 0.3, 0.28, 0.42], [1.9, -0.25, 0.6, 0.32], [2.3, 0.15, 0.34, 0.36], [3.9, 0.45, 0.3, 0.2], [4.6, -0.5, 0.35, 0.2]]) {
        const a = lengte + T * 0.7, voor = Math.cos(a);
        if (voor <= 0) continue;
        c.beginPath(); c.ellipse(p.x + Math.sin(a) * r * 0.95, p.y + breedte * r, r * w * voor, r * l, 0.3, 0, TAU);
        c.fillStyle = "#4fae6b"; c.fill();
      }
      for (const y of [-0.92, 0.95]) { c.beginPath(); c.ellipse(p.x, p.y + y * r, r * 0.5, r * 0.14, 0, 0, TAU); c.fillStyle = "rgb(255 255 255 / .85)"; c.fill(); }
      c.restore();
      schaduw(p.x, p.y, r);
    },
    maan(o, p, r) {
      rond(p.x, p.y, r, o.kleur || "#c9cad2");
      for (const [x, y, s] of [[-0.35, -0.2, 0.22], [0.3, 0.25, 0.28], [0.1, -0.5, 0.14], [-0.25, 0.45, 0.16]]) rond(p.x + x * r, p.y + y * r, s * r, "rgb(90 92 104 / .45)");
      schaduw(p.x, p.y, r);
    },
    rots(o, p, r) {
      const vlug = p.richting && (o.doet === "botsen" || o.doet === "rijden") || o.doet === "vallen" && o.naam !== "rock";
      if (vlug && !(p.raak)) for (let i = 1; i < 9; i++) rond(p.x - (p.richting || 0) * i * r * 0.42, p.y - (p.richting ? 0 : i * r * 0.42), r * (1 - i / 10), `rgb(255 ${150 - i * 12} 50 / ${0.32 - i * 0.03})`);
      vlak([...Array(9)].map((_, i) => { const a = i / 9 * TAU + p.draai + (p.richting ? T : 0), s = r * (0.78 + gok(i + 3) * 0.3); return [p.x + Math.cos(a) * s, p.y + Math.sin(a) * s]; }), o.kleur || "#8a7f78", "#c9bdb3", 1.5);
    },
    zwart_gat(o, p, r) {
      gloed(p.x, p.y, r * 1.9, "255 90 50");
      for (let i = 0; i < 90; i++) {
        const R = r * (0.75 + gok(i) * 1.05), a = gok(i + 200) * TAU + T * 2.2 * Math.pow(r / R, 1.5);
        rond(p.x + Math.cos(a) * R, p.y + Math.sin(a) * R * 0.33, 1 + gok(i + 7) * 1.6, `rgb(255 ${110 + gok(i + 4) * 130} 80 / .8)`);
      }
      rond(p.x, p.y, r * 0.58, "#000", "rgb(255 200 150 / .9)", 2);
      for (let i = 0; i < 30; i++) {
        const R = r * (0.75 + gok(i) * 1.05), a = (gok(i + 90) + T * 0.3) % 1 * Math.PI;
        rond(p.x + Math.cos(a) * R, p.y + Math.sin(a) * R * 0.33, 1.4, "rgb(255 210 160 / .9)");
      }
    },
    stelsel(o, p, r) {
      gloed(p.x, p.y, r * 0.6, "255 220 190");
      for (let i = 0; i < 260; i++) {
        const f = gok(i), a = (i % 3) * TAU / 3 + f * 5.2 - T * 0.25 + (gok(i + 300) - 0.5) * 0.7, R = f * r;
        rond(p.x + Math.cos(a) * R, p.y + Math.sin(a) * R * 0.55, 0.6 + gok(i + 5) * 1.3, i % 4 ? "rgb(235 235 245 / .75)" : rood(0.9));
      }
    },
    bal(o, p, r) {
      const k = o.kleur || "#ff3042";
      if (o.plek === "grond" && gy < h) { c.beginPath(); c.ellipse(p.x, gy, r * 0.9, r * 0.14, 0, 0, TAU); c.fillStyle = `rgb(0 0 0 / ${klem(0.6 - (gy - p.y) / h, 0.1, 0.5)})`; c.fill(); }
      rond(p.x, p.y, r, k);
      c.save(); c.translate(p.x, p.y); c.rotate(p.draai); c.beginPath(); c.ellipse(0, 0, r * 0.98, r * 0.32, 0, 0, TAU); c.strokeStyle = "rgb(255 255 255 / .35)"; c.lineWidth = 2; c.stroke(); c.restore();
      bol(p.x, p.y, r, [[0, "rgb(255 255 255 / .65)"], [0.4, "rgb(255 255 255 / 0)"], [1, "rgb(0 0 0 / .45)"]]);
    },
    ballon(o, p, r) {
      c.beginPath(); c.moveTo(p.x, p.y + r); c.quadraticCurveTo(p.x + Math.sin(T * 1.5) * r * 0.5, p.y + r * 1.7, p.x, p.y + r * 2.3); c.strokeStyle = grijs(0.8); c.lineWidth = 1.2; c.stroke();
      c.beginPath(); c.ellipse(p.x, p.y, r * 0.8, r, 0, 0, TAU); c.fillStyle = o.kleur || "#ff3042"; c.fill();
      c.beginPath(); c.ellipse(p.x - r * 0.28, p.y - r * 0.4, r * 0.14, r * 0.25, 0.5, 0, TAU); c.fillStyle = "rgb(255 255 255 / .55)"; c.fill();
    },
    slinger(o, p, r) {
      const L = Math.min(h * 0.6, r * 4), x0 = p.x, y0 = h * 0.12, a = p.draai, x = x0 + Math.sin(a) * L, y = y0 + Math.cos(a) * L;
      c.beginPath(); c.arc(x0, y0, L, Math.PI / 2 - 0.65, Math.PI / 2 + 0.65); c.setLineDash([4, 8]); c.strokeStyle = rood(0.5); c.lineWidth = 1.5; c.stroke(); c.setLineDash([]);
      c.fillStyle = grijs(0.8); c.fillRect(x0 - r * 0.8, y0 - 5, r * 1.6, 5);
      c.beginPath(); c.moveTo(x0, y0); c.lineTo(x, y); c.strokeStyle = "#ececee"; c.lineWidth = 2; c.stroke();
      TEKEN.bal({ ...o, plek: "los" }, { x, y, draai: 0 }, r * 0.35);
      p.label = { x, y: y + r * 0.35 };
    },
    kern(o, p, r) {
      gloed(p.x, p.y, r * 1.7, "255 70 70");
      for (let i = 0; i < 14; i++) {
        const a = i * 2.4 + T * 0.2, R = r * 0.17 * Math.sqrt(i) * 1.15;
        bol(p.x + Math.cos(a) * R, p.y + Math.sin(a) * R, r * 0.3, i % 2 ? [[0, "#fff"], [0.4, "#ff5a5a"], [1, "#9c1020"]] : [[0, "#fff"], [0.4, "#b9bbc6"], [1, "#50525e"]]);
      }
    },
    elektron(o, p, r) { gloed(p.x, p.y, r * 2.6, "90 170 255"); bol(p.x, p.y, r * 0.75, [[0, "#fff"], [0.5, o.kleur || "#5aaaff"], [1, "#1c4f9c"]]); },
    vulkaan(o, p, r) {
      const top = p.y - r * 0.75, bodem = p.y + r, actief = o.doet === "ontploffen";
      if (actief) {
        rook(p.x, top, r * 0.42, 12, 0.22);
        gloed(p.x, top, r * 0.9, "255 90 40");
        c.globalCompositeOperation = "lighter";
        for (let i = 0; i < 46; i++) {  // elke brok volgt een echte worpbaan
          const u = (T * 0.75 + gok(i)) % 1 * 2.3, vx = (gok(i + 31) - 0.5) * r * 1.5, vy = r * (1.3 + gok(i + 77) * 1.2);
          const y = top - vy * u + 0.5 * r * 1.7 * u * u;
          if (y < bodem) rond(p.x + vx * u, y, r * 0.05 * (1.3 - u * 0.35), `rgb(255 ${klem(200 - u * 80, 40, 200)} 60 / .95)`);
        }
        c.globalCompositeOperation = "source-over";
      }
      const g = c.createLinearGradient(0, top, 0, bodem);
      g.addColorStop(0, "#6b4a43"); g.addColorStop(1, "#241c1f");
      vlak([[p.x - r * 0.24, top], [p.x - r * 0.08, top + r * 0.08], [p.x + r * 0.1, top + r * 0.05], [p.x + r * 0.24, top], [p.x + r * 0.62, p.y + r * 0.2], [p.x + r * 1.15, bodem], [p.x - r * 1.15, bodem], [p.x - r * 0.6, p.y + r * 0.15]], o.kleur || g, grijs(0.6), 1.5);
      if (actief) for (const [k, l] of [[-0.1, 0.9], [0.09, 1.25], [0.2, 0.6]]) {
        c.beginPath(); c.moveTo(p.x + k * r, top + r * 0.04);
        for (let i = 1; i <= 8; i++) c.lineTo(p.x + k * r * (1 + i * 0.32) + Math.sin(i * 1.7 + k * 20) * r * 0.05, top + r * 0.04 + (l * r * i) / 8);
        c.strokeStyle = `rgb(255 ${110 + 40 * Math.sin(T * 3 + k * 9)} 40)`; c.lineWidth = r * 0.06; c.lineCap = "round"; c.stroke(); c.lineCap = "butt";
      }
    },
    berg(o, p, r) {
      const v = p.y + r;
      vlak([[p.x - r * 0.1, v], [p.x + r * 0.7, p.y - r * 0.25], [p.x + r * 1.45, v]], "#26272e", grijs(0.4));
      vlak([[p.x - r * 1.3, v], [p.x - r * 0.2, p.y - r * 0.9], [p.x + r * 0.95, v]], o.kleur || "#3b3d47", grijs(0.7), 1.5);
      vlak([[p.x - r * 0.2, p.y - r * 0.9], [p.x + r * 0.13, p.y - r * 0.35], [p.x - r * 0.08, p.y - r * 0.48], [p.x - r * 0.25, p.y - r * 0.28], [p.x - r * 0.38, p.y - r * 0.45], [p.x - r * 0.57, p.y - r * 0.3]], "#eceef4");
    },
    muur(o, p, r) {
      const w = e * 0.5, hoog = Math.min(gy * 0.75, r * 3.4), y0 = gy - hoog;
      c.fillStyle = o.kleur || "#4a4b55"; c.fillRect(p.x - w, y0, w * 2, hoog);
      c.strokeStyle = "rgb(0 0 0 / .45)"; c.lineWidth = 1.5;
      for (let i = 0, y = y0; y < gy; y += e * 0.4, i++) { c.strokeRect(p.x - w, y, w * 2, Math.min(e * 0.4, gy - y)); const x = p.x + (i % 2 ? w * 0.35 : -w * 0.35); c.beginPath(); c.moveTo(x, y); c.lineTo(x, Math.min(gy, y + e * 0.4)); c.stroke(); }
    },
    flat(o, p, r) {
      const w = r * 0.62, top = p.y - r;
      c.fillStyle = o.kleur || "#2c2d35"; c.fillRect(p.x - w, top, w * 2, r * 1.97); c.strokeStyle = grijs(0.7); c.lineWidth = 1.5; c.strokeRect(p.x - w, top, w * 2, r * 1.97);
      for (let i = 0; i < 32; i++) { c.fillStyle = gok(i + o.id * 7) > 0.4 ? "rgb(255 205 120 / .85)" : "rgb(255 255 255 / .08)"; c.fillRect(p.x - w * 0.8 + (i % 4) * w * 0.43, top + r * 0.14 + Math.floor(i / 4) * r * 0.22, w * 0.28, r * 0.12); }
    },
    vuur(o, p, r) { gloed(p.x, p.y + r * 0.3, r * 1.9, "255 120 40"); vlammen(p.x, p.y + r * 0.85, r); vlammen(p.x + r * 0.1, p.y + r * 0.85, r * 0.7); },
    rook(o, p, r) { rook(p.x, p.y + r, r); },
    doos(o, p, r) {
      const s = r * 0.8, d = s * 0.45, k = o.kleur || "#a8714a";
      c.save(); c.translate(p.x, p.y + r * 0.15); c.rotate(p.draai);
      vlak([[-s, -s], [-s + d, -s - d], [s + d, -s - d], [s, -s]], k); vlak([[-s, -s], [-s + d, -s - d], [s + d, -s - d], [s, -s]], "rgb(255 255 255 / .25)");
      vlak([[s, -s], [s + d, -s - d], [s + d, s - d], [s, s]], k); vlak([[s, -s], [s + d, -s - d], [s + d, s - d], [s, s]], "rgb(0 0 0 / .35)");
      vlak([[-s, -s], [s, -s], [s, s], [-s, s]], k, "rgb(255 255 255 / .3)", 1.5);
      c.restore();
    },
    wolk(o, p, r) { wolk(p.x, p.y, r, o.kleur || "#aeb1bd"); },
    onbekend(o, p, r) {
      const k = o.kleur || null;
      c.save(); c.translate(p.x, p.y); c.rotate(p.draai);
      const zes = (s, d) => [...Array(6)].map((_, i) => { const a = i / 6 * TAU + d; return [Math.cos(a) * s, Math.sin(a) * s]; });
      const buiten = zes(r, Math.PI / 6);
      vlak(buiten, k || rood(0.22), rood(1), 2);
      for (const i of [0, 2, 4]) { c.beginPath(); c.moveTo(0, 0); c.lineTo(...buiten[(i + 1) % 6]); c.strokeStyle = rood(0.7); c.stroke(); }
      c.restore();
    },
  };

  function wolk(x, y, r, kleur) {
    c.fillStyle = kleur;
    c.beginPath();
    for (const [dx, dy, s] of [[-0.7, 0.12, 0.42], [-0.25, -0.15, 0.58], [0.3, -0.05, 0.52], [0.75, 0.15, 0.38], [0, 0.2, 0.5]]) { c.moveTo(x + (dx + s) * r, y + dy * r); c.arc(x + dx * r, y + dy * r, s * r, 0, TAU); }
    c.fill();
  }

  function weer(o) {
    const n = o.aantal > 1 ? 160 : 110;
    for (let i = 0; i < 5; i++) wolk(b * (0.08 + i * 0.21) + Math.sin(T * 0.2 + i) * 8, h * 0.07 + (i % 2) * h * 0.025, e * 1.5, i % 2 ? "#555762" : "#454751");
    if (o.teken === "bliksem") {
      const ronde = Math.floor(T / 2.8), u = T % 2.8;
      if (u < 0.45) {
        const zicht = 1 - u / 0.45;
        c.beginPath();
        let x = b * (0.25 + gok(ronde) * 0.5);
        c.moveTo(x, h * 0.1);
        for (let i = 1; i <= 9; i++) { x += (gok(ronde * 10 + i) - 0.5) * b * 0.1; c.lineTo(x, h * 0.1 + (gy - h * 0.1) * i / 9); }
        c.strokeStyle = `rgb(255 245 210 / ${zicht})`; c.lineWidth = 3.5; c.stroke(); c.strokeStyle = `rgb(255 220 130 / ${zicht * 0.3})`; c.lineWidth = 11; c.stroke();
      }
      return;
    }
    for (let i = 0; i < n; i++) {
      const x = gok(i) * b, top = h * 0.1;
      if (o.teken === "regen") {
        const f = (T * (1.1 + gok(i + 9) * 0.4) + gok(i + 99)) % 1, y = top + f * (gy - top);
        c.beginPath(); c.moveTo(x, y); c.lineTo(x - 2, y + e * 0.35); c.strokeStyle = o.kleur || "rgb(130 185 255 / .65)"; c.lineWidth = 1.6; c.stroke();
        if (f > 0.93 && i % 2) { c.beginPath(); c.ellipse(x, gy + 3, (f - 0.93) * e * 6, 2, 0, 0, TAU); c.strokeStyle = "rgb(130 185 255 / .5)"; c.lineWidth = 1; c.stroke(); }
      } else {
        const f = (T * (0.1 + gok(i + 9) * 0.07) + gok(i + 99)) % 1;
        rond(x + Math.sin(T + i) * 12, top + f * (gy - top), 1.5 + gok(i + 4) * 2, o.kleur || "rgb(240 243 255 / .9)");
      }
    }
  }

  function achter() {
    const waar = beeld.achtergrond;
    if (waar === "ruimte" || waar === "nacht") for (let i = 0; i < 90; i++) rond(gok(i) * b, gok(i + 500) * (waar === "nacht" ? gy : h), 0.5 + gok(i + 40) * 1.1, `rgb(235 235 245 / ${0.25 + 0.4 * Math.abs(Math.sin(T * 0.8 + i))})`);
    if (waar === "leeg" || waar === "land") {  // een fijn raster, zoals op de rest van de pagina
      c.strokeStyle = grijs(0.07); c.lineWidth = 1;
      for (let x = b / 2 % 44; x < b; x += 44) { c.beginPath(); c.moveTo(x, 0); c.lineTo(x, waar === "land" ? gy : h); c.stroke(); }
      for (let y = 0; y < (waar === "land" ? gy : h); y += 44) { c.beginPath(); c.moveTo(0, y); c.lineTo(b, y); c.stroke(); }
    }
    if (waar === "onderwater") {
      const g = c.createLinearGradient(0, 0, 0, h);
      g.addColorStop(0, "rgb(50 130 200 / .5)"); g.addColorStop(1, "rgb(8 25 55 / .75)");
      c.fillStyle = g; c.fillRect(0, 0, b, h);
      for (let i = 0; i < 26; i++) { const f = (T * (0.06 + gok(i) * 0.08) + gok(i + 60)) % 1; rond(gok(i + 5) * b + Math.sin(T * 2 + i) * 6, h * (1 - f), 1.5 + gok(i + 8) * 4, null, "rgb(200 230 255 / .45)"); }
    }
    if (waar === "land" || waar === "nacht") {
      const g = c.createLinearGradient(0, gy, 0, h);
      g.addColorStop(0, "#2d2a2e"); g.addColorStop(1, "#141316");
      c.fillStyle = g; c.fillRect(0, gy, b, h - gy);
      c.beginPath(); c.moveTo(0, gy); c.lineTo(b, gy); c.strokeStyle = rood(0.8); c.lineWidth = 2; c.stroke();
    }
    if (waar === "zee") for (const o of os) if (o.plek === "grond") {  // wat niet drijft, staat op een eiland
      const p = plaats(o), R = straal(o) * (o.teken === "vulkaan" ? 1.55 : 1.4);
      c.beginPath(); c.ellipse(p.x, gy + e * 0.15, R, e * 0.45, 0, 0, TAU); c.fillStyle = "#4b4038"; c.fill();
    }
  }

  function zee(voor) {
    for (let laag = voor ? 1 : 0; laag < (voor ? 3 : 1); laag++) {
      c.beginPath(); c.moveTo(0, h);
      for (let x = 0; x <= b + 8; x += 8) c.lineTo(x, gy + laag * e * 0.4 + Math.sin(x / (e * 1.1) + T * (1.3 - laag * 0.25) + laag * 2) * e * 0.13);
      c.lineTo(b, h); c.closePath();
      c.fillStyle = ["#1d4f86", "rgb(28 84 145 / .5)", "rgb(16 52 100 / .5)"][laag]; c.fill();
      c.strokeStyle = "rgb(150 200 255 / .5)"; c.lineWidth = 1.5; c.stroke();
    }
  }

  function voorwerp(o) {
    const p = plaats(o), r = straal(o) * p.s, [soort, extra] = o.teken.split(":");
    if (p.stuw && p.zicht) { vlammen(p.x, p.y + r * 0.85, r * 0.55 * p.stuw, 1 + p.stuw * 0.6, true); if (p.y > gy - r * 6) rook(p.x - r * 0.4, gy, r * 0.8, 9, 0.5); }
    if (p.zicht > 0) {
      c.globalAlpha = p.zicht;
      TEKEN[soort](o, p, r, extra);
      if (o.doet === "branden" && soort !== "vuur") { vlammen(p.x, p.y + r * 0.5, r * 0.8); rook(p.x, p.y - r, r * 0.4); }
      c.globalAlpha = 1;
    }
    if (p.knal !== undefined) knal(p.x, p.y, r, p.knal);
  }

  function naamkaartje(o, kies) {  // pas na de zee, anders verdwijnt de naam onder water
    const p = plaats(o), r = straal(o) * p.s, soort = o.teken.split(":")[0];
    if (p.zicht <= 0 || p.stuw) return;
    const l = p.label || { x: p.x, y: p.y + r * (soort === "saturnus" ? 0.8 : 1) }, klein = info.banen[o.doel] > 4 && o.doet === "baan";
    if (kies && !p.label) {
      c.beginPath(); c.arc(p.x, p.y, r * 1.25 + 4, T, T + 1.9); c.moveTo(p.x + Math.cos(T + Math.PI) * (r * 1.25 + 4), p.y + Math.sin(T + Math.PI) * (r * 1.25 + 4)); c.arc(p.x, p.y, r * 1.25 + 4, T + Math.PI, T + Math.PI + 1.9);
      c.strokeStyle = rood(0.9); c.lineWidth = 2; c.stroke();
    }
    if (o.nr === 0 || kies) {
      c.font = `600 ${klein ? 10 : 12}px "Avenir Next", system-ui, sans-serif`;
      c.textAlign = "center"; c.textBaseline = "top";
      c.fillStyle = kies ? "#fff" : grijs(0.95);
      c.fillText(o.naam.toUpperCase(), klem(l.x, 30, b - 30), Math.min(h - 14, l.y + (kies ? 10 : 7)));
    }
  }

  function teken(k) {
    ({ c, b, h, rood, grijs, beeld } = k);
    T = (k.t / 1000) * (beeld.tempo || 1);
    os = beeld.objecten;
    const vrij = ["ruimte", "leeg", "onderwater"].includes(beeld.achtergrond), staand = os.filter((o) => o.doet !== "baan" && o.plek !== "weer").length;
    e = Math.min(b * 0.075, h * 0.085) * (staand > 5 ? 5 / staand : 1);
    gy = vrij ? h : h * (beeld.achtergrond === "zee" ? 0.72 : 0.84);
    info = { klaar: {}, banen: {}, krimp: {}, nestmaat: {} };
    for (const o of os) if (o.doet === "baan" && o.doel !== null) info.banen[o.doel] = (info.banen[o.doel] || 0) + 1;
    for (const d in info.banen) info.krimp[d] = info.banen[d] > 3 ? Math.max(0.42, 2.6 / info.banen[d]) : 1;
    for (const o of os) if (o.doet === "baan" && os[o.doel]?.doet === "baan") info.nestmaat[os[o.doel].doel] = straal(os[o.doel]) * 1.5 + straal(o) * 2.2;

    achter();
    if (beeld.achtergrond === "zee") zee(false);
    for (const o of os) {
      const q = plaats(o).baan;
      if (!q) continue;
      c.beginPath(); c.ellipse(q.x, q.y, q.rx, q.ry, q.kantel, 0, TAU);
      c.strokeStyle = rood(0.4); c.lineWidth = 1; c.stroke();
    }
    for (const o of os) if (o.plek === "weer") weer(o);
    const naam = beeld.stappen[k.nu]?.naam, groot = { berg: -3, vulkaan: -2, muur: -1, flat: -1 };
    const diep = (o) => (plaats(o).baan ? plaats(o).z : 0) + (groot[o.teken] || 0) + (o.op !== undefined ? 0.5 : 0) + (o.doet === "rijden" || o.doet === "volgen" ? 0.4 : 0);
    for (const o of [...os].filter((o) => o.plek !== "weer" && o.teken !== "zee").sort((x, y) => diep(x) - diep(y))) voorwerp(o);
    for (const o of os) { const raak = plaats(o).raak; if (raak) knal(raak.x, raak.y, e, raak.t); }
    if (beeld.achtergrond === "zee") zee(true);
    for (const o of os) if (o.plek !== "weer" && o.teken !== "zee") naamkaartje(o, os.length > 1 && o.naam === naam);
  }

  return { teken };
})();
