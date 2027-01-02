// Kimi's face (2.66.0): the living picture beside the talk, the choice of faces, and films of a face saying a recording.
// The drawing itself is engine/kimilm/faces/face.js, which the page on a paired phone uses too.
import { useEffect, useRef, useState } from "react";
import { Clapperboard, Maximize2, MicOff, Mic, Square, X } from "lucide-react";
import { Face } from "../../../engine/kimilm/faces/face.js";
import { api, TOKEN } from "../api";
import { useApp, useEvent } from "../store";
import { Button, Field, Modal, Progress, Toggle } from "./ui";
import { hushPreview, usePreview, VoicePlay } from "./Preview";

const get = (url: string) => fetch(url, { headers: { Authorization: `Bearer ${TOKEN}` } }).then((r) => { if (!r.ok) throw new Error("The face could not be read"); return r.arrayBuffer(); });
export const facePicture = (id: string) => `/api/faces/${id}.webp?token=${encodeURIComponent(TOKEN)}`;
export const clock = () => performance.now() / 1000;

/** A face that lives while it is on the screen. `bind(face)` gives it to whoever plays the sound. */
export function KimiFace({ id, phase, bind, className }: { id: string; phase: string; bind?: (f: any) => void; className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null), face = useRef<any>(null);
  const [failed, setFailed] = useState("");
  useEffect(() => {
    let over = false, frame = 0, last = 0;
    const c = canvas.current!;
    const fit = () => { const r = c.getBoundingClientRect(), d = Math.min(2, window.devicePixelRatio || 1); c.width = Math.max(2, Math.round(r.width * d)); c.height = Math.max(2, Math.round(r.height * d)); };
    const watch = new ResizeObserver(fit);
    fit(); watch.observe(c);
    Face.open(c, `/api/faces/${id}.face`, get).then((f: any) => {
      if (over) return f.close();
      face.current = f; f.phase = phase; bind?.(f);
      const loop = () => {
        frame = requestAnimationFrame(loop);
        const t = clock(), busy = f.rows.some((r: any) => r.b > t - 0.5);
        if (t - last < (busy ? 0.015 : 0.032)) return;          // sixty pictures a second in talk, thirty when it only looks
        last = t; f.draw(t);
      };
      loop();
    }).catch((e: any) => { if (!over) setFailed(e.message); });
    return () => { over = true; cancelAnimationFrame(frame); watch.disconnect(); bind?.(null); face.current?.close(); face.current = null; };
  }, [id]);
  useEffect(() => { if (face.current) face.current.phase = phase; }, [phase]);
  return failed ? <div className={`kimi-face ${className || ""}`}><img src={facePicture(id)} alt="Kimi" /></div> : <canvas ref={canvas} key={id} className={`kimi-face ${className || ""}`} role="img" aria-label="Kimi's face" />;
}

