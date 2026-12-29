// The phone's microphone as mono 16-bit samples at 16 kHz, 1,024 at a time (2.66.0). A phone's browser may not let the
// audio run at 16 kHz, so it is brought there here, each sample the mean of the ones it stands for.
class Mic extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Int16Array(1024); this.at = 0; this.step = sampleRate / 16000; this.sum = 0; this.n = 0; this.pos = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) for (let i = 0; i < ch.length; i++) {
      this.sum += ch[i]; this.n++; this.pos++;
      while (this.pos >= this.step) {
        this.pos -= this.step;
        this.buf[this.at++] = Math.max(-1, Math.min(1, this.n ? this.sum / this.n : ch[i])) * 32767; this.sum = 0; this.n = 0;
        if (this.at === 1024) { this.port.postMessage(this.buf.buffer, [this.buf.buffer]); this.buf = new Int16Array(1024); this.at = 0; }
      }
    }
    return true;
  }
}
registerProcessor("kimi-mic", Mic);
