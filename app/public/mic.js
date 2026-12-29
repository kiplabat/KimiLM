// The microphone as mono 16-bit samples, 1,024 at a time (2.61.0, components/Talk.tsx). The audio context runs at 16 kHz.
class Mic extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Int16Array(1024); this.at = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) for (let i = 0; i < ch.length; i++) {
      this.buf[this.at++] = Math.max(-1, Math.min(1, ch[i])) * 32767;
      if (this.at === 1024) { this.port.postMessage(this.buf.buffer, [this.buf.buffer]); this.buf = new Int16Array(1024); this.at = 0; }
    }
    return true;
  }
}
registerProcessor("kimi-mic", Mic);
