/* KimiLM apps (2.34.0): the `kimi` object every app has. An app runs in a sandboxed frame with no origin of its
   own; each call goes to the KimiLM window around it (postMessage), which checks it, asks the person where needed
   and answers. All calls return promises.

     await kimi.ready                      -> {app: {id, name, kind, version}, device: {...} | null}
     kimi.device.info()                    -> the device: what it is, its actions (and for KimiOS devices the datasheet
                                              and status)
     kimi.device.act(action, args)         -> text (any device's actions; changes ask once per app)
     kimi.device.state()                   -> KimiOS devices: {readings, outputs, mode, controller, events}
     kimi.device.history({since})          -> KimiOS devices: [{t, <sensor>: value, <output>: value}]
     kimi.device.watch(fn, ms)             -> calls fn(state) every ms (at least 500); returns stop()
     kimi.device.check(spec)               -> KimiOS devices: {valid, problems}
     kimi.device.control(spec)             -> KimiOS devices: checks, then runs a controller spec
     kimi.device.release()                 -> KimiOS devices: the device's own controller takes over
     kimi.device.event(name, args)         -> simulated KimiOS devices: make something happen
     kimi.device.install()                 -> put this version's device/ part on the device (asks)
     kimi.storage.get(key) / set(key, v)   -> the app's own store (kept across versions; v is any JSON)
     kimi.ai.ask(prompt, {schema})         -> {text} or {json}: a question to the person's model (asks once)
     kimi.media.image(prompt, {width, height, seed}) -> {url}: a picture from the person's image model (2.41.0;
                                              asks once; made in the background and kept, so the same prompt is
                                              instant the next time)
     kimi.media.music(prompt, {seconds})   -> {url}: a track from the person's music model (2.41.0; as above)
     kimi.ads.get()                        -> {text, sig, images}: the adverts manifest the games show (2.43.0;
                                              KimiLM reads it from the kimi-game repository for the app, which has
                                              no network of its own, and keeps the last one for when offline).
                                              Games made with kimi/game use it by themselves (ads.start())
     kimi.file.save(name, data, type)      -> {name}: puts a file in the person's downloads (2.67.0; asks once per app;
                                              data is text or an ArrayBuffer, up to 64 MB; stl, 3mf, obj, csv, json,
                                              txt, md, svg, png, jpg, pdf, wav, zip)
     kimi.agent.expose({about, tools}, fn) -> says what Kimi may do in this app (2.68.0): tools = [{name, about, args}]
                                              with args a JSON schema; fn(name, args) does it and returns the result
     kimi.agent.ask(text, {chat})          -> {chat}: Kimi (the person's model, with the tools above, the web and the
                                              skills) works on it in a chat of its own; pass chat to go on. It ends with
                                              the event "agent": {chat, type: "done" | "error", text}
     … fn(tool, args, chat) is told which chat asks, and the event "show": {chat} says that the person came from
       that chat to see what was made for it (2.69.0)
     kimi.agent.stop(chat) / open(chat)    -> stops it / shows the chat in KimiLM
     kimi.camera.start({source, width}, fn, ended) -> pictures (ImageBitmap) from this computer's camera ("computer")
                                              or a paired phone's ("phone"), one at a time: the next comes when fn is
                                              done (2.68.0; asks once). stop(); say(text) shows words on the phone
     kimi.notify(text)                     -> a short message in the window
     kimi.on(event, fn)                    -> "visible" (true/false: the app was shown or hidden; a hidden app
                                              gets no animation frames)
*/
(function () {
  "use strict";
  if (window.kimi) return;
  const pending = new Map();
  const listeners = {};
  let seq = 0;
  const post = (msg) => { try { window.parent.postMessage(Object.assign({ kimi: 1 }, msg), "*"); } catch (e) { /* the window went */ } };
  const call = (method, args) => new Promise((resolve, reject) => {
    const id = ++seq;
    pending.set(id, { resolve, reject });
    post({ id, method, args: args === undefined ? null : args });
  });
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent) return;
    const m = e.data || {};
    if (!m.kimi) return;
    if (m.id && pending.has(m.id)) {
      const p = pending.get(m.id);
      pending.delete(m.id);
      if (m.error) p.reject(new Error(m.error)); else p.resolve(m.result);
    } else if (m.event) {
      (listeners[m.event] || []).forEach((fn) => { try { fn(m.data); } catch (err) { console.error(err); } });
    }
  });
  // Errors are shown in the window (with a button that asks the builder to fix them)
  window.addEventListener("error", (e) => post({ method: "error", args: { message: String(e.message || e.error || "error"),
    source: String(e.filename || "").split("/").pop(), line: e.lineno || 0, column: e.colno || 0 } }));
  window.addEventListener("unhandledrejection", (e) => post({ method: "error", args: {
    message: "Unhandled: " + String((e.reason && (e.reason.message || e.reason)) || "rejection"), source: "", line: 0 } }));
  // Browser storage is not there in an app: say what to use instead, rather than failing obscurely
  ["localStorage", "sessionStorage"].forEach((name) => {
    try { void window[name]; } catch (err) {
      try { Object.defineProperty(window, name, { configurable: true, get() { throw new Error(name + " is not available in KimiLM apps: use kimi.storage.get/set"); } }); } catch (e2) { /* fine */ }
    }
  });

  // A hidden app (another screen is in front) gets no animation frames until it is shown again, so a game left
  // open does not keep drawing; games that time their frames carry on where they were
  let visible = true, frames = 0;
  const held = [];
  const raf = window.requestAnimationFrame.bind(window);
  const counted = (cb) => (t) => { frames++; cb(t); };
  window.requestAnimationFrame = (cb) => { if (visible) return raf(counted(cb)); held.push(cb); return 0; };
  listeners.visible = [(v) => { visible = v !== false; if (visible) held.splice(0).forEach((cb) => raf(counted(cb))); }];

  // 2.63.0: "Kimi, go left": the user's words as keys, one after another (KimiLM's window sends them, nobody else can)
  const NAMES = { Space: " ", Enter: "Enter", Escape: "Escape" };
  listeners.keys = [(codes) => {
    const to = () => document.activeElement && document.activeElement !== document.documentElement ? document.activeElement : document.body;
    const send = (code, type) => to().dispatchEvent(new KeyboardEvent(type, { code, bubbles: true, cancelable: true,
      key: NAMES[code] || (code.startsWith("Key") ? code[3].toLowerCase() : code.startsWith("Digit") ? code[5] : code) }));
    (Array.isArray(codes) ? codes : []).slice(0, 12).forEach((code, i) => {
      setTimeout(() => send(code, "keydown"), i * 260);
      setTimeout(() => send(code, "keyup"), i * 260 + 200);
    });
  }];

  // 2.35.0: tried before the person sees it (a preview): press a few keys, click the middle of the biggest canvas
  // (or the first button), and say what happened. Only the preview page sends this; it answers every call itself.
  listeners.preview = [() => {
    const canvases = Array.from(document.querySelectorAll("canvas"));
    const big = canvases.sort((x, y) => y.width * y.height - x.width * x.height)[0];
    const look = () => (document.body ? document.body.innerText : "").slice(0, 2000);
    const sample = () => {
      try {
        if (!big) return "";
        const g = big.getContext("2d");
        if (!g) return "";
        const d = g.getImageData(0, 0, big.width, big.height).data;
        let h = 0;
        for (let i = 0; i < d.length; i += 4093) h = (h * 31 + d[i] + d[i + 1] * 3 + d[i + 2] * 7) | 0;
        return String(h);
      } catch (e) { return ""; }
    };
    const before = { frames, text: look(), pixels: sample() };
    const target = () => document.activeElement && document.activeElement !== document.documentElement ? document.activeElement : document.body;
    const key = (k, code, type) => target().dispatchEvent(new KeyboardEvent(type, { key: k, code, bubbles: true, cancelable: true }));
    const keys = [["Enter", "Enter"], [" ", "Space"], ["ArrowUp", "ArrowUp"], ["ArrowLeft", "ArrowLeft"], ["w", "KeyW"]];
    keys.forEach(([k, c]) => key(k, c, "keydown"));
    const el = big || document.querySelector("button") || document.body;
    const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const at = document.elementFromPoint(x, y) || el;
    const opts = { bubbles: true, cancelable: true, clientX: x, clientY: y, pointerId: 1, pointerType: "mouse", isPrimary: true };
    ["pointerdown", "mousedown", "pointerup", "mouseup", "click"].forEach((t) =>
      at.dispatchEvent(t.startsWith("pointer") ? new PointerEvent(t, opts) : new MouseEvent(t, opts)));
    setTimeout(() => keys.forEach(([k, c]) => key(k, c, "keyup")), 400);
    setTimeout(() => {
      const text = look();
      post({ method: "preview.report", args: {
        frames: before.frames, frames_after: frames,
        canvases: canvases.map((c) => [c.width, c.height, c.getContext("webgl2") || c.getContext("webgl") ? "webgl" : "2d"]),
        text: text.slice(0, 300), text_length: text.trim().length,
        buttons: document.querySelectorAll("button").length, inputs: document.querySelectorAll("input, select, textarea").length,
        changed: text !== before.text || (before.pixels !== "" && sample() !== before.pixels),
        // 2.41.0: a game made with kimi/game says what it knows (entities that moved, collisions, frame time)
        engine: (() => { try { const k = window.__kimiGame; if (!k) return null; const r = k.report();
          return { version: k.version, state: r.state, fps: r.fps, frameMs: r.frameMs, entities: r.entities, tags: r.tags,
                   player: r.player, collisionsPerSec: r.collisionsPerSec, warnings: r.warnings, errors: r.errors }; } catch (e) { return null; } })(),
      } });
    }, 1800);
  }];

  // 2.68.0: what Kimi may do here, and the camera's pictures
  let offered = null, look = null, ended = null;
  listeners.call = [async (m) => {
    let out;
    try { if (!offered) throw new Error("This app offers nothing"); out = { result: await offered(String(m.tool), m.args || {}, m.chat || null) }; }
    catch (err) { out = { error: String((err && err.message) || err) }; }
    try { post(Object.assign({ method: "agent.answer" }, { args: Object.assign({ call: m.call }, out) })); }
    catch (err) { post({ method: "agent.answer", args: { call: m.call, error: "The result could not be sent" } }); }
  }];
  listeners.camera = [async (m) => {
    if (m && m.ended !== undefined) { const f = ended; look = ended = null; if (f) f(m.ended); return; }
    if (!look) { if (m && m.close) m.close(); return; }
    try { await look(m); } catch (err) { console.warn(err); }
    post({ method: "camera.next" });
  }];

  const kimi = {
    ready: null,
    app: null,
    device: {
      info: () => call("device.info"),
      act: (action, args) => call("device.act", { action: String(action), args: args || {} }),
      state: () => call("device.state"),
      history: (opts) => call("device.history", opts || {}),
      check: (spec) => call("device.check", { spec }),
      control: (spec) => call("device.control", { spec }),
      release: () => call("device.release"),
      event: (name, args) => call("device.event", { name: String(name), args: args || {} }),
      install: () => call("device.install"),
      watch(fn, ms) {
        let stopped = false, timer = null;
        const every = Math.max(500, Number(ms) || 2000);
        const tick = async () => {
          if (stopped) return;
          try { fn(await kimi.device.state()); } catch (err) { console.warn(err); }
          if (!stopped) timer = setTimeout(tick, every);
        };
        tick();
        return () => { stopped = true; clearTimeout(timer); };
      },
    },
    storage: {
      get: (key) => call("storage.get", { key: String(key) }),
      set: (key, value) => call("storage.set", { key: String(key), value: value === undefined ? null : value }),
      all: () => call("storage.all"),
    },
    media: {
      image: (prompt, opts) => call("media.image", { prompt: String(prompt), width: (opts && opts.width) || 768, height: (opts && opts.height) || 768, seed: opts && opts.seed }),
      music: (prompt, opts) => call("media.music", { prompt: String(prompt), seconds: (opts && opts.seconds) || 60 }),
    },
    ads: { get: () => call("ads.get") },
    file: { save: (name, data, type) => call("file.save", { name: String(name), data, type: String(type || "") }) },
    ai: { ask: (prompt, opts) => call("ai.ask", { prompt: String(prompt), schema: (opts && opts.schema) || null, max_tokens: (opts && opts.max_tokens) || 400 }) },
    agent: {
      expose: (offer, fn) => { offered = fn; return call("agent.expose", { about: String((offer && offer.about) || ""), tools: (offer && offer.tools) || [] }); },
      ask: (text, opts) => call("agent.ask", { prompt: String(text), chat: (opts && opts.chat) || null }),
      stop: (chat) => call("agent.stop", { chat }),
      open: (chat) => call("agent.open", { chat }),
    },
    camera: {
      start: (opts, fn, done) => { look = fn; ended = done || null; return call("camera.start", { source: (opts && opts.source) === "phone" ? "phone" : "computer", width: Math.min(1920, Math.max(160, Number(opts && opts.width) || 960)) }).catch((e) => { look = ended = null; throw e; }); },
      stop: () => { look = ended = null; return call("camera.stop"); },
      say: (text) => call("camera.say", { text: String(text) }),
    },
    notify: (text) => call("notify", { text: String(text) }),
    on(event, fn) { (listeners[event] = listeners[event] || []).push(fn); },
  };
  // Say hello until the window answers (it may still be setting up when the app's first script runs)
  kimi.ready = new Promise((resolve) => {
    let done = false, tries = 0;
    const hello = () => {
      if (done || tries++ > 40) return;
      call("hello", { title: document.title || "" }).then((info) => {
        if (done) return;
        done = true; kimi.app = info.app; kimi.device.current = info.device || null; resolve(info);
      }, () => {});
      setTimeout(hello, 500);
    };
    hello();
  });
  window.kimi = kimi;
})();
