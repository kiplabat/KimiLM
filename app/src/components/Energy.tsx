import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Download, FlaskConical } from "lucide-react";
import { api, TOKEN } from "../api";
import { go, useApp, useShown } from "../store";
import { Badge, Button, Field, Modal, Toggle } from "./ui";
import { BarList, Columns, fmt, Legend, OTHER, Series, SLOTS, Tile } from "./Charts";
import { TallBox } from "./Resizable";

// 2.60.0: energy, heat and environment beside the tokens (engine/kimilm/energy.py, energy_report.py). Nothing here
// is computed from tokens: where nothing was measured, it says so.

export const joules = (j?: number | null) => j == null ? "—" : Math.abs(j) < 10 ? `${j.toFixed(1)} J` : Math.abs(j) < 3600 ? `${Math.round(j)} J` : Math.abs(j) < 3.6e6 ? `${(j / 3600).toFixed(1)} Wh` : `${(j / 3.6e6).toFixed(2)} kWh`;
/** One unit for a whole axis, from its largest value. */
const axis = (top: number) => (v: number) => top < 3600 ? `${Math.round(v)} J` : top < 3.6e6 ? `${(v / 3600).toFixed(top < 36000 ? 1 : 0)} Wh` : `${(v / 3.6e6).toFixed(2)} kWh`;
const grams = (g?: number | null) => g == null ? "—" : g < 1 ? `${(g * 1000).toFixed(0)} mg` : g < 1000 ? `${g.toFixed(1)} g` : `${(g / 1000).toFixed(2)} kg`;
const pct = (v?: number | null) => v == null ? "—" : `${Math.round(v * 100)}%`;
const KIND: Record<string, string> = { chat: "Replies", images: "Pictures", sound: "Sound", video: "Videos", energy: "Energy tests", eval: "Evaluations", action: "Project actions", install: "Installing" };
const SCOPE: Record<string, string> = { package: "processor", "package+dram": "processor and memory", card: "graphics card", "package+card": "processor and graphics card", "package+dram+card": "processor, memory and graphics card", estimate: "estimate" };
const WHOLE: Record<string, string> = { plug: "smart plug", battery: "battery", psys: "the platform's meter", mixed: "several meters" };

/** Tokens against energy, a dot per call. On one line, tokens would be a fair measure of cost; each model on a line of its own, they are not. */
function Scatter({ points, colour, names, height }: { points: any[]; colour: (id: string) => string; names: any; height: number }) {
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(0);
  const [hover, setHover] = useState<any>(null);
  useLayoutEffect(() => {
    if (!box.current) return;
    const ro = new ResizeObserver((e) => setW(e[0].contentRect.width));
    ro.observe(box.current);
    return () => ro.disconnect();
  }, []);
  const pad = { l: 58, r: 12, t: 8, b: 34 }, H = height;
  const xs = points.map((p) => p.r + p.w), top = Math.max(1, ...points.map((p) => p.j)), far = Math.max(1, ...xs);
  const sx = (v: number) => pad.l + (v / far) * (W - pad.l - pad.r), sy = (v: number) => H - pad.b - (Math.max(0, v) / top) * (H - pad.t - pad.b);
  return <div className="chart" ref={box} style={{ height: H }}>
    {W > 0 && <svg width={W} height={H} role="img" aria-label="Tokens and energy of each call" onPointerLeave={() => setHover(null)}>
      {[0, .25, .5, .75, 1].map((f) => <g key={f}>
        <line x1={pad.l} x2={W - pad.r} y1={sy(top * f)} y2={sy(top * f)} className={f ? "chart-grid" : "chart-base"} />
        <text x={pad.l - 6} y={sy(top * f) + 3.5} className="chart-axis" textAnchor="end">{axis(top)(top * f)}</text>
        <text x={sx(far * f)} y={H - 18} className="chart-axis" textAnchor={f === 0 ? "start" : f === 1 ? "end" : "middle"}>{fmt.tokens(far * f)}</text></g>)}
      <text x={(W + pad.l) / 2} y={H - 3} className="chart-axis" textAnchor="middle">tokens read and written</text>
      {points.map((p, i) => <circle key={i} cx={sx(xs[i])} cy={sy(p.j)} r={hover === p ? 6 : 4} fill={colour(p.m)} fillOpacity={0.75} stroke="var(--surface)" strokeWidth={1} onPointerEnter={() => setHover(p)} />)}
    </svg>}
    {hover && <div className={`chart-tip${sx(hover.r + hover.w) > W * .6 ? " left" : ""}`} style={{ left: sx(hover.r + hover.w) }}>
      <div className="chart-tip-time">{names[hover.m] || hover.m}</div>
      <div className="chart-tip-row"><b>{joules(hover.j)}</b><span>in {hover.s} s</span></div>
      <div className="chart-tip-row"><b>{fmt.num(hover.r)}</b><span>read</span></div><div className="chart-tip-row"><b>{fmt.num(hover.w)}</b><span>written</span></div></div>}
  </div>;
}

