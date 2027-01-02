// Talking with Kimi (2.61.0, engine/kimilm/live.py): the microphone goes to the engine, Kimi's voice comes back, and
// both run at once, so that Kimi can be interrupted. The echo of its voice is taken out by the browser's own echo
// cancellation; what is left of it is recognised by its words in the engine.
import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import { AudioLines, Check, Download, MessageSquare, Mic, MicOff, Smile, Square, X } from "lucide-react";
import { api, fileUrl, TOKEN } from "../api";
import { go, useApp, useEvent } from "../store";
import { RecordButton } from "./Audio";
import { clock, facePicture, FaceSetup, TalkFace } from "./Face";
import { hushPreview } from "./Preview";
import { Badge, Button, Field, Progress, Toggle } from "./ui";

type Phase = "off" | "starting" | "asleep" | "listening" | "hearing" | "thinking" | "speaking";
const Ctx = createContext<any>(null);
export const useTalk = () => useContext(Ctx);
const WORDS: Record<Phase, string> = { off: "", starting: "Starting…", asleep: "Say “Hey Kimi”", listening: "Listening", hearing: "Listening…", thinking: "Thinking…", speaking: "Speaking (talk to interrupt)" };

/** Kimi's voice: pieces played one after another; the engine is told what is being heard and when it is over. */
class Player {
  ctx = new AudioContext();
  gain = this.ctx.createGain();
  live = new Set<AudioBufferSourceNode>();
  face: any = null; shapes: any[] = []; next = 0; asked = 0; said = 0; cut = 0; now = 0; quiet = 0;
  constructor(private tell: (m: any) => void, private shows: (n: number) => void) { this.gain.connect(this.ctx.destination); }
  piece(data: ArrayBuffer) {
    const n = new DataView(data).getUint32(0), pcm = new Int16Array(data.slice(4));
    if (n <= this.cut || !pcm.length) return;
    if (this.ctx.state === "suspended") this.ctx.resume();
    const buf = this.ctx.createBuffer(1, pcm.length, 24000), ch = buf.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
    const src = this.ctx.createBufferSource();
    src.buffer = buf; src.connect(this.gain);
    const at = Math.max(this.ctx.currentTime + 0.02, this.next);
    this.next = at + buf.duration;
    const order = [...this.live];
    this.live.add(src);
    (src as any).n = n;
    src.onended = () => { this.live.delete(src); const first: any = this.live.values().next().value; if (first) this.playing(first.n); else this.over(); };
    src.start(at);
    const w = this.shapes.findIndex((x) => x.n === n);          // 2.66.0: the lips of this piece begin when it is heard
    if (w >= 0) { const m = this.shapes.splice(w, 1)[0]; const t = clock() + at - this.ctx.currentTime + (this.ctx.outputLatency || this.ctx.baseLatency || 0); this.lined.push({ ...m, t }); this.show(this.lined.at(-1)); this.lined = this.lined.slice(-6); }
    if (!order.length) this.playing(n);
  }
  lined: any[] = [];
  show(m: any) { this.face?.lips(m.rows, m.t, m.seconds); if (m.text) this.face?.say(m.text, m.t); }
  look(face: any) { this.face = face; if (face) for (const m of this.lined) if (m.t + m.seconds > clock()) this.show(m); }
  playing(n: number) { if (n !== this.now) { this.now = n; this.shows(n); this.tell({ type: "playing", n }); } }
  over() { if (!this.live.size && this.said >= this.asked && this.asked > this.quiet) { this.quiet = this.asked; this.tell({ type: "silent", n: this.asked }); } }
  silence(n: number) { this.cut = Math.max(this.cut, n); this.quiet = Math.max(this.quiet, n); for (const s of this.live) { s.onended = null; try { s.stop(); } catch { /* not begun */ } } this.live.clear(); this.face?.hush(clock()); this.shapes = this.shapes.filter((x) => x.n > n); this.lined = []; this.next = 0; this.volume(1); }
  volume(v: number) { this.gain.gain.setTargetAtTime(v, this.ctx.currentTime, 0.04); }
  tone(up: boolean) {
    const t = this.ctx.currentTime;
    (up ? [620, 930] : [700, 470]).forEach((f, i) => {
      const o = this.ctx.createOscillator(), g = this.ctx.createGain();
      o.frequency.value = f; g.gain.setValueAtTime(0.0001, t + i * 0.08); g.gain.exponentialRampToValueAtTime(0.07, t + i * 0.08 + 0.015); g.gain.exponentialRampToValueAtTime(0.0001, t + i * 0.08 + 0.13);
      o.connect(g); g.connect(this.ctx.destination); o.start(t + i * 0.08); o.stop(t + i * 0.08 + 0.15);
    });
  }
  close() { this.silence(this.asked); this.ctx.close(); }
}

