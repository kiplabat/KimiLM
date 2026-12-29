// Kimi's face (2.66.0): draws a talking person from a .face file, with WebGL 2 and nothing else, in the window and on
// a paired phone alike. The characters are made people from Microsoft's Rocketbox library (MIT), not real ones.
//
//   const f = await Face.open(canvas, "faces/amara.face"); f.lips(rows, startSecond); f.phase = "speaking"; f.draw(second)
//
// Everything that moves is worked out from the time given to draw(): the lips from the shapes the engine timed to the
// sound (lips.py), blinks, glances, breathing and nods from a fixed row of chance. The same times give the same
// pictures, which is what lets a film be made of it frame by frame, at any speed of computer.
export const SHAPES = ["Sil", "PP", "FF", "TH", "DD", "KK", "CH", "SS", "nn", "RR", "aa", "E", "I", "O", "U"];
// how far each shape is taken in ordinary talk (the characters' own shapes are as if on a stage)
const EASY = [0, 1, 0.85, 0.75, 0.75, 0.8, 0.95, 0.85, 0.85, 1.05, 0.62, 0.85, 0.95, 0.72, 1.25];
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), smooth = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };
const chance = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };

const VERT = `#version 300 es
in vec3 p; in vec3 n; in vec2 uv; uniform mat4 view; out vec3 P, N; out vec2 U;
void main(){ P=p; N=n; U=uv; gl_Position=view*vec4(p,1.); }`;
// Skin: light goes in and comes out redder a little further on (the wrap below), and shines more at a flat angle.
const FRAG = `#version 300 es
precision highp float; in vec3 P, N; in vec2 U; out vec4 o;
uniform sampler2D color, detail; uniform int kind; uniform float cut; uniform vec3 eye, back; uniform float see;
vec3 lin(vec3 c){ return pow(c, vec3(2.2)); }
void main(){
  vec4 c = texture(color, U); if (kind==2 && c.a < cut) discard;
  vec3 n = normalize(N); vec3 V = normalize(eye-P); if (kind==2 && dot(n,V)<0.) n=-n;
  float shine = .12;
  if (kind==0) {
    vec3 d = texture(detail, U).xyz; shine = d.z;
    vec3 q1=dFdx(P), q2=dFdy(P); vec2 s1=dFdx(U), s2=dFdy(U);
    vec3 T = q1*s2.y - q2*s1.y, B = -q1*s2.x + q2*s1.x; float det = s1.x*s2.y - s2.x*s1.y;
    if (abs(det) > 1e-12 && dot(T,T) > 0.) { T = normalize(T*sign(det)); B = normalize(B*sign(det)); vec2 m = (d.xy*2.-1.)*vec2(1.,-1.); n = normalize(n + (T*m.x + B*m.y)*.55); }
  }
  vec3 a = lin(c.rgb), sum = vec3(0.), sp = vec3(0.);
  vec3 L[3] = vec3[3](normalize(vec3(-.55,.55,.9)), normalize(vec3(.85,.15,.65)), normalize(vec3(.35,.6,-.9)));
  vec3 C[3] = vec3[3](vec3(1.42,1.34,1.24), vec3(.42,.46,.54), vec3(.75,.72,.7));
  for (int i=0;i<3;i++) {
    float nl = dot(n,L[i]); vec3 w = kind==0 ? vec3(.34,.16,.1) : vec3(.12);
    sum += C[i]*clamp((nl+w)/((1.+w)*(1.+w)),0.,1.);
    vec3 H = normalize(L[i]+V); float nh = max(dot(n,H),0.), f = .04+.96*pow(1.-max(dot(V,H),0.),5.);
    float g = kind==0 ? 28. : kind==2 ? 14. : 10.;
    sp += C[i]*pow(nh,g)*(g+2.)/8.*f*shine*max(nl,0.)*(kind==0?1.1:.5);
  }
  sum += mix(vec3(.2,.17,.16), vec3(.3,.32,.36), n.y*.5+.5);
  vec3 r = a*sum + sp; r = r/(1.+r*.22);                            // bright places keep their colour
  o = vec4(pow(r, vec3(1./2.2)), kind==2 ? c.a : 1.) ;
  float low = smoothstep(-27., -21., P.y); o.rgb = mix(back, o.rgb, mix(1., low, see)); o.a *= mix(low, 1., see); o.rgb *= o.a;
}`;

