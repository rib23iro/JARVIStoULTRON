"use strict";
// Draait apart van de pagina: zet geluid om naar 16.000 metingen per seconde, in blokjes van 32 ms.
registerProcessor("microfoon", class extends AudioWorkletProcessor {
  constructor() {
    super();
    this.stap = sampleRate / 16000;
    this.plek = 0;
    this.som = 0;
    this.aantal = 0;
    this.blok = new Float32Array(512);
    this.vol = 0;
  }
  process([ingang]) {
    if (!ingang[0]) return true;
    for (const meting of ingang[0]) {
      this.som += meting;
      this.aantal++;
      if (++this.plek >= this.stap) {
        this.plek -= this.stap;
        this.blok[this.vol++] = this.som / this.aantal;
        this.som = this.aantal = 0;
        if (this.vol === 512) {
          this.port.postMessage(this.blok);
          this.blok = new Float32Array(512);
          this.vol = 0;
        }
      }
    }
    return true;
  }
});
