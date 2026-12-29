// Talking with Kimi on a paired phone, and the phone's audio page (2.66.0, phone.py). The phone is the microphone, the
// loudspeaker and the face; hearing, thinking and speaking happen on the computer (live.py).
import { Face } from "/face.js";
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }, clock = () => performance.now() / 1000;
const WORDS = { starting: "Starting…", asleep: "Resting", listening: "Listening", hearing: "Listening…", thinking: "Thinking…", speaking: "Speaking (talk to interrupt)" };
let now = null;

export function hangUp() { if (!now) return; const c = now; now = null; c.over = true; cancelAnimationFrame(c.frame); c.ws?.close(); c.stream?.getTracks().forEach((t) => t.stop()); c.ctx?.close(); c.face?.close(); c.lock?.release?.().catch(() => {}); c.box.remove(); c.done(); }

/** opts: face (its name), faceOn, chat (the open one), page (say a chat was written to), done() */
export async function talk(opts) {
  if (now) return;
  const c = now = { box: el("section", "talk"), live: new Set(), next: 0, asked: 0, said: 0, cut: 0, quiet: 0, playing: 0, texts: {}, shapes: [], done: opts.done };
  const canvas = el("canvas"), orb = el("div", "orb"), says = el("p", "says"), state = el("p", "soft", "Starting…"), row = el("p", "keys");
  const key = (text, f, cls) => { const b = el("button", cls, text); b.onclick = f; row.append(b); return b; };
  says.setAttribute("aria-live", "polite");
  c.box.append(opts.faceOn ? canvas : orb, says, state, row); document.body.append(c.box);
  const tell = (m) => { if (c.ws?.readyState === 1) c.ws.send(JSON.stringify(m)); };
  const mute = key("Mute", () => { c.muted = !c.muted; mute.textContent = c.muted ? "Unmute" : "Mute"; state.textContent = c.muted ? "Your microphone is off" : WORDS[c.phase] || ""; });
  key("Stop", () => tell({ type: "stop" })); key("End", hangUp, "main");
  const fail = (text) => { if (now === c) { hangUp(); alert(text); } };
  if (!navigator.mediaDevices?.getUserMedia) return fail("This browser gives no microphone here. Open the page with https in the phone's own browser.");
  c.ctx = new (window.AudioContext || window.webkitAudioContext)();          // in the tap itself: a phone allows sound only then
  c.ctx.resume();
  c.gain = c.ctx.createGain(); c.gain.connect(c.ctx.destination);
  try {
    c.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    await c.ctx.audioWorklet.addModule("/mic.js");
  } catch (e) { return fail(e.name === "NotAllowedError" ? "The microphone is not allowed for this page. Allow it in the browser's settings for this site." : e.message); }
  if (c.over) { c.stream.getTracks().forEach((t) => t.stop()); return; }
  const node = new AudioWorkletNode(c.ctx, "kimi-mic", { numberOfOutputs: 1 }), none = c.ctx.createGain(); none.gain.value = 0;
  c.ctx.createMediaStreamSource(c.stream).connect(node); node.connect(none); none.connect(c.ctx.destination);       // (some browsers run a node only when it leads somewhere)
  navigator.wakeLock?.request("screen").then((l) => { c.lock = l; }).catch(() => {});
  if (opts.faceOn) {
    const fit = () => { const r = canvas.getBoundingClientRect(), d = Math.min(2, devicePixelRatio || 1); canvas.width = r.width * d; canvas.height = r.height * d; };
    fit(); addEventListener("resize", fit);
    Face.open(canvas, `/faces/${opts.face}.face`).then((f) => {
      if (c.over) return f.close();
      c.face = f; f.phase = c.phase || "listening"; let last = 0;
      const loop = () => { c.frame = requestAnimationFrame(loop); const t = clock(); if (t - last > 0.03) { last = t; f.draw(t); } }; loop();
    }).catch(() => { canvas.replaceWith(orb); });
  }
  const over = () => { if (!c.live.size && c.said >= c.asked && c.asked > c.quiet) { c.quiet = c.asked; tell({ type: "silent", n: c.asked }); } };
  const heard = (n) => { if (n !== c.playing) { c.playing = n; if (c.texts[n]) says.textContent = c.texts[n]; tell({ type: "playing", n }); } };
  const piece = (data) => {
    const n = new DataView(data).getUint32(0), pcm = new Int16Array(data.slice(4)); if (n <= c.cut || !pcm.length) return;
    const buf = c.ctx.createBuffer(1, pcm.length, 24000), ch = buf.getChannelData(0); for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
    const src = c.ctx.createBufferSource(); src.buffer = buf; src.connect(c.gain); src.n = n;
    const at = Math.max(c.ctx.currentTime + 0.05, c.next), first = !c.live.size; c.next = at + buf.duration; c.live.add(src);
    src.onended = () => { c.live.delete(src); const x = c.live.values().next().value; x ? heard(x.n) : over(); };
    src.start(at); if (first) heard(n);
    const w = c.shapes.findIndex((x) => x.n === n);
    if (w >= 0) { const m = c.shapes.splice(w, 1)[0], t = clock() + at - c.ctx.currentTime + (c.ctx.outputLatency || c.ctx.baseLatency || 0); c.face?.lips(m.rows, t, m.seconds); c.face?.say(c.texts[n], t); }
  };
  const ws = c.ws = new WebSocket(`wss://${location.host}/talk`); ws.binaryType = "arraybuffer";
  node.port.onmessage = (e) => { if (ws.readyState === 1 && !c.muted) ws.send(e.data); };
  ws.onopen = () => tell({ type: "page", page: opts.chat ? "chat" : "home", id: opts.chat });
  ws.onmessage = (e) => {
    if (e.data instanceof ArrayBuffer) return piece(e.data);
    const m = JSON.parse(e.data);
    if (m.type === "phase") { c.phase = m.phase; c.box.dataset.phase = m.phase; if (c.face) c.face.phase = m.phase; if (!c.muted) state.textContent = WORDS[m.phase] || ""; if (m.phase === "asleep") hangUp(); }
    else if (m.type === "heard") says.textContent = m.text;
    else if (m.type === "ignored") says.textContent = `“${m.text}” (${m.why}; say “Kimi” first if it was for me)`;
    else if (m.type === "say") { c.asked = Math.max(c.asked, m.n); c.texts[m.n] = m.text; }
    else if (m.type === "lips") c.shapes.push(m);
    else if (m.type === "said") { c.said = Math.max(c.said, m.n); over(); }
    else if (m.type === "silence") { c.cut = Math.max(c.cut, m.n); c.quiet = Math.max(c.quiet, m.n); for (const s of c.live) { s.onended = null; try { s.stop(); } catch { /* not begun */ } } c.live.clear(); c.next = 0; c.shapes = c.shapes.filter((x) => x.n > m.n); c.face?.hush(clock()); c.gain.gain.value = 1; }
    else if (m.type === "duck" || m.type === "unduck") c.gain.gain.setTargetAtTime(m.type === "duck" ? 0.22 : 1, c.ctx.currentTime, 0.04);
    else if (m.type === "sent") opts.page?.(m.chat_id);
    else if (m.type === "play") { const a = new Audio(`/sound/${m.id}`); a.play().catch(() => {}); }
    else if (m.type === "failed") fail(m.text);
    else if (m.type === "closed") fail(m.text === "another window is listening now" ? "The conversation went on somewhere else." : m.text);
  };
  ws.onclose = () => { if (now === c) hangUp(); };
}