/** The direction each point faces, from the triangles about it. */
function lightOf(pos, T, q, nor) {
  nor.fill(0);
  for (let i = 0; i < T.length; i += 3) {
    const a = T[i] * 3, b = T[i + 1] * 3, c = T[i + 2] * 3, ux = pos[b] - pos[a], uy = pos[b + 1] - pos[a + 1], uz = pos[b + 2] - pos[a + 2], vx = pos[c] - pos[a], vy = pos[c + 1] - pos[a + 1], vz = pos[c + 2] - pos[a + 2];
    const X = uy * vz - uz * vy, Y = uz * vx - ux * vz, Z = ux * vy - uy * vx;
    for (let k = 0; k < 3; k++) { const j = q[T[i + k]] * 3; nor[j] += X; nor[j + 1] += Y; nor[j + 2] += Z; }
  }
  for (let j = 0; j < nor.length; j += 3) { const l = Math.hypot(nor[j], nor[j + 1], nor[j + 2]) || 1; nor[j] /= l; nor[j + 1] /= l; nor[j + 2] /= l; }
  for (let i = nor.length / 3 - 1; i >= 0; i--) { const j = q[i] * 3; if (j !== i * 3) { nor[i * 3] = nor[j]; nor[i * 3 + 1] = nor[j + 1]; nor[i * 3 + 2] = nor[j + 2]; } }
  return nor;
}