export function TalkProvider({ children }: { children: React.ReactNode }) {
  const { boot, route, toast, refreshBoot } = useApp();
  const wake = !!boot?.settings?.voice_wake;
  const [phase, setPhase] = useState<Phase>("off");
  const [heard, setHeard] = useState("");
  const [says, setSays] = useState("");
  const [chat, setChat] = useState("");
  const [muted, setMuted] = useState(false);
  const [aside, setAside] = useState<any>(null);      // 2.63.0: heard, and not taken as said to Kimi
  const [status, setStatus] = useState<any>(null);
  const conn = useRef<any>(null), face = useRef<any>(null);
  const bindFace = (f: any) => { face.current = f; conn.current?.player?.look(f); };
  const want = useRef(false), tries = useRef(0), again = useRef<any>(null), wakeRef = useRef(wake), routeRef = useRef(route);
  wakeRef.current = wake; routeRef.current = route;
  const load = () => api.get("/voice").then((r) => { setStatus(r); return r; }).catch(() => null);

  const end = () => {
    want.current = false;
    clearTimeout(again.current);
    const c = conn.current;
    conn.current = null;
    if (c) { c.ws?.close(); c.stream?.getTracks().forEach((t: any) => t.stop()); c.mic?.close(); c.player?.close(); }
    setPhase("off"); setHeard(""); setSays(""); setMuted(false); setLarge(false);
  };
  const start = async (awake: boolean) => {
    if (conn.current) return;
    const c: any = conn.current = {};
    want.current = true;
    setPhase("starting");
    try {
      c.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
      c.mic = new AudioContext({ sampleRate: 16000 });
      await c.mic.audioWorklet.addModule("./mic.js");
      if (conn.current !== c) { c.stream.getTracks().forEach((t: any) => t.stop()); c.mic.close(); return; }      // ended meanwhile
      const node = new AudioWorkletNode(c.mic, "kimi-mic", { numberOfOutputs: 0 });
      c.mic.createMediaStreamSource(c.stream).connect(node);
      const ws = c.ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/voice/live?token=${encodeURIComponent(TOKEN)}&awake=${awake ? 1 : 0}`);
      ws.binaryType = "arraybuffer";
      const tell = (m: any) => { if (ws.readyState === 1) ws.send(JSON.stringify(m)); };
      c.tell = tell;
      const player = c.player = new Player(tell, (n) => { if (c.texts[n]) setSays(c.texts[n]); });
      c.texts = {}; player.look(face.current);
      node.port.onmessage = (e) => { if (ws.readyState === 1 && !c.muted) ws.send(e.data); };
      c.stream.getAudioTracks()[0].onended = () => { if (conn.current === c) { toast("The microphone was taken away", "error"); end(); } };
      ws.onopen = () => { tries.current = 0; const r = routeRef.current; tell({ type: "page", page: r.page, id: r.id }); };
      ws.onmessage = (e) => {
        if (e.data instanceof ArrayBuffer) return player.piece(e.data);
        const m = JSON.parse(e.data);
        switch (m.type) {
          case "phase":
            setPhase(m.phase);
            if (m.phase === "hearing") { setHeard(""); setAside(null); }
            if (m.phase === "asleep") { setHeard(""); setSays(""); setLarge(false); if (!wakeRef.current) end(); }
            break;
          case "woke": player.tone(true); setHeard(""); setSays(""); break;
          case "heard": setHeard(m.text); break;
          case "ignored": setHeard(""); setAside(m); break;
          case "say": player.asked = Math.max(player.asked, m.n); c.texts[m.n] = m.text; break;
          case "lips": player.shapes.push({ ...m, text: c.texts[m.n] }); break;
          case "said": player.said = Math.max(player.said, m.n); player.over(); break;
          case "silence": player.silence(m.n); break;
          case "duck": player.volume(0.22); break;
          case "unduck": player.volume(1); break;
          case "sent": setChat(m.chat_id); break;
          case "closed": want.current = false; break;
          case "failed": want.current = false; toast(m.text, "error"); break;
        }
      };
      ws.onclose = () => {
        if (conn.current !== c) return;
        const back = want.current && wakeRef.current && tries.current < 20;
        end();
        if (back) { tries.current += 1; again.current = setTimeout(() => start(false), Math.min(30000, 2000 * tries.current)); }
      };
    } catch (err: any) {
      if (conn.current === c) end();
      toast(err.name === "NotAllowedError" ? "The microphone is not allowed for this app" : err.name === "NotFoundError" ? "No microphone was found" : err.message, "error");
    }
  };
  useEffect(() => { load(); return end; }, []);
  useEffect(() => {                                   // "Hey Kimi" switched on or off, or just set up
    if (wake && status?.ready && phase === "off" && !conn.current) start(false);
    if (!wake && phase === "asleep") end();
  }, [wake, status?.ready]);
  useEffect(() => { conn.current?.tell?.({ type: "page", page: route.page, id: route.id }); }, [route.page, route.id]);
  useEvent((e) => {
    if (e.kind === "open_page") go(e.page, e.id);
    if (e.kind === "play_audio") {                     // 2.65.0: a remix is heard at once; "pause" and "play" reach it as well
      document.querySelector("audio[data-kimi]")?.remove();
      const a = document.createElement("audio");
      a.src = fileUrl(e.path); a.dataset.kimi = "1"; a.hidden = true; a.onended = () => a.remove();
      document.body.append(a); a.play().catch(() => {});
    }
    if (e.kind === "media_control") {                  // 2.63.0: "pause the music": what plays in this window too
      const all = [...document.querySelectorAll<HTMLMediaElement>("audio, video")];
      if (e.action === "pause") all.filter((m) => !m.paused).forEach((m) => { m.dataset.kimiPaused = "1"; m.pause(); });
      if (e.action === "play") all.filter((m) => m.dataset.kimiPaused).forEach((m) => { delete m.dataset.kimiPaused; m.play().catch(() => {}); });
    }
    if (e.kind === "voice_free" && wakeRef.current && !conn.current) start(false);       // the phone hung up (2.66.0)
    if (e.kind === "sound_changed" || e.kind === "settings_changed" || e.kind === "models_changed") load();
  });
  const talk = async () => {
    if (!(status || await load())?.ready) {              // (pressed before the first answer came: it is waited for)
     sessionStorage.setItem("kimilm-sound-tab", "talk"); go("sound"); return; }
    if (phase === "off") start(true); else if (phase === "asleep") conn.current?.tell?.({ type: "wake" });
  };
  // 2.73.0: a button of its own. The face used to be off, and the only way to it was a small smiley in the bar
  const [large, setLarge] = useState(false);
  const faceToFace = async () => {
    hushPreview();
    setLarge(true);
    if (!boot?.settings?.voice_face) await api.put("/settings", { voice_face: true }).then(refreshBoot).catch(() => {});
    talk();
  };
  const quit = () => { if (wake) conn.current?.tell?.({ type: "stop" }), conn.current?.tell?.({ type: "sleep" }); else end(); };
  const mute = () => { const c = conn.current; if (c) { c.muted = !c.muted; setMuted(c.muted); } };
  const stop = () => conn.current?.tell?.({ type: "stop" });
  return <Ctx.Provider value={{ bindFace, face: status?.face || "w01", faceOn: !!boot?.settings?.voice_face, phase, aside, heard, says, chat, muted, status, wake, talk, quit, mute, stop, load, large, setLarge, faceToFace }}>{children}</Ctx.Provider>;
}

export function TalkButton() {
  const t = useTalk();
  const active = !["off", "asleep"].includes(t.phase);
  return <button className={`talk-button${active ? " on" : ""}`} onClick={active ? t.quit : t.talk}
    title={active ? "End the conversation" : t.wake ? "Say “Hey Kimi”, or press here" : "Talk with Kimi"}>
    {active ? <span className={`orb orb-${t.phase}`} /> : <Mic size={15} />}<span className="grow">{active ? "End the conversation" : "Talk to Kimi"}</span>
    {t.phase === "asleep" && <span className="live-dot" title="The microphone is on, for “Hey Kimi” only. Nothing is kept or sent." />}</button>;
}

export function TalkBar() {
  const t = useTalk(), { route, refreshBoot } = useApp();
  if (["off", "asleep"].includes(t.phase)) return null;
  const line = t.phase === "speaking" ? t.says : t.heard || (t.aside ? "" : t.says);
  return <>{t.faceOn && <TalkFace t={t} words={WORDS[t.phase as Phase]} />}<div className="talk-bar" role="status" aria-live="polite">
    <span className={`orb orb-big orb-${t.muted ? "off" : t.phase}`} />
    <div className="grow"><div className="small muted">{t.muted ? "Your microphone is muted" : WORDS[t.phase as Phase]}</div><div className="talk-line">{line || (t.aside ? <span className="muted">“{t.aside.text}” ({t.aside.why}; say “Kimi” first if it was)</span> : "Go ahead.")}</div></div>
    {t.chat && !(route.page === "chat" && route.id === t.chat) && <button className="icon-btn" title="Open this conversation" onClick={() => go("chat", t.chat)}><MessageSquare size={16} /></button>}
    <button className="icon-btn" title={t.faceOn ? "Hide the face" : "Show Kimi's face"} aria-pressed={t.faceOn} onClick={() => api.put("/settings", { voice_face: !t.faceOn }).then(refreshBoot)}><Smile size={16} className={t.faceOn ? "accent" : ""} /></button>
    {["speaking", "thinking"].includes(t.phase) && <button className="icon-btn" title="Stop" onClick={t.stop}><Square size={15} /></button>}
    <button className={`icon-btn${t.muted ? " recording" : ""}`} title={t.muted ? "Unmute" : "Mute"} onClick={t.mute}>{t.muted ? <MicOff size={16} /> : <Mic size={16} />}</button>
    <button className="icon-btn" title="End the conversation" onClick={t.quit}><X size={16} /></button>
  </div></>;
}

const SAY = ["Turn it down a little.", "Brightness to forty percent on both screens.", "Connect my headphones.", "Let's play a game.", "Open Firefox.", "Find my thesis PDF.", "How busy is the computer, and what did I use this week?",
  "What's the weather in Nairobi?", "Search the web for solar prices in Kenya.", "Schedule a meeting with Sence tomorrow at three.", "What's on my calendar?", "Use the four billion model.", "Have an agent research solar pumps.",
  "Every weekday at eight, tell me the weather.", "Make a one-minute piece of calm piano music.", "What was that sound?", "What song is this?", "Remove the singing from Suzanna.", "Remix it into afrobeat.", "Remember my voice, my name is Labatt.", "Who is talking?", "Can you just stop?", "Goodbye."];

/** 2.63.0: on the first screen, before the box to type in */
export function TalkHero() {
  const t = useTalk();
  if (!t) return null;
  const active = !["off", "asleep"].includes(t.phase);
  return <div className="talk-home"><button className={`orb orb-hero orb-${t.phase}`} onClick={active ? t.quit : t.talk} aria-label={active ? "End the conversation" : "Talk with Kimi"}>{t.faceOn && t.status?.ready ? <img src={facePicture(t.face)} alt="" /> : <AudioLines size={26} />}</button>
    <div className="small muted">{active ? WORDS[t.phase as Phase] : t.status && !t.status.ready ? "Set up talking with Kimi" : t.wake ? "Say “Hey Kimi”, or press" : "Press and talk"}</div></div>;
}

/** Audio → Talk */
export function TalkSetup() {
  const t = useTalk(), { toast, refreshBoot, boot } = useApp();
  const [down, setDown] = useState<any>({});
  const [tries, setTries] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  useEvent((e) => { if (e.kind === "sound_download") setDown((d: any) => ({ ...d, [e.key]: e })); });
  const s = t.status;
  if (!s) return null;
  const set = async (v: any) => { try { await api.put("/settings", v); refreshBoot(); t.load(); } catch (e: any) { toast(e.message, "error"); } };
  const v = s.settings, models = (boot?.models || []).filter((m: any) => !m.kind || m.kind === "chat");
  const loading = s.missing.some((m: any) => ["starting", "downloading", "unpacking"].includes((down[m.key] || m.download)?.state));
  const learn = async (file: any) => { setBusy(true); try { const r = await api.post("/voice/learn", { audio: file.path }); setTries((x) => [...x, r].slice(-6)); t.load(); } catch (e: any) { toast(e.message, "error"); } finally { setBusy(false); } };
  return <div className="stack">
    <div className="card talk-hero">
      <button className={`orb orb-hero orb-${t.phase}`} onClick={s.ready ? (["off", "asleep"].includes(t.phase) ? t.talk : t.quit) : undefined} aria-label="Talk with Kimi"><AudioLines size={30} /></button>
      <div className="grow stack-s"><h2>{["off", "asleep"].includes(t.phase) ? "Talk with Kimi" : WORDS[t.phase as Phase]}</h2>
        <p className="muted">Press the circle and speak, or switch on “Hey Kimi”. Interrupt whenever you like. What you say goes into the chat you have open, or into a new conversation, and Kimi can do everything it does when you type.</p>
        {!s.library && <div className="note bad">The speech library is missing from the engine.</div>}
        {s.missing.length > 0 && s.library && <div className="note steer stack-s">
          <div>{s.ready ? "One part is still missing" : "Kimi needs to be able to hear and speak first"}: {s.missing.map((m: any) => `${m.name} (${m.mb} MB)`).join(", ")}. After that no internet is needed for hearing and speaking.</div>
          {s.missing.map((m: any) => { const d = down[m.key] || m.download; return d && ["starting", "downloading", "unpacking"].includes(d.state) ? <div key={m.key} className="row gap-s small"><span>{m.name}</span><Progress value={d.done} total={d.total || 1} /></div> : d?.state === "failed" ? <div key={m.key} className="small bad">{m.name}: {d.error}</div> : null; })}
          <div><Button small kind="primary" icon={<Download size={13} />} busy={loading} onClick={() => api.post("/voice/setup").then(t.load).catch((e) => toast(e.message, "error"))}>Get ready</Button></div></div>}
        {s.ready && !s.has_model && <div className="note steer">Kimi can hear and speak. For answers it needs a language model: <a onClick={() => go("models")}>open Models</a>.</div>}</div>
    </div>
    <div className="chart-grid-2">
      <FaceSetup t={t} />
      <div className="card stack-s"><h3>“Hey Kimi”</h3>
        <Toggle checked={v.voice_wake} disabled={!s.wake_ready} onChange={(x: boolean) => set({ voice_wake: x })} label="Wake up when I say “Hey Kimi”" />
        <p className="small muted">While this is on, the microphone stays open as long as KimiLM runs, also in the tray. Everything is heard on this computer; nothing is recorded or sent. It needs about 260 MB of memory.</p>
        <div className="field-label">Teach it your voice</div>
        <p className="small muted">Say “Hey Kimi” three or four times, one recording each. If your way of saying it is written differently, it is remembered.</p>
        <div className="row gap-s wrap"><RecordButton label={busy ? "Listening to it…" : "Record “Hey Kimi”"} onFile={learn} />{v.voice_spellings.length > 0 && <Button small kind="ghost" onClick={() => { set({ voice_spellings: [] }); setTries([]); }}>Forget what it learned</Button>}</div>
        {tries.map((r, i) => <div key={i} className="small row gap-s">{r.known || r.added ? <Check size={13} className="ok" /> : <X size={13} className="bad" />}<span>heard “{r.heard || "nothing"}”</span>
          {r.known ? <Badge kind="ok">recognised</Badge> : r.added ? <Badge kind="accent">learned</Badge> : <Badge kind="warn">{r.too_long ? "too many words: say only “Hey Kimi”" : "try again, closer"}</Badge>}</div>)}
        {v.voice_spellings.length > 0 && <div className="small muted">It also wakes to: {v.voice_spellings.map((x: string) => `“${x}”`).join(", ")}</div>}</div>
      <div className="card stack-s"><h3>The conversation</h3>
        <Toggle checked={v.voice_interrupt} onChange={(x: boolean) => set({ voice_interrupt: x })} label="I can interrupt Kimi by talking" />
        <Toggle checked={v.voice_waiting} onChange={(x: boolean) => set({ voice_waiting: x })} label="Kimi says something while a model loads or works" />
        <Toggle checked={v.voice_announce} onChange={(x: boolean) => set({ voice_announce: x })} label="Kimi tells me when a task is finished" />
        <Field label="Keep listening after an answer (seconds)"><input className="input narrow" type="number" min={3} max={120} value={v.voice_follow_seconds} onChange={(e) => set({ voice_follow_seconds: Math.max(3, Number(e.target.value) || 12) })} /></Field>
        <Field label="Speaking speed"><input className="input narrow" type="number" min={0.6} max={1.8} step={0.05} value={v.voice_speed} onChange={(e) => set({ voice_speed: Number(e.target.value) || 1 })} /></Field>
        <Field label="Model for conversations" help="A small, quick model makes a better conversation than a large, slow one. A chat you have open keeps its own model."><select className="input" value={v.voice_model} onChange={(e) => set({ voice_model: e.target.value })}>
          <option value="">Kimi chooses one that answers quickly here{s.model && !v.voice_model ? ` (${s.model})` : ""}</option>{models.map((m: any) => <option key={m.id} value={m.id}>{m.name}</option>)}</select></Field>
        <Field label="Language I speak" help="English uses the quick ear. Other languages use Whisper (Voices & models), which is slower; Kimi's local voices read English and Chinese."><select className="input" value={v.voice_language} onChange={(e) => set({ voice_language: e.target.value })}>
          {[["en", "English"], ["fr", "French"], ["es", "Spanish"], ["de", "German"], ["pt", "Portuguese"], ["it", "Italian"], ["ar", "Arabic"], ["hi", "Hindi"], ["zh", "Chinese"], ["ja", "Japanese"], ["sw", "Swahili"]].map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Field>
        <div className="small muted">Voice: {s.voice ? s.voice.name : "none yet"}. Choose another above.</div></div>
      <div className="card stack-s"><h3>Is it for Kimi?</h3>
        <Toggle checked={v.voice_strict} onChange={(x: boolean) => set({ voice_strict: x })} label="Answer only what is said to Kimi, and ask when unsure" />
        <p className="small muted">After you called it, Kimi takes questions, requests and corrections. Other talk, far voices and noise are shown in the bar and are not sent. Starting with “Kimi” always works.</p>
        {s.room_ready ? <div className="small row gap-s"><Check size={13} className="ok" />It recognises room sounds: music, a television, a fan, a cough, an alarm.</div>
          : s.room && <div className="stack-s"><div className="small muted">With “{s.room.name}” ({s.room.mb} MB) it tells speech from music, a television, a fan or a cough, and can say what a sound was.</div>
            {(() => { const d = down[s.room.key] || s.room.download; return d && ["starting", "downloading", "unpacking"].includes(d.state) ? <Progress value={d.done} total={d.total || 1} />
              : <div><Button small icon={<Download size={13} />} onClick={() => api.post(`/sound/catalog/${s.room.key}/download`).then(t.load).catch((e) => toast(e.message, "error"))}>Get it</Button></div>; })()}</div>}</div>
      <div className="card stack-s"><h3>What Kimi may do</h3>
        <Toggle checked={v.voice_reads_computer} onChange={(x: boolean) => set({ voice_reads_computer: x })} label="Look at every folder of this computer when I ask by voice" />
        <p className="small muted">Looking only: changes still ask. Keys, passwords, browser data and mail stores are never read, and after reading your files it asks before it opens an address.</p>
        <Toggle checked={v.voice_confirm_physical} onChange={(x: boolean) => set({ voice_confirm_physical: x })} label="A spoken yes is enough to move a real device" />
        <p className="small muted">Off, moving a device is confirmed on the screen: any voice in the room could say yes. The limits KimiOS sets for a device hold either way.</p>
        <Toggle checked={v.voice_remember_moves} onChange={(x: boolean) => set({ voice_remember_moves: x })} label="Remember how my requests were done, to do them at once the next time" />
        {s.moves > 0 && <div className="row gap-s small"><span className="muted">{s.moves} remembered</span><Button small kind="ghost" onClick={() => set({ voice_moves: {} })}>Forget them</Button></div>}</div>
      <div className="card stack-s"><h3>Voices and songs</h3>
        {(s.more || []).map((m: any) => { const d = down[m.key] || m.download; return <div key={m.key} className="small stack-s">
          <div className="row gap-s">{m.ready && <Check size={13} className="ok" />}<b>{m.name}</b><span className="muted">{m.about}</span></div>
          {!m.ready && (d && ["starting", "downloading", "unpacking"].includes(d.state) ? <Progress value={d.done} total={d.total || 1} />
            : <div><Button small icon={<Download size={13} />} onClick={() => api.post(`/sound/catalog/${m.key}/download`).then(t.load).catch((e) => toast(e.message, "error"))}>Get it ({m.mb} MB)</Button></div>)}</div>; })}
        {s.people?.length > 0 && <div className="row gap-s wrap small"><span className="muted">Knows the voice of</span>{s.people.map((p: string) => <Badge key={p}>{p}</Badge>)}
          <Button small kind="ghost" onClick={() => set({ voice_people: {} })}>Forget them</Button></div>}
        {s.people?.length > 0 && <Toggle checked={v.voice_only_known} onChange={(x: boolean) => set({ voice_only_known: x })} label="Answer only the voices it knows" />}
        <p className="small muted">A voice is remembered when its owner says “Remember my voice, my name is …”. Ask other people first. Voices stay on this computer.</p>
        <div className="row gap-s small"><span className="muted grow">{s.music?.songs ? `Knows ${s.music.songs} of your songs by ear` : "Kimi can name your own songs when it hears them"}{s.music?.folders?.length ? ` (${s.music.folders.join(", ")})` : " (no music folder found)"}</span>
          <Button small disabled={!s.music?.folders?.length || !!s.music?.indexing} onClick={() => api.post("/music/learn").then(t.load).catch((e) => toast(e.message, "error"))}>{s.music?.indexing ? "Learning…" : s.music?.songs ? "Learn new ones" : "Learn my songs"}</Button></div>
        {s.music?.songrec && <><Toggle checked={!!s.music.online} onChange={(x: boolean) => set({ music_online: x })} label="Ask Shazam about songs I do not have" />
          <p className="small muted">Uses the SongRec program on this computer: it sends a fingerprint of the sound, not the sound, to Shazam's service.</p></>}</div>
      <div className="card stack-s wide"><h3>Things to say</h3><div className="talk-say">{SAY.map((x) => <span key={x}>“{x}”</span>)}</div>
        <p className="small muted">Volume, screens, apps, games, files, the weather, the calendar and your numbers need no model and happen at once. Kimi asks before it changes files or sends something; answer yes or no. Loudspeakers work; with headphones, interrupting works best.</p></div>
    </div>
  </div>;
}