/** Beside the bar while you talk; large when you want to sit across from it. */
export function TalkFace({ t, words }: { t: any; words: string }) {
  const large = t.large, setLarge = t.setLarge;            // 2.73.0: "Face to face" on Audio → Talk opens it large at once
  useEffect(() => {
    if (!large) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && setLarge(false);
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [large]);
  const line = t.phase === "speaking" ? t.says : t.heard || t.says;
  return <div className={large ? "face-room" : "face-card"} role={large ? "dialog" : undefined} aria-label={large ? "Face to face with Kimi" : undefined}>
    <KimiFace id={t.face} phase={t.phase} bind={t.bindFace} />
    {large ? <div className="face-foot">
      <div className="face-says" aria-live="polite">{line}</div>
      <div className="small muted">{t.muted ? "Your microphone is muted" : words}</div>
      <div className="row gap-s">
        {["speaking", "thinking"].includes(t.phase) && <Button icon={<Square size={14} />} onClick={t.stop}>Stop</Button>}
        <Button icon={t.muted ? <MicOff size={14} /> : <Mic size={14} />} onClick={t.mute}>{t.muted ? "Unmute" : "Mute"}</Button>
        <Button icon={<X size={14} />} onClick={t.quit}>End the conversation</Button></div></div> : null}
    <button className="icon-btn face-size" title={large ? "Smaller" : "Face to face"} onClick={() => setLarge(!large)}>{large ? <X size={18} /> : <Maximize2 size={15} />}</button>
  </div>;
}

/** Audio → Talk: who one talks with: the voice, its face, and a few words of both before choosing (2.73.0) */
export function FaceSetup({ t }: { t: any }) {
  const { toast, refreshBoot } = useApp();
  const [s, setS] = useState<any>(null);
  const [look, setLook] = useState<any>(null);          // {face, voice}: what is being tried, not chosen yet
  const live = useRef<any>(null), playing = usePreview();
  const load = () => api.get("/faces").then(setS).catch(() => {});
  useEffect(() => { load(); return hushPreview; }, []);
  useEvent((e) => { if (e.kind === "sound_changed" || e.kind === "settings_changed") load(); });
  useEffect(() => { if (!playing) setLook(null); }, [playing]);
  if (!s) return null;
  const pick = (id: string) => api.put("/faces", { voice: s.voice.id, face: id }).then((r) => { setS(r); t.load(); }).catch((e) => toast(e.message, "error"));
  const speak = (v: any) => api.put("/sound/settings", { voice: v.id }).then(() => { load(); t.load(); }).catch((e) => toast(e.message, "error"));
  // the sample begins when the face it belongs to is there: a face just opened is given the words late, and catches up
  const mouth = new Proxy({}, { get: (_x, k) => (...a: any[]) => { const go = (n: number) => { const f = live.current; if (f) f[k as string]?.(...a); else if (n) setTimeout(() => go(n - 1), 80); }; go(12); } });
  const shown = look?.face || s.face, asleep = ["off", "asleep"].includes(t.phase);
  return <div className="card stack-s wide"><h3>Who you talk with</h3>
    <div className="face-setup">
      <div className="stack-s"><KimiFace id={shown} phase={playing && !playing.endsWith("…") ? "speaking" : "listening"} bind={(f) => { live.current = f; }} />
        {s.voice && <div className="row gap-s"><VoicePlay id="now" voice={look?.voice || s.voice.id} name={s.voice.name} mouth={mouth} /><span className="small"><b>{s.voice.name}</b></span></div>}</div>
      <div className="grow stack-s">
        <div className="row gap-m wrap">
          <Button kind="primary" icon={<Maximize2 size={14} />} disabled={!t.status?.ready || !asleep} onClick={t.faceToFace}>Talk face to face</Button>
          <Toggle checked={s.on} onChange={(x: boolean) => api.put("/settings", { voice_face: x }).then(() => { refreshBoot(); t.load(); load(); }).catch((e) => toast(e.message, "error"))} label="Show a face while we talk" /></div>
        <div className="field-label">Voices</div>
        {!s.voices.length && <p className="small muted">Get a voice first (Voices & models); every voice has a face of its own.</p>}
        <div className="voice-grid">{s.voices.map((v: any) => <div key={v.id} className={`voice-card${v.id === s.voice?.id ? " on" : ""}`}>
          <button type="button" className="voice-pick" aria-pressed={v.id === s.voice?.id} onClick={() => speak(v)} title={`Talk with ${v.name}`}>
            <img src={facePicture(v.face)} alt="" loading="lazy" /><span className="grow ellipsis"><b>{v.name}</b><br /><span className="small muted">{v.language}</span></span></button>
          <VoicePlay id={`v:${v.id}`} voice={v.id} name={v.name} mouth={mouth} before={() => setLook({ face: v.face, voice: v.id })} /></div>)}</div>
        <div className="field-label">{s.voice ? `The face of ${s.voice.name}` : "Faces"}</div>
        <div className="face-grid">{s.faces.map((f: any, i: number) => { const name = `Face ${i + 1}, a ${f.gender}`; return <div key={f.id} className="face-pick">
          <button type="button" className={f.id === s.face ? "on" : ""} disabled={!s.voice} onClick={() => pick(f.id)} aria-pressed={f.id === s.face} title={`Choose ${name}`}><img src={facePicture(f.id)} alt={name} loading="lazy" /></button>
          {s.voice && <VoicePlay id={`f:${f.id}`} voice={s.voice.id} name={`${s.voice.name} with ${name.toLowerCase()}`} mouth={mouth} before={() => setLook({ face: f.id, voice: s.voice.id })} />}</div>; })}</div>
        <p className="small muted">The play buttons let a voice or a face say a few words before you choose it. The lips are timed to each sound, and all of it is drawn on this computer. These people do not exist: they are characters of Microsoft's Rocketbox library (MIT licence).</p>
      </div></div></div>;
}

/** A film of the voice's face (two faces for a talk of two) saying a recording. Drawn picture by picture, not live. */
export function FilmButton({ item }: { item: any }) {
  const { toast } = useApp();
  const [open, setOpen] = useState(false), [shape, setShape] = useState("square"), [at, setAt] = useState<any>(null);
  const stop = useRef(false);
  useEffect(() => () => { stop.current = true; }, []);
  const two = new Set((item.params?.segments || []).map((s: any) => s.speaker)).size > 1;
  const make = async () => {
    stop.current = false; setAt({ done: 0, of: 1 });
    const faces: any[] = []; let film: any = null;
    try {
      film = await api.post("/films", { media: item.id, shape });
      const { width: W, height: H, frames, fps, speakers } = film;
      const board = document.createElement("canvas"); board.width = W; board.height = H;
      const g = board.getContext("2d", { alpha: false })!, beside = W >= H, n = speakers.length, w = beside ? Math.floor(W / n) : W, h = beside ? H : Math.floor(H / n);
      for (const [i, s] of speakers.entries()) {
        const c = document.createElement("canvas"); c.width = w; c.height = h;
        const f = await Face.open(c, `/api/faces/${s.face}.face`, get);
        f.back = [0.937, 0.906, 0.875]; f.seed = i * 17 + 1; f.lips(s.rows, 0, film.seconds);
        f.feel = s.says.map(([a, text]: any) => { f.feel = []; f.say(text, a); return f.feel[0]; });
        if (n === 2 && beside) f.toward = speakers[1 - i].talks.map(([a, b]: any) => ({ a, b, side: i ? -1 : 1 }));
        faces.push(f);
      }
      let batch: Blob[] = [];
      const send = async () => {
        const parts: BlobPart[] = [];
        for (const b of batch) { const size = new DataView(new ArrayBuffer(4)); size.setUint32(0, b.size); parts.push(size.buffer as ArrayBuffer, b); }
        batch = [];
        const r = await fetch(`/api/films/${film.id}/frames`, { method: "POST", headers: { Authorization: `Bearer ${TOKEN}`, "Content-Type": "application/octet-stream" }, body: new Blob(parts) });
        if (!r.ok) throw new Error((await r.json()).error || "The film stopped");
      };
      for (let i = 0; i < frames; i++) {
        if (stop.current) { await api.del(`/films/${film.id}`); setAt(null); return; }
        faces.forEach((f, k) => { f.draw(i / fps, true); g.drawImage(f.canvas, beside ? k * w : 0, beside ? 0 : k * h); });
        batch.push(await new Promise<Blob>((ok, no) => board.toBlob((b) => b ? ok(b) : no(new Error("This computer could not keep the picture")), "image/jpeg", 0.93)));
        if (batch.length >= 12 || i === frames - 1) { await send(); setAt({ done: i + 1, of: frames }); }
      }
      await api.post(`/films/${film.id}/end`);
      toast("The film is ready: it is in Video, Library", "ok"); setOpen(false);
    } catch (e: any) { toast(e.message, "error"); if (film) api.del(`/films/${film.id}`).catch(() => {}); }
    finally { faces.forEach((f) => f.close()); setAt(null); }
  };
  return <><Button small kind="ghost" icon={<Clapperboard size={13} />} title="A film of a face saying this" onClick={() => setOpen(true)}>Talking video</Button>
    {open && <Modal title="A talking video" onClose={() => { stop.current = true; setOpen(false); }} footer={at ? <Button kind="danger" onClick={() => { stop.current = true; }}>Stop</Button> : <Button kind="primary" onClick={make}>Make the film</Button>}>
      <p className="muted">{two ? "Two people say this recording, each with the face of their voice." : "The face that belongs to this voice says the recording."} Change faces under Audio → Talk.</p>
      <Field label="Shape"><select className="input narrow-auto" value={shape} disabled={!!at} onChange={(e) => setShape(e.target.value)}><option value="square">Square</option><option value="wide">Wide (television)</option><option value="tall">Tall (phone)</option></select></Field>
      {at && <div className="row gap-s"><Progress value={at.done} total={at.of} /><span className="small muted">{Math.round((at.done / at.of) * 100)}%</span></div>}
      <p className="small muted">Say that a film was made by a computer when you share it.</p></Modal>}</>;
}