/** What the comparison says, in words, only as far as the numbers go. */
function verdict(x: any): string[] {
  const out: string[] = [];
  if (x.tokens != null) out.push(`The number of tokens alone explains ${pct(x.tokens)} of the difference in energy between calls` +
    (x.read_and_written != null ? `; telling tokens read from tokens written, ${pct(x.read_and_written)}` : "") +
    (x.with_the_model != null ? `; knowing the model as well, ${pct(x.with_the_model)}.` : "."));
  if (x.dearest_to_cheapest != null) out.push(`A written token costs ${x.dearest_to_cheapest} times as much with the dearest model as with the cheapest.`);
  if (x.time != null && x.power_ratio != null) out.push(x.power_ratio < 1.25
    ? `The models draw nearly the same power (${Math.round((x.power_ratio - 1) * 100)}% apart)${x.dearest_to_cheapest > 1.25 ? ", so the dearer ones cost more mainly because they work longer" : ""}. Time alone explains ${pct(x.time)}.`
    : `The models draw different power (${x.power_ratio} times apart), so both watts and time matter. Time alone explains ${pct(x.time)}.`);
  if (x.models < 2) out.push("Only one model so far: measure two or more to compare them.");
  return out;
}

function TestDialog({ onClose, onStarted }: { onClose: () => void; onStarted: () => void }) {
  const { toast } = useApp();
  const [models, setModels] = useState<any[]>([]);
  const [f, setF] = useState<any>({ models: [], reads: "256, 1024", writes: "128, 512", repeats: 3 });
  const [plan, setPlan] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/bootstrap").then((b) => setModels((b.models || []).filter((m: any) => !m.online && (!m.kind || m.kind === "chat")))).catch(() => {}); }, []);
  const list = (t: string) => t.split(/[^0-9]+/).filter(Boolean).map(Number);
  const body = () => ({ models: f.models, reads: list(f.reads), writes: list(f.writes), repeats: Number(f.repeats) || 3 });
  useEffect(() => {
    if (!f.models.length) { setPlan(null); return; }
    let here = true;
    const t = setTimeout(() => api.post("/energy/test", { ...body(), plan: true }).then((p) => here && setPlan(p)).catch((e) => here && setPlan({ error: e.message })), 300);
    return () => { here = false; clearTimeout(t); };
  }, [f]);
  const start = async () => { setBusy(true); try { await api.post("/energy/test", body()); toast("The test is running: it is under Tasks", "ok"); onStarted(); onClose(); } catch (e: any) { toast(e.message, "error"); } finally { setBusy(false); } };
  return <Modal title="Energy test" onClose={onClose} footer={<><Button onClick={onClose}>Cancel</Button><Button kind="primary" busy={busy} disabled={!plan || plan.error} onClick={start}>Start</Button></>}>
    <p className="small muted">Every model reads and writes the same fixed numbers of tokens, in random order, several times, with nothing cached and the processor cooled down before each call. This is the fair way to compare models. Leave the computer alone while it runs, on mains power.</p>
    <Field label="Models"><div className="stack-xs" style={{ maxHeight: 180, overflow: "auto" }}>{models.map((m) => <label key={m.id} className="row gap-s small">
      <input type="checkbox" checked={f.models.includes(m.id)} onChange={(e) => setF({ ...f, models: e.target.checked ? [...f.models, m.id] : f.models.filter((x: string) => x !== m.id) })} />{m.name}</label>)}</div></Field>
    <Field label="Tokens to read"><input className="input" value={f.reads} onChange={(e) => setF({ ...f, reads: e.target.value })} /></Field>
    <Field label="Tokens to write"><input className="input" value={f.writes} onChange={(e) => setF({ ...f, writes: e.target.value })} /></Field>
    <Field label="Times each"><input className="input" type="number" min={1} max={20} value={f.repeats} onChange={(e) => setF({ ...f, repeats: e.target.value })} /></Field>
    {plan && <div className="small">{plan.error || `${plan.calls} calls${plan.seconds ? `, about ${fmt.dur(plan.seconds)}` : ""}`}</div>}
    {plan?.quick?.length > 0 && <div className="note steer">{plan.quick.map((q: any) => `${q.name} is too fast for its shortest calls to be measured: write at least ${fmt.num(q.write_at_least)} tokens`).join(". ")}.</div>}
  </Modal>;
}