/** The audio page: talk, make speech, music and podcasts, write down what is said, and hear what was made. */
export async function audio(box, call, startTalk) {
  const d = await call("/audio");
  const card = (title) => { const s = el("section", "card"); s.append(el("h3", 0, title)); return s; };
  const pick = (label, options, value) => { const l = el("label", "field", label), s = el("select"); for (const [v, t] of options) { const o = el("option", 0, t); o.value = v; s.append(o); } if (value != null) s.value = value; l.append(s); return [l, s]; };
  const area = (hint, rows = 3) => { const t = el("textarea"); t.rows = rows; t.placeholder = hint; t.setAttribute("aria-label", hint); return t; };
  const go = (text, f) => { const b = el("button", "main", text); b.onclick = async () => { b.disabled = true; try { await f(); } catch (e) { alert(e.message); } b.disabled = false; }; return b; };
  const out = document.createDocumentFragment(), jobs = el("div"), list = el("div");
  const t = card("Talk with Kimi"); t.append(d.talk ? go("Start talking", startTalk) : el("p", "soft", "Set up talking on the computer first: Audio, Talk."));
  const see = el("label", "tick"), box2 = el("input"); box2.type = "checkbox"; box2.checked = localStorage.kimiFace !== "0"; box2.onchange = () => { localStorage.kimiFace = box2.checked ? "1" : "0"; }; see.append(box2, " Show Kimi's face"); t.append(see); out.append(t);
  out.append(jobs);
  const m = card("Music");
  if (d.can.music) { const w = area("Describe it: a calm piano piece, afrobeat with a warm bass…"), [l1, s1] = pick("Length", [[30, "30 seconds"], [60, "1 minute"], [120, "2 minutes"], [180, "3 minutes"]], 30), [l2, s2] = pick("Singing", [["1", "No, only the tune"], ["", "Yes, with words"]], "1"); m.append(w, l1, l2, go("Make music", async () => { await call("/audio", { kind: "music", prompt: w.value, seconds: +s1.value, instrumental: !!s2.value }); w.value = ""; await work(); })); }
  else m.append(el("p", "soft", "No music model yet. Get one on the computer: Audio, Voices & models."));
  const s = card("Read aloud");
  if (d.voices.length) { const w = area("The text to say"), [l, v] = pick("Voice", d.voices.map((x) => [x.id, x.name + (x.language ? ` (${x.language})` : "")]), d.voice); s.append(w, l, go("Make the recording", async () => { await call("/audio", { kind: "speak", text: w.value, voice: v.value }); w.value = ""; await work(); })); }
  else s.append(el("p", "soft", "No voice yet. Get one on the computer: Audio, Voices & models."));
  const p = card("Podcast");
  if (d.voices.length && d.writer) { const w = area("Paste the text the podcast is about", 4), [l1, s1] = pick("Length", [[2, "2 minutes"], [5, "5 minutes"], [10, "10 minutes"]], 5), [l2, s2] = pick("Who talks", [["conversation", "Two people"], ["narration", "One person"]], "conversation"); p.append(w, l1, l2, go("Make the podcast", async () => { await call("/audio", { kind: "podcast", text: w.value, minutes: +s1.value, style: s2.value }); w.value = ""; await work(); })); }
  else p.append(el("p", "soft", "A podcast needs a voice and a text model on the computer."));
  const h = card("Write down what is said");
  if (d.can.stt) { let rec = null; const b = el("button", "main", "Record"); b.onclick = async () => {
    if (rec) return rec.stop();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true }), parts = []; rec = new MediaRecorder(stream); b.textContent = "Stop and write it down";
      rec.ondataavailable = (e) => parts.push(e.data);
      rec.onstop = async () => { stream.getTracks().forEach((x) => x.stop()); const kind = rec.mimeType.split(";")[0] || "audio/webm"; rec = null; b.textContent = "Record"; const r = await fetch("/hear", { method: "POST", headers: { "Content-Type": kind }, body: new Blob(parts, { type: kind }) }); if (!r.ok) alert((await r.json()).error || "It could not be sent"); await work(); };
      rec.start();
    } catch (e) { rec = null; b.textContent = "Record"; alert(e.name === "NotAllowedError" ? "The microphone is not allowed for this page." : e.message); }
  }; h.append(b); } else h.append(el("p", "soft", "No model to listen with yet. Get one on the computer: Audio, Voices & models."));
  out.append(m, s, p, h, el("h2", 0, "Recordings"), list);
  const file = (r) => { const e = el("div", "card"), a = el(r.kind === "video" ? "video" : "audio"); a.controls = true; a.preload = "none"; a.playsInline = true; a.src = `/sound/${r.id}`; e.append(el("strong", 0, r.title), a); return e; };
  async function work() {
    const x = await call("/audio");
    jobs.replaceChildren(...x.jobs.map((j) => { const e = el("div", "card"); e.append(el("strong", 0, j.title)); if (j.state === "running") { e.append(el("p", "soft", j.text)); const b = el("button", 0, "Stop"); b.onclick = () => call("/audio/stop", { id: j.id }).then(work); e.append(b); } else if (j.state === "failed") e.append(el("p", "bad", j.error)); else if (j.words) e.append(el("p", "words", j.words)); return e; }));
    const key = x.recordings.map((r) => r.id).join(); if (key !== list.dataset.key && ![...list.querySelectorAll("audio,video")].some((a) => !a.paused)) { list.dataset.key = key; list.replaceChildren(...(x.recordings.length ? x.recordings.map(file) : [el("p", "soft", "Nothing yet.")])); }
    return x;
  }
  box.replaceChildren(out); await work();
  return work;
}