export class Face {
  static files = {};
  static async open(canvas, url, get) {
    const data = Face.files[url] ||= await (get ? get(url) : fetch(url).then((r) => { if (!r.ok) throw Error("The face could not be read"); return r.arrayBuffer(); }));
    const f = new Face(canvas); await f.load(data); return f;
  }
  constructor(canvas) {
    this.canvas = canvas; this.phase = "listening"; this.mood = {}; this.now = {}; this.rows = []; this.feel = []; this.back = null; this.toward = []; this.last = null; this.seed = 1;
    this.start();
    canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); this.lost = true; });
    canvas.addEventListener("webglcontextrestored", () => { this.lost = false; this.start(); this.data && this.load(this.data); });
  }
  start() {
    const gl = this.gl = this.canvas.getContext("webgl2", { alpha: true, antialias: true, premultipliedAlpha: true, preserveDrawingBuffer: true, powerPreference: "low-power" });
    if (!gl) throw Error("This computer cannot draw the face (no WebGL 2)");
    const make = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw Error(gl.getShaderInfoLog(s)); return s; };
    const p = this.prog = gl.createProgram();
    gl.attachShader(p, make(gl.VERTEX_SHADER, VERT)); gl.attachShader(p, make(gl.FRAGMENT_SHADER, FRAG)); gl.linkProgram(p); gl.useProgram(p);
    this.u = {}; for (const k of ["view", "color", "detail", "kind", "cut", "eye", "back", "see"]) this.u[k] = gl.getUniformLocation(p, k);
  }
  async load(data) {
    this.data = data;
    const size = new DataView(data).getUint32(0, true), h = this.h = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 4, size))), base = 4 + size, gl = this.gl;
    const part = (k, T) => { const [at, len] = h.at[k]; return new T(data, base + at, len / T.BYTES_PER_ELEMENT); };
    const raw = part("pos", Int16Array), n0 = h.points, w0 = part("w", Uint8Array), uv0 = part("uv", Float32Array), t0 = part("tri", Uint16Array);
    const P0 = Float32Array.from(raw, (x) => x / h.pos), key = (i) => `${raw[i * 3]},${raw[i * 3 + 1]},${raw[i * 3 + 2]}`, seen = new Map(), weld0 = new Uint16Array(n0);
    for (let i = 0; i < n0; i++) { const k = key(i); if (!seen.has(k)) seen.set(k, i); weld0[i] = seen.get(k); }      // points in one place share their light
    // Every triangle becomes four and is rounded by the light at its corners, so the outline of the head has no corners.
    const N0 = lightOf(P0, t0, weld0, new Float32Array(n0 * 3)), mid = new Map(), ends = [], tri = [];
    const between = (a, b) => { const k = a < b ? a * 65536 + b : b * 65536 + a; let m = mid.get(k); if (m === undefined) { m = n0 + ends.length; mid.set(k, m); ends.push([a, b]); } return m; };
    const parts = []; for (const [name, from, count] of h.parts) { const at = tri.length; for (let i = from; i < from + count; i += 3) { const [a, b, c] = [t0[i], t0[i + 1], t0[i + 2]], x = between(a, b), y = between(b, c), z = between(c, a); tri.push(a, x, z, x, b, y, z, y, c, x, y, z); } parts.push([name, at, tri.length - at]); }
    this.parts = parts; this.tri = Uint16Array.from(tri); const n = this.n = n0 + ends.length, uv = new Float32Array(n * 2);
    this.rest = new Float32Array(n * 3); this.rest.set(P0); this.w = new Float32Array(n); this.weld = new Uint16Array(n); this.weld.set(weld0); uv.set(uv0);
    for (let i = 0; i < n0; i++) this.w[i] = w0[i] / 255;
    const same = new Map();
    ends.forEach(([a, b], i) => {
      const m = n0 + i, A = a * 3, B = b * 3, da = [0, 1, 2].reduce((q, k) => q + (P0[B + k] - P0[A + k]) * N0[A + k], 0), db = [0, 1, 2].reduce((q, k) => q + (P0[A + k] - P0[B + k]) * N0[B + k], 0);
      for (let k = 0; k < 3; k++) this.rest[m * 3 + k] = (P0[A + k] + P0[B + k]) / 2 - (da * N0[A + k] + db * N0[B + k]) * 0.19;
      uv[m * 2] = (uv0[a * 2] + uv0[b * 2]) / 2; uv[m * 2 + 1] = (uv0[a * 2 + 1] + uv0[b * 2 + 1]) / 2; this.w[m] = (this.w[a] + this.w[b]) / 2;
      const x = weld0[a], y = weld0[b], k = x < y ? x * 65536 + y : y * 65536 + x; if (!same.has(k)) same.set(k, m); this.weld[m] = same.get(k);
    });
    this.pos = new Float32Array(n * 3); this.nor = new Float32Array(n * 3);
    const [mAt, mLen] = h.at.morph, dv = new DataView(data, base + mAt, mLen), move = new Float32Array(n0 * 3); this.morphs = {};
    for (const [name, [from, count]] of Object.entries(h.morphs)) {
      const idx = [], d = []; move.fill(0);
      for (let i = 0; i < count; i++) { const o = (from + i) * 8, j = dv.getUint16(o, true); idx.push(j); for (let k = 0; k < 3; k++) d.push(move[j * 3 + k] = dv.getInt16(o + 2 + k * 2, true) / h.morph); }
      ends.forEach(([a, b], i) => { const x = move[a * 3] + move[b * 3], y = move[a * 3 + 1] + move[b * 3 + 1], z = move[a * 3 + 2] + move[b * 3 + 2]; if (x || y || z) { idx.push(n0 + i); d.push(x / 2, y / 2, z / 2); } });
      this.morphs[name] = { idx: Uint16Array.from(idx), d: Float32Array.from(d) };
    }
    let top = 0; for (let i = 1; i < n * 3; i += 3) top = Math.max(top, this.rest[i]); this.high = Math.max(5.6, top - 16.6);      // tall hair stays in the picture
    const buf = (loc, arr, s, use) => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, arr, use); const l = gl.getAttribLocation(this.prog, loc); gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, s, gl.FLOAT, false, 0, 0); return b; };
    this.bp = buf("p", this.pos, 3, gl.DYNAMIC_DRAW); this.bn = buf("n", this.nor, 3, gl.DYNAMIC_DRAW); buf("uv", uv, 2, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, this.tri, gl.STATIC_DRAW);
    this.tex = {};
    for (const k of ["head", "detail", "body", "opacity"]) if (h.at[k]) {
      const [at, len] = h.at[k], im = await createImageBitmap(new Blob([new Uint8Array(data, base + at, len)], { type: "image/webp" }), { imageOrientation: "flipY", premultiplyAlpha: "none", colorSpaceConversion: "none" });
      const t = this.tex[k] = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, im); gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      const an = gl.getExtension("EXT_texture_filter_anisotropic"); an && gl.texParameterf(gl.TEXTURE_2D, an.TEXTURE_MAX_ANISOTROPY_EXT, 4);
      im.close();
    }
    this.ready = true;
  }
  // ---------------------------------------------------------------- what it says and how it feels
  /** rows: [[second, shape, strength]] from the engine; `at`: when that sound begins to be heard, on draw()'s clock */
  lips(rows, at = 0, length = 0) {
    const now = this.last ?? -1e9;
    this.rows = this.rows.filter((r) => r.b > now - 0.5);
    rows.forEach((r, i) => { const a = at + r[0], b = at + (rows[i + 1] ? rows[i + 1][0] : length || r[0] + 0.2); if (r[1]) this.rows.push({ a, b, s: r[1], w: r[2] }); });
  }
  hush(at = this.last ?? 0) { this.rows = this.rows.filter((r) => r.a < at).map((r) => ({ ...r, b: Math.min(r.b, at) })); this.feel = this.feel.filter((x) => x.a < at); }
  /** the feeling of a sentence, from its words */
  say(text, at = 0) { this.feel = [...this.feel.filter((x) => x.a > (this.last ?? 0) - 30), { a: at, m: moodOf(text) }]; }

  mouth(t) {
    const out = {}; let shut = 0, all = 0;
    for (const r of this.rows) {
      if (t < r.a - 0.09 || t > r.b + 0.11) continue;
      const lip = r.s === 1 || r.s === 2, len = r.b - r.a, up = lip ? 0.06 : 0.09;      // the lips are there a moment before the sound
      const v = r.w * EASY[r.s] * smooth((t - (r.a - up)) / (up + Math.min(0.02, len / 3))) * smooth((r.b + 0.04 - t) / (0.05 + Math.min(0.04, len / 2))) * (lip ? 1 : clamp(len / 0.07, 0.55, 1));
      out[r.s] = Math.max(out[r.s] || 0, v); if (lip) shut = Math.max(shut, v);
    }
    for (const s in out) { if (+s > 2) out[s] *= 1 - 0.85 * shut; all += out[s]; }
    if (all > 1.05) for (const s in out) out[s] *= 1.05 / all;
    return out;
  }
  /** every weight at a time, and where the head is */
  pose(t, dt) {
    const speaking = this.rows.some((r) => t > r.a - 0.15 && t < r.b + 0.4), thinking = this.phase === "thinking" && !speaking, hearing = ["hearing", "listening"].includes(this.phase) && !speaking;
    let feel = {}; for (const x of this.feel) if (t >= x.a - 0.1 && t < x.a + 12) feel = x.m;
    const m = { smile: 0.2, ...(speaking || t - (this.feel.at(-1)?.a ?? -99) < 4 ? feel : {}), ...this.mood }, k = dt == null ? 1 : 1 - Math.exp(-dt * 4.5);
    const side = this.toward.find((x) => t > x.a + 0.25 && t < x.b + 0.3)?.side || 0;      // the other one talks: look there
    const want = { side, smile: m.smile || 0, sad: m.sad || 0, brow: (m.brow || 0) + (hearing && this.phase === "hearing" ? 0.22 : 0), frown: (m.frown || 0) + (thinking ? 0.18 : 0), away: thinking ? 1 : 0, lean: hearing ? 1 : 0, talk: speaking ? 1 : 0 };
    for (const x in want) this.now[x] = (this.now[x] ?? want[x]) + (want[x] - (this.now[x] ?? want[x])) * k;
    const e = this.now, W = {}, add = (n, v) => { if (v > 0.002) W[n] = (W[n] || 0) + v; }, both = (n, v) => { add(n + "Left", v); add(n + "Right", v); };
    const lips = this.mouth(t); let open = 0;
    for (const s in lips) { add(SHAPES[s], lips[s]); if (+s >= 10) open = Math.max(open, lips[s]); }
    // a loud vowel lifts the brows and the head a little: the beat of the talk
    const beat = this.beat = (this.beat ?? 0) + (open - (this.beat ?? 0)) * (dt == null ? 1 : 1 - Math.exp(-dt * 7));
    both("MouthSmile", e.smile * 1.7 * (1 - 0.4 * open)); both("CheekSquint", e.smile * 0.9); both("EyeSquint", e.smile * 0.7); both("MouthFrown", e.sad * 0.8); add("BrowInnerUp", e.sad * 0.9 + e.brow * 0.9 + beat * 0.3); both("BrowOuterUp", e.brow * 0.9 + beat * 0.15); both("BrowDown", e.frown * 1.3);
    // blinks: every two to five seconds, sometimes twice
    let shut = 0; const n0 = Math.floor(t / 3.4);
    for (let n = n0 - 1; n <= n0; n++) for (const d of chance(n + this.seed) > 0.85 ? [0, 0.3] : [0]) { const x = t - (n + chance(n * 3 + this.seed) * 0.75) * 3.4 - d; if (x > 0 && x < 0.26) shut = Math.max(shut, x < 0.08 ? smooth(x / 0.08) : 1 - smooth((x - 0.1) / 0.16)); }
    // glances: small jumps about the other's eyes, a longer look aside while thinking
    const g = Math.floor(t / 1.3), gl = smooth((t / 1.3 - g) / 0.05), look = (k2) => { const f = (q) => (chance(q * k2 + this.seed) - 0.5); return f(g - 1) + (f(g) - f(g - 1)) * gl; };
    const gx = look(7) * (0.16 + e.talk * 0.1) + e.away * 0.42 + e.side * 0.55, gy = look(13) * 0.1 + e.away * 0.4;
    add("EyeLookOutLeft", gx); add("EyeLookInRight", gx); add("EyeLookInLeft", -gx); add("EyeLookOutRight", -gx); both("EyeLookUp", gy); both("EyeLookDown", -gy);
    both("EyeBlink", clamp(shut + e.smile * 0.08 + Math.max(0, -gy) * 0.2)); both("EyeWide", e.brow * 0.25);
    const slow = (a, b, c) => Math.sin(t * a + this.seed) * 0.5 + Math.sin(t * b + c) * 0.35 + Math.sin(t * (a + b) * 1.7 + c * 2) * 0.15;
    return { W, turn: [slow(0.42, 0.93, 2) * (0.022 + e.talk * 0.022) + beat * 0.035 * e.talk - e.away * 0.05 + e.sad * 0.03, slow(0.31, 0.71, 1) * (0.045 + e.talk * 0.035) + e.away * 0.13 + e.side * 0.2, slow(0.27, 0.57, 4) * (0.02 + e.talk * 0.018) + e.lean * 0.035], breath: Math.sin(t * 1.5) * 0.12 };
  }
  // ---------------------------------------------------------------- drawing
  draw(t, alone = false) {
    if (!this.ready || this.lost) return;
    const gl = this.gl, dt = alone || this.last == null ? (alone && this.last != null ? t - this.last : null) : clamp(t - this.last, 0, 0.2); this.last = t;
    const { W, turn, breath } = this.pose(t, dt), pos = this.pos, nor = this.nor, n = this.n;
    pos.set(this.rest);
    for (const k in W) { const m = this.morphs[k]; if (!m) continue; const w = Math.min(W[k], 1.5); for (let i = 0; i < m.idx.length; i++) { const j = m.idx[i] * 3; pos[j] += m.d[i * 3] * w; pos[j + 1] += m.d[i * 3 + 1] * w; pos[j + 2] += m.d[i * 3 + 2] * w; } }
    const [nx, ny, nz] = this.h.neck, [rx, ry, rz] = turn;
    for (let i = 0; i < n; i++) {
      const w = this.w[i], j = i * 3; let x = pos[j] - nx, y = pos[j + 1] - ny, z = pos[j + 2] - nz;
      if (w > 0) {
        let c = Math.cos(rx * w), s = Math.sin(rx * w), a = y * c - z * s; z = y * s + z * c; y = a;
        c = Math.cos(ry * w); s = Math.sin(ry * w); a = x * c + z * s; z = -x * s + z * c; x = a;
        c = Math.cos(rz * w); s = Math.sin(rz * w); a = x * c - y * s; y = x * s + y * c; x = a;
      }
      pos[j] = x + nx; pos[j + 1] = y + ny + breath * (1 - w * 0.5); pos[j + 2] = z + nz + breath * (1 - w) * 1.4;
    }
    lightOf(pos, this.tri, this.weld, nor);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.bp); gl.bufferSubData(gl.ARRAY_BUFFER, 0, pos); gl.bindBuffer(gl.ARRAY_BUFFER, this.bn); gl.bufferSubData(gl.ARRAY_BUFFER, 0, nor);
    const w = this.canvas.width, h = this.canvas.height, tall = Math.max(1, (w / h) < 0.8 ? 0.8 / (w / h) : 1), far = 124 * tall, up = this.high - (tall - 1) * 6, f = 1 / Math.tan(0.148), near = 20, end = 400;
    gl.viewport(0, 0, w, h); const b = this.back; gl.clearColor(...(b ? [...b, 1] : [0, 0, 0, 0])); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST);
    gl.uniformMatrix4fv(this.u.view, false, [f * h / w, 0, 0, 0, 0, f, 0, 0, 0, 0, (end + near) / (near - end), -1, 0, -up * f, -far * (end + near) / (near - end) + 2 * end * near / (near - end), far]);
    gl.uniform3f(this.u.eye, 0, up, far); gl.uniform3f(this.u.back, ...(b || [0, 0, 0])); gl.uniform1f(this.u.see, b ? 1 : 0); gl.uniform1i(this.u.color, 0); gl.uniform1i(this.u.detail, 1);
    const bind = (u, k) => { gl.activeTexture(gl.TEXTURE0 + u); gl.bindTexture(gl.TEXTURE_2D, this.tex[k]); };
    const part = (name) => this.parts.find((x) => x[0] === name), run = ([, from, count]) => gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_SHORT, from * 2);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(true); bind(1, "detail");
    if (part("body")) { bind(0, "body"); gl.uniform1i(this.u.kind, 1); run(part("body")); }
    bind(0, "head"); gl.uniform1i(this.u.kind, 0); run(part("head"));
    if (part("opacity") && this.tex.opacity) {                      // hair: its firm middle first, then its thin ends over it
      bind(0, "opacity"); gl.uniform1i(this.u.kind, 2); gl.uniform1f(this.u.cut, 0.62); run(part("opacity"));
      gl.depthMask(false); gl.uniform1f(this.u.cut, 0.02); run(part("opacity")); gl.depthMask(true);
    }
  }
  close() { this.ready = false; this.gl.getExtension("WEBGL_lose_context")?.loseContext(); }
}

/** How a sentence is said, from its words. Small on purpose: a face that overacts is worse than a quiet one. */
export function moodOf(text) {
  const s = " " + String(text || "").toLowerCase() + " ";
  if (/\b(sorry|unfortunately|failed|could ?n[o']t|can ?no?t|afraid|sad|died|lost|pain|worr(y|ied)|error|difficult|upset|hard time)\b/.test(s)) return { smile: 0, sad: 0.5, brow: 0.1 };
  if (/\b(careful|warning|danger|do not|don't|never|wrong|problem|urgent)\b/.test(s)) return { smile: 0, frown: 0.3, brow: 0.1 };
  if (/\b(great|good (morning|evening|afternoon|news|idea)|hello|hi|hey|welcome|glad|happy|love|lovely|wonderful|perfect|nice|thank|thanks|congratulations|well done|ready|funny|haha|enjoy|excellent)\b|!/.test(s)) return { smile: 0.45, brow: 0.15 };
  if (/\?\s*$/.test(s)) return { smile: 0.15, brow: 0.4 };
  return { smile: 0.2 };
}