export function EnergySection({ days, colourOf, dayLabel }: { days: number; colourOf: Record<string, string>; dayLabel: (iso: string) => string }) {
  const { toast } = useApp();
  const shown = useShown();
  const [d, setD] = useState<any>(null);
  const [basis, setBasis] = useState<"net" | "gross">("net");
  const [test, setTest] = useState("");
  const [ask, setAsk] = useState(false);
  const load = () => api.get(`/energy?days=${days}&basis=${basis}${test ? `&test=${encodeURIComponent(test)}` : ""}`).then(setD).catch((e) => toast(e.message, "error"));
  useEffect(() => { if (shown) load(); }, [days, basis, test, shown]);
  if (!d) return null;
  const st = d.status, T = d.totals[basis], C = d.compare, X = C.explained, H = d.heat, name = (id: string) => d.names[id] || id;
  const colour = (id: string) => colourOf[id] || OTHER;
  const ids = [...new Set(d.daily.flatMap((x: any) => Object.keys(x.models)))] as string[];
  const own = ids.filter((id) => colour(id) !== OTHER), rest = ids.filter((id) => colour(id) === OTHER);
  const series: Series[] = [...own.map((id) => ({ key: id, label: name(id), color: colour(id), values: d.daily.map((x: any) => Math.max(0, x.models[id] || 0)) })),
    ...(rest.length ? [{ key: "rest", label: "Other models", color: OTHER, values: d.daily.map((x: any) => rest.reduce((a, id) => a + Math.max(0, x.models[id] || 0), 0)) }] : []),
    ...(d.daily.some((x: any) => x.other > 0) ? [{ key: "work", label: "Work besides models", color: SLOTS[7], values: d.daily.map((x: any) => x.other) }] : [])];
  const estimated = st.now?.source === "estimate";
  const record = `/api/energy/record?days=${days}${test ? `&test=${encodeURIComponent(test)}` : ""}&token=${encodeURIComponent(TOKEN)}`;
  return <div className="mt">
    <div className="row gap-s wrap" style={{ marginBottom: 10 }}>
      <div className="stack-xs grow"><h2>Energy, heat and environment</h2>
        <div className="small muted">{st.enabled ? st.sources : "Switched off in Settings, Performance and usage"}{st.now?.watts != null ? `. Now ${st.now.watts} W${st.now.whole_watts != null ? `, whole computer ${st.now.whole_watts} W` : ""}` : ""}{st.rest ? `; at rest ${st.rest.watts} W` : ""}</div></div>
      <div className="seg"><button className={`seg-btn${basis === "net" ? " on" : ""}`} title="What the work added to the resting computer" onClick={() => setBasis("net")}>Added by the work</button>
        <button className={`seg-btn${basis === "gross" ? " on" : ""}`} title="Everything the processor and card used in that time, resting power included" onClick={() => setBasis("gross")}>With resting power</button></div>
      <Button small icon={<FlaskConical size={13} />} onClick={() => setAsk(true)}>Energy test</Button>
      <a className="btn btn-sm" href={record} download title="The computer, the method, the settings and every call"><Download size={13} /> Full record</a>
    </div>
    {d.tests.some((t: any) => t.status === "done") && <div className="filters"><select className="input" style={{ maxWidth: 420 }} value={test} onChange={(e) => setTest(e.target.value)} aria-label="Which calls">
      <option value="">All calls in this period</option>{d.tests.filter((t: any) => t.status === "done").map((t: any) => <option key={t.id} value={t.id}>{t.title}, {new Date(t.created).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</option>)}</select></div>}
    {estimated && <div className="note steer">These numbers are an estimate from the rated watts you gave. They are not used in comparisons.</div>}
    {basis === "net" && !st.rest && st.now?.watts != null && !estimated && <div className="note steer">The resting power is not known yet ({st.resting_readings} of {st.resting_needed} quiet readings). Leave the computer alone for a minute; earlier calls are filled in.</div>}
    <div className="tiles">
      <Tile label="Energy" value={joules(T?.joules)} sub={d.coverage.percent != null ? `${d.coverage.percent}% of local tokens` : ""} />
      <Tile label="Whole computer" value={joules(d.totals.whole?.joules)} sub={st.now?.whole_scope ? `by ${WHOLE[st.now.whole_scope]}` : "needs a smart plug"} />
      <Tile label="Cooling" value={T && d.env.cooling !== "open" ? joules(T.cooling_wh * 3600) : "—"} sub={d.env.cooling === "open" ? "open room: nothing added" : d.env.cooling === "aircon" ? `air conditioning, COP ${d.env.cop}` : `data centre, PUE ${d.env.pue}`} />
      <Tile label="CO₂e" value={grams(T?.grams)} sub={d.env.grams != null ? `${d.env.grams} g/kWh, ${d.env.grams_from}` : "choose your country in Settings"} />
      {T?.price != null && <Tile label="Electricity" value={`${T.price < 1 ? T.price.toFixed(3) : T.price.toFixed(2)} ${d.env.currency}`} />}
      <Tile label="Processor" value={H.temp_mean != null ? `${Math.round(H.temp_mean)} °C` : "—"} sub={H.temp_max != null ? `at most ${Math.round(H.temp_max)} °C` : ""} />
      <Tile label="Slowed down for heat" value={H.hot_percent != null ? `${H.hot_percent}%` : "—"} sub="of the time models worked" tone={H.hot_percent > 5 ? "warn" : undefined} />
      <Tile label="Room" value={st.room ? `${st.room.c.toFixed(1)} °C` : "—"} sub={st.room ? { given: "as you set it", sensor: "from a sensor", outdoors: "the weather outside" }[st.room.source as string] : "set it in Settings"} />
    </div>
    <div className="chart-grid-2">
      {series.length > 0 && <div className="card chart-card wide"><h3>Energy each day</h3><Legend items={series.map((s) => ({ label: s.label, color: s.color }))} />
        <TallBox id="usage.energy" initial={200} min={130} max={600}>{(h) => <Columns labels={d.daily.map((x: any) => dayLabel(x.day))} height={h} series={series} format={axis(Math.max(1, ...d.daily.map((_: any, i: number) => series.reduce((t, s) => t + (s.values[i] || 0), 0))))} />}</TallBox></div>}
      <div className="card chart-card wide"><h3>Are tokens a fair measure?</h3>
        <div className="small muted">{C.calls} calls compared{C.scope ? ` (${SCOPE[C.scope] || C.scope})` : ""}{Object.keys(C.left_out).length ? `. Left out: ${Object.entries(C.left_out).map(([k, v]) => `${v} ${k}`).join(", ")}` : ""}</div>
        {X ? <>{verdict(X).map((t, i) => <p key={i} style={{ margin: "4px 0" }}>{t}</p>)}
          <Legend items={C.models.map((m: any) => ({ label: m.name, color: colour(m.model_id) }))} />
          <TallBox id="usage.scatter" initial={260} min={160} max={640}>{(h) => <Scatter points={C.points} colour={colour} names={d.names} height={h} />}</TallBox></>
          : <p className="small">At least {C.needed} measured calls are needed before anything is said. An energy test makes them.</p>}
        {C.models.length > 0 && <div style={{ overflowX: "auto" }}><table className="data-table usage-table"><thead><tr><th>Model</th><th>Size</th><th>Calls</th><th>J per token written</th><th>J per token read</th><th>Power</th><th>Writes</th><th>Hottest</th></tr></thead>
          <tbody>{C.models.map((m: any) => <tr key={m.model_id}><td><span className="key-dot" style={{ background: colour(m.model_id) }} />{m.name}</td><td>{m.size_gb ? `${m.size_gb} GB` : "—"}</td><td>{m.calls}</td>
            <td>{m.j_written ?? "—"}{m.j_written_ci && <span className="muted"> ({m.j_written_ci.join(" to ")})</span>}</td><td>{m.j_read ?? "—"}{m.j_read_ci && <span className="muted"> ({m.j_read_ci.join(" to ")})</span>}</td>
            <td>{m.watts != null ? `${m.watts} W` : "—"}</td><td>{fmt.tps(m.write_tps)}</td><td>{m.temp_max != null ? `${Math.round(m.temp_max)} °C` : "—"}</td></tr>)}</tbody></table></div>}
        <div className="small muted">In brackets: the range that holds the true value 95 times in 100, from drawing the calls again. Power includes the resting power.</div></div>
      {d.kinds.length > 0 && <div className="card chart-card"><h3>Energy by kind of work</h3>
        <BarList rows={d.kinds.filter((k: any) => k[basis] != null).map((k: any) => ({ key: k.kind, label: KIND[k.kind] || k.kind, value: Math.max(0, k[basis]), sub: `${k.count} · ${joules(k.each)} each · ${fmt.dur(k.seconds)}` }))} format={joules} /></div>}
      {d.heaviest.length > 0 && <div className="card chart-card"><h3>Work that took the most</h3>
        <BarList rows={d.heaviest.map((w: any, i: number) => ({ key: String(i), label: w.title || KIND[w.kind] || w.kind, value: Math.max(0, w.joules), sub: `${fmt.dur(w.seconds)}${w.temp_max ? ` · up to ${Math.round(w.temp_max)} °C` : ""}` }))} format={joules}
          onPick={(i) => { const w = d.heaviest[Number(i)]; if (w.chat_id) go("chat", w.chat_id); }} /></div>}
      <div className="card chart-card"><h3>The room's part</h3>
        {H.resistance ? <><p>The processor warms {H.resistance} °C above the room for each watt. A room one degree warmer takes {H.watts_per_degree} W from what it can do without slowing down.</p>
          {H.sustained_watts != null && <p>At {H.room} °C it can hold about {H.sustained_watts} W before its limit of {Math.round(H.limit)} °C.</p>}
          <div className="small muted">From {H.calls} calls of a minute and a half or longer</div></>
          : <p className="small">How much heat the room allows is worked out from long calls ({H.calls} of 3 so far) once the room's temperature is known, from a sensor or set by you.</p>}</div>
    </div>
    {ask && <TestDialog onClose={() => setAsk(false)} onStarted={load} />}
  </div>;
}

/** Settings → Performance and usage */
export function EnergySettings() {
  const { toast } = useApp();
  const [s, setS] = useState<any>(null);
  const [f, setF] = useState<any>({});
  const [devices, setDevices] = useState<any[]>([]);
  const take = (r: any) => { setS(r); setF({ meter_url: r.meter_url, meter_pick: r.meter_pick, cpu_watts: r.cpu_watts ?? "", ambient: r.ambient, env: r.env }); };
  useEffect(() => { api.get("/energy/status").then(take).catch(() => {}); api.get("/devices").then((r) => setDevices(r.devices || [])).catch(() => {}); }, []);
  if (!s) return null;
  const save = async (v: any) => { try { take(await api.put("/energy/settings", v)); toast("Saved", "ok"); } catch (e: any) { toast(e.message, "error"); } };
  const a = f.ambient || {}, e = f.env || {};
  const amb = (v: any) => setF({ ...f, ambient: { ...a, ...v } }), env = (v: any) => setF({ ...f, env: { ...e, ...v } });
  return <div className="card stack-s">
    <h3>Energy and environment</h3>
    <p className="muted small">{s.sources}. {s.rest ? `This computer rests at ${s.rest.watts} W.` : ""} Online models have no energy here, because their providers do not say.</p>
    <Toggle checked={s.enabled} onChange={(v: boolean) => save({ enabled: v })} label="Measure the energy of every piece of work" />
    <Field label="Room temperature" help="Heat leaves the processor only as fast as the room allows."><select className="input" value={a.source || "none"} onChange={(x) => amb({ source: x.target.value })}>
      <option value="none">Not known</option><option value="manual">I set it</option><option value="device">A connected sensor</option><option value="place">The weather outside</option></select></Field>
    {a.source === "manual" && <Field label="Degrees Celsius"><input className="input" type="number" value={a.c ?? ""} onChange={(x) => amb({ c: x.target.value })} /></Field>}
    {a.source === "device" && <><Field label="Sensor"><input className="input" list="energy-devices" value={a.device || ""} onChange={(x) => amb({ device: x.target.value })} /><datalist id="energy-devices">{devices.map((d) => <option key={d.id} value={d.name} />)}</datalist></Field>
      <Field label="Value" help="Its name, if the sensor has several."><input className="input" value={a.channel || ""} onChange={(x) => amb({ channel: x.target.value })} /></Field></>}
    {a.source === "place" && <Field label="Place" help="Looked up every half hour with Open-Meteo. Outdoors is not your room: it is marked and not used to work out the room's part."><input className="input" value={a.place || ""} onChange={(x) => amb({ place: x.target.value })} placeholder="Nairobi" /></Field>}
    {s.room_error && <div className="error-line">{s.room_error}</div>}
    <Field label="How the room is cooled"><select className="input" value={e.cooling} onChange={(x) => env({ cooling: x.target.value })}>{Object.entries(s.cooling).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select></Field>
    {e.cooling === "aircon" && <Field label="COP" help="Heat moved for each unit of electricity, on the unit's label. Often about 3."><input className="input" type="number" step="0.1" value={e.cop} onChange={(x) => env({ cop: x.target.value })} /></Field>}
    {e.cooling === "datacentre" && <Field label="PUE" help="All the electricity of the building divided by that of its computers."><input className="input" type="number" step="0.01" value={e.pue} onChange={(x) => env({ pue: x.target.value })} /></Field>}
    <Field label="Country of the grid" help={s.grid_about}><select className="input" value={e.country} onChange={(x) => env({ country: x.target.value })}><option value="">Not chosen</option>{s.countries.map((c: any) => <option key={c.code} value={c.code}>{c.name}: {c.grams} g/kWh ({c.year})</option>)}</select></Field>
    <Field label="Your own g CO₂e per kWh" help="In place of the country's, for example with solar panels."><input className="input" type="number" value={e.g_per_kwh ?? ""} onChange={(x) => env({ g_per_kwh: x.target.value })} /></Field>
    <div className="row gap-s"><Field label="Price of a kWh"><input className="input" type="number" step="0.01" value={e.price ?? ""} onChange={(x) => env({ price: x.target.value })} /></Field><Field label="Currency"><input className="input" value={e.currency} onChange={(x) => env({ currency: x.target.value })} placeholder="KES" /></Field></div>
    <Field label="Smart plug or meter" help="An address on your network that answers with JSON (Shelly, Tasmota, Home Assistant). It sees what the chips cannot: fans, screen and power supply."><input className="input" value={f.meter_url} onChange={(x) => setF({ ...f, meter_url: x.target.value })} placeholder="http://192.168.1.40/rpc/Switch.GetStatus?id=0" /></Field>
    {f.meter_url && <Field label="Where the watts are in the answer"><input className="input" value={f.meter_pick} onChange={(x) => setF({ ...f, meter_pick: x.target.value })} placeholder="apower" /></Field>}
    {s.meter_error && <div className="error-line">{s.meter_error}</div>}
    <Field label="Rated watts of the processor" help="Only used where nothing can be measured. The result is marked as an estimate and left out of comparisons."><input className="input" type="number" value={f.cpu_watts} onChange={(x) => setF({ ...f, cpu_watts: x.target.value })} /></Field>
    <div><Button small kind="primary" onClick={() => save({ meter_url: f.meter_url, meter_pick: f.meter_pick, cpu_watts: f.cpu_watts, ambient: a, env: { country: e.country, g_per_kwh: e.g_per_kwh, cooling: e.cooling, cop: e.cop, pue: e.pue, price: e.price, currency: e.currency } })}>Save</Button></div>
  </div>;
}
