import React, { useEffect, useState } from "react";
import { Copy, MessageSquarePlus, RotateCcw, Plus, Trash2, Upload, Workflow, X } from "lucide-react";
import { api, enc } from "../api";
import { go, useApp, useEvent } from "../store";
import { Badge, Button, ConfirmButton, Field, PageHeader, Spinner, Toggle } from "../components/ui";
import { SplitPane } from "../components/Resizable";
import { InlineDetail, useNarrow } from "../components/InlineDetail";
import { startAgentChat } from "./Skills";

const GROUPS = [
  ["files", "Files in the chat's folders"], ["web", "Web search & pages"], ["python", "Run Python"],
  ["browser", "A real browser: open, look, click, type, download"],
  ["browsing", "Browsing specialist's extras: how a page is served, forms, tabs, saving files, uploads"],
  ["memory", "Memory"], ["skills", "Skills"], ["automation", "Schedules & harnesses"],
  ["vision", "Look at images & videos (vision models)"], ["agents", "Start helper agents in parallel"],
  ["images", "Make and change pictures"], ["sound", "Speak, transcribe, make music"], ["video", "Build and change videos"],
  ["devices", "Attached devices"], ["apps", "Save an app or a game"],
];
const MODES: any = { chat: "Chat — no tools, fastest", agent: "Agent — tools, step by step", planner: "Planner — plan first, then steps",
  research: "Research — fixed stages: search, read, download, cited report (cannot loop)", team: "Team — splits the work between agents in parallel",
  mission: "Long-running task — a planner gives one step at a time", roundtable: "Roundtable — a discussion the app runs turn by turn" };
const names = (text: string) => text.split(",").map((x) => x.trim()).filter(Boolean);

function Editor({ h, onSaved, onCancel }: any) {
  const { toast } = useApp();
  const start = () => ({ name: h?.name || "", description: h?.description || "", type: "loop", mode: h?.mode || "agent",
    tools: h?.tools || ["files", "web", "memory", "skills"], max_steps: h?.max_steps || 10, temperature: h?.temperature ?? 0.3,
    thinking: !!h?.thinking, connectors: h?.connectors ?? true, memory: h?.memory ?? true, learn: h?.learn ?? true,
    plan_max_steps: h?.plan_max_steps || 5, tool_mode: h?.tool_mode || "native",
    ...(h?.max_searches ? { max_searches: h.max_searches } : {}), ...(h?.time_limit_minutes ? { time_limit_minutes: h.time_limit_minutes } : {}),
    ...(h?.max_reply_tokens ? { max_reply_tokens: h.max_reply_tokens } : {}), ...(h?.queries ? { queries: h.queries } : {}),
    ...(h?.pages ? { pages: h.pages } : {}), ...(h?.max_downloads !== undefined ? { max_downloads: h.max_downloads } : {}),
    // 2.46.0: the skills a harness always works by; a roundtable's length and seats
    skills: h?.skills || [], ...(h?.turns ? { turns: h.turns } : {}), ...(h?.minutes ? { minutes: h.minutes } : {}),
    ...(h?.turn_words ? { turn_words: h.turn_words } : {}), ...(h?.seats ? { seats: h.seats } : {}) });
  const [first] = useState<any>(start);
  const [s, setS] = useState<any>(first);
  const [skills, setSkills] = useState<any[]>([]);
  useEffect(() => { api.get("/skills").then((r) => setSkills((r.skills || []).filter((x: any) => x.enabled))).catch(() => {}); }, []);
  const seats: any[] = s.seats || [];
  const setSeat = (i: number, patch: any) => setS({ ...s, seats: seats.map((x, j) => (j === i ? { ...x, ...patch } : x)) });
  const num = (k: string, v: string) => { const n = { ...s }; if (v === "") { if (h) n[k] = null; else delete n[k]; } else n[k] = Number(v); setS(n); };
  const [prompt, setPrompt] = useState(h?.system_prompt || "");
  const save = async () => {
    try {
      const spec = { ...s, seats: seats.filter((x) => (x.name || "").trim().length > 1) };
      if (!spec.seats.length || s.mode !== "roundtable") delete spec.seats;
      // 2.56.0: a harness is changed where it is, shipped ones too. Only what was changed here is sent, so the
      // defaults of this form do not become settings of a harness that never had them.
      const changed: any = {};
      Object.keys({ ...first, ...spec }).forEach((k) => { if (JSON.stringify(spec[k]) !== JSON.stringify(first[k])) changed[k] = spec[k] ?? null; });
      const text = prompt === (h?.system_prompt || "") ? undefined : prompt;
      const out = h ? await api.put(`/harnesses/${enc(h.id)}/spec`, { spec: changed, prompt: text }) : await api.post("/harnesses", { spec, prompt });
      toast("Harness saved", "ok"); onSaved(out);
    } catch (e: any) { toast(e.message, "error"); }
  };
  return (
    <div className="card">
      <h3>{h ? `Edit ${h.name}` : "New harness"}</h3>
      <Field label="Name"><input className="input" value={s.name} onChange={(e) => setS({ ...s, name: e.target.value })} /></Field>
      <Field label="Description" help="Shown in the harness menu."><input className="input" value={s.description} onChange={(e) => setS({ ...s, description: e.target.value })} /></Field>
      <Field label="How it works">
        <select className="input" value={s.mode} onChange={(e) => setS({ ...s, mode: e.target.value })}>{Object.entries(MODES).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select>
      </Field>
      {s.mode === "research" && <div className="row gap-m wrap">
        <Field label="Searches"><input className="input narrow" type="number" min={1} max={8} placeholder="4" value={s.queries ?? ""} onChange={(e) => num("queries", e.target.value)} /></Field>
        <Field label="Pages to read"><input className="input narrow" type="number" min={1} max={15} placeholder="6" value={s.pages ?? ""} onChange={(e) => num("pages", e.target.value)} /></Field>
        <Field label="Files to download"><input className="input narrow" type="number" min={0} max={20} placeholder="6" value={s.max_downloads ?? ""} onChange={(e) => num("max_downloads", e.target.value)} /></Field>
      </div>}
      {s.mode === "roundtable" && <>
        <div className="row gap-m wrap">
          <Field label="Turns" help="A request that says “20 turns” or “for 2 hours” decides for that talk."><input className="input narrow" type="number" min={2} max={5000} placeholder="12" value={s.turns ?? ""} onChange={(e) => num("turns", e.target.value)} /></Field>
          <Field label="Minutes (empty = no clock)"><input className="input narrow" type="number" min={1} max={10080} value={s.minutes ?? ""} onChange={(e) => num("minutes", e.target.value)} /></Field>
          <Field label="Words a turn"><input className="input narrow" type="number" min={30} max={400} placeholder="110" value={s.turn_words ?? ""} onChange={(e) => num("turn_words", e.target.value)} /></Field>
        </div>
        <Field label="Seats" help="Who sits at the table: a name, the stance it argues from, and the skills it works by (names, with commas). With no seats, the table is set for each request.">
          {seats.map((x, i) => (
            <div key={i} className="row gap-s" style={{ marginBottom: 4 }}>
              <input className="input" style={{ width: 130 }} placeholder="Name" value={x.name || ""} onChange={(e) => setSeat(i, { name: e.target.value })} />
              <input className="input grow" placeholder="Stance" value={x.about || ""} onChange={(e) => setSeat(i, { about: e.target.value })} />
              <input className="input" style={{ width: 190 }} placeholder="Skills" value={(x.skills || []).join(", ")} onChange={(e) => setSeat(i, { skills: names(e.target.value).slice(0, 3) })} />
              <button className="icon-btn" title="Remove the seat" onClick={() => setS({ ...s, seats: seats.filter((_, j) => j !== i) })}><Trash2 size={14} /></button>
            </div>))}
          <Button small kind="ghost" icon={<Plus size={13} />} onClick={() => setS({ ...s, seats: [...seats, { name: "", about: "", skills: [] }] })}>Add a seat</Button>
        </Field>
      </>}
      {!["chat", "research", "team", "mission", "roundtable"].includes(s.mode) && <>
        <Field label="Tools">{GROUPS.map(([k, label]) => (
          <label key={k} className="check"><input type="checkbox" checked={s.tools.includes(k)} onChange={(e) => setS({ ...s, tools: e.target.checked ? [...s.tools, k] : s.tools.filter((x: string) => x !== k) })} /> {label}</label>
        ))}<Toggle checked={s.connectors} onChange={(v: boolean) => setS({ ...s, connectors: v })} label="Can use the chat's connectors" /></Field>
        <div className="row gap-m wrap">
          <Field label="Step limit"><input className="input narrow" type="number" min={1} max={60} value={s.max_steps} onChange={(e) => setS({ ...s, max_steps: Number(e.target.value) })} /></Field>
          {s.mode === "planner" && <Field label="Max plan steps"><input className="input narrow" type="number" min={1} max={12} value={s.plan_max_steps} onChange={(e) => setS({ ...s, plan_max_steps: Number(e.target.value) })} /></Field>}
          <Field label="Web searches per reply" help="Stops search loops."><input className="input narrow" type="number" min={1} max={30} placeholder="6" value={s.max_searches ?? ""} onChange={(e) => num("max_searches", e.target.value)} /></Field>
          <Field label="Time limit (min)"><input className="input narrow" type="number" min={1} placeholder="30" value={s.time_limit_minutes ?? ""} onChange={(e) => num("time_limit_minutes", e.target.value)} /></Field>
          <Field label="Tool calling" help="JSON mode helps small models that fumble native tool calls.">
            <select className="input" value={s.tool_mode} onChange={(e) => setS({ ...s, tool_mode: e.target.value })}><option value="native">Native</option><option value="json">JSON (small models)</option></select>
          </Field>
        </div>
      </>}
      <div className="row gap-m wrap">
        <Field label={`Creativity (temperature ${s.temperature})`}><input type="range" min={0} max={1.2} step={0.1} value={s.temperature} onChange={(e) => setS({ ...s, temperature: Number(e.target.value) })} /></Field>
        <Toggle checked={s.thinking} onChange={(v: boolean) => setS({ ...s, thinking: v })} label="Think before answering" />
        <Toggle checked={s.memory} onChange={(v: boolean) => setS({ ...s, memory: v })} label="Use memory" />
        <Toggle checked={s.learn} onChange={(v: boolean) => setS({ ...s, learn: v })} label="Learn from chats" />
      </div>
      {skills.length > 0 && <Field label="Skills it always works by" help="Their instructions are part of this harness from the first word: no tool is needed to load them. In a roundtable, every seat has them.">
        {skills.map((k: any) => (
          <label key={k.id} className="check" title={k.description}><input type="checkbox" checked={(s.skills || []).includes(k.name)} onChange={(e) => setS({ ...s, skills: e.target.checked ? [...(s.skills || []), k.name].slice(0, 8) : (s.skills || []).filter((x: string) => x !== k.name) })} /> {k.name}</label>
        ))}</Field>}
      <Field label="Instructions (Markdown)" help="Role, method, quality rules, output format. Short is better for local models.">
        <textarea className="input mono" rows={12} value={prompt} onChange={(e) => setPrompt(e.target.value)} />
      </Field>
      <div className="row gap-s"><Button kind="primary" disabled={!s.name} onClick={save}>Save</Button>{onCancel && <Button kind="ghost" onClick={onCancel}>Cancel</Button>}</div>
    </div>
  );
}

export default function Harnesses({ selected }: { selected?: string }) {
  const { toast, refreshBoot, boot } = useApp();
  const [list, setList] = useState<any[] | null>(null);
  const narrow = useNarrow();
  const [detail, setDetail] = useState<any>(null);
  const [mode, setMode] = useState<"view" | "edit" | "new">("view");
  const [ask, setAsk] = useState("");
  const load = () => api.get("/harnesses").then((r) => setList(r.harnesses));
  useEffect(() => { load(); }, []);
  useEvent((e) => { if (["harnesses_changed", "plugins_changed", "memory_learned"].includes(e.kind)) load(); });
  useEffect(() => {
    setMode(selected === "new" ? "new" : "view");
    if (selected && selected !== "new") api.get(`/harnesses/${enc(selected)}/detail`).then(setDetail).catch(() => setDetail(null));
    else setDetail(null);
  }, [selected, list]);
  if (!list) return <div className="page"><Spinner /></div>;
  const after = (h: any) => { load(); refreshBoot(); setMode("view"); go("harnesses", h.id); };
  // 2.32.0: beside the list on a wide window, right under the chosen row on a narrow one
  const detailView = <>
          {mode === "new" && <Editor onSaved={after} onCancel={() => go("harnesses")} />}
          {mode === "edit" && detail && <Editor h={detail} onSaved={after} onCancel={() => setMode("view")} />}
          {mode === "view" && !detail && <div className="muted pad">Choose a harness to see how it works.</div>}
          {mode === "view" && detail && (
            <div className="stack">
              <div className="card">
                <div className="row between"><h2>{detail.name}</h2><span className="row gap-s">{detail.changed && <Badge kind="accent">changed by you</Badge>}<Badge>{detail.source === "plugin" ? `plugin ${detail.plugin}` : detail.source === "made" ? "designed by a planner" : detail.source}</Badge></span></div>
                <p>{detail.description}</p>
                <div className="kv">
                  <div>Type</div><div>{detail.type === "pipeline" ? "Pipeline (fixed steps in code)" : MODES[detail.mode || "agent"]}</div>
                  {detail.type !== "pipeline" && detail.mode !== "roundtable" && <><div>Tools</div><div>{(detail.tools || []).join(", ") || "none"}{detail.connectors ? " + chat connectors" : ""}</div>
                    <div>Step limit</div><div>{detail.max_steps || "—"}</div></>}
                  {detail.mode === "roundtable" && <><div>Seats</div><div>{(detail.seats || []).map((x: any) => x.name).join(", ") || "set for each request"}</div>
                    <div>Length</div><div>{detail.turns || 12} turns{detail.minutes ? ` or ${detail.minutes} minutes` : ""}, unless the request says how long</div></>}
                  {(detail.skills || []).length > 0 && <><div>Skills</div><div>{detail.skills.join(", ")}</div></>}
                  {detail.type === "pipeline" && <><div>Needs</div><div>{(detail.needs || []).join(", ") || "—"}</div><div>Time limit</div><div>{detail.timeout_minutes || 60} minutes</div></>}
                </div>
                {detail.system_prompt && <><div className="small muted mt">Instructions</div><pre className="prompt">{detail.system_prompt}</pre></>}
                <div className="row gap-s mt">
                  {detail.source === "made" && <Button kind="primary" onClick={async () => { try { after(await api.post(`/harnesses/${enc(detail.id)}/keep`)); toast("Kept: it is one of your harnesses now", "ok"); } catch (e: any) { toast(e.message, "error"); } }}>Keep this harness</Button>}
                  {detail.editable && detail.source !== "made" && detail.type !== "pipeline" && <Button onClick={() => setMode("edit")}>Edit</Button>}
                  {detail.changed && <ConfirmButton icon={<RotateCcw size={13} />} onConfirm={async () => { try { after(await api.post(`/harnesses/${enc(detail.id)}/reset`)); toast("The shipped version is back", "ok"); } catch (e: any) { toast(e.message, "error"); } }}>Reset to the shipped version</ConfirmButton>}
                  {detail.source !== "made" && detail.type !== "pipeline" && <Button kind="ghost" icon={<Copy size={13} />} onClick={async () => { try { after(await api.post(`/harnesses/${enc(detail.id)}/copy`)); } catch (e: any) { toast(e.message, "error"); } }}>Duplicate</Button>}
                  {detail.id !== boot.settings.default_harness && detail.source !== "made" && detail.type !== "pipeline" && <Button onClick={async () => { await api.put("/settings", { default_harness: detail.id }); refreshBoot(); toast("Default harness set", "ok"); }}>Make default</Button>}
                  {["user", "made"].includes(detail.source) && <ConfirmButton icon={<Trash2 size={13} />} onConfirm={async () => { await api.del(`/harnesses/${enc(detail.id)}/delete`); go("harnesses"); load(); refreshBoot(); }}>Delete</ConfirmButton>}
                </div>
              </div>
              <div className="card">
                <h3>Lessons learned</h3>
                <p className="muted small">After tasks run with this harness, the agent notes what to do differently next time. Tool-using harnesses read these before every task; for pipelines they are a running record.</p>
                {detail.lessons.length === 0 && <div className="muted small">None yet.</div>}
                {detail.lessons.map((m: any) => (
                  <div key={m.id} className="memory-row"><span>{m.text}</span><button className="icon-btn" onClick={async () => { await api.del(`/memory/${m.id}`); load(); }}><X size={13} /></button></div>
                ))}
              </div>
            </div>
          )}
  </>;
  return (
    <div className="page">
      <PageHeader title="Harnesses" subtitle="A harness is how the agent works: its instructions, tools, step limit and style — or a fixed pipeline. A new chat starts with the Planner, which picks harnesses for its agents or designs them. Every harness here can be edited where it is."
        actions={<>
          <label className="btn btn-default"><Upload size={14} /><span>Upload</span>
            <input type="file" accept=".zip,.json" hidden onChange={async (e) => {
              const file = e.target.files?.[0]; e.target.value = "";
              if (file) try { const h = await api.upload("/harnesses-upload", file); toast("Harness added", "ok"); after(h); } catch (err: any) { toast(err.message, "error"); }
            }} /></label>
          <Button icon={<Plus size={14} />} onClick={() => go("harnesses", "new")}>New harness</Button>
        </>} />
      <div className="card ask-card">
        <MessageSquarePlus size={18} className="accent" />
        <input className="input" value={ask} onChange={(e) => setAsk(e.target.value)} placeholder="Or describe the assistant you want, e.g. 'a proofreader for my reports'" />
        <Button kind="primary" disabled={!ask} onClick={() => startAgentChat(`Create a harness for me: ${ask}. Load the harness-creator skill first, propose the design, then save it with save_harness.`)}>Ask the agent</Button>
      </div>
      <SplitPane id="harnesses" className="split" initial={0.3} min={0.15} max={0.6}>
        <div className="list-col">
          {list.map((h) => (<React.Fragment key={h.id}>
            <div className={`pick-row${selected === h.id ? " active" : ""}`} onClick={() => go("harnesses", h.id)}>
              <Workflow size={14} />
              <div className="grow"><b>{h.name}</b> {h.type === "pipeline" && <Badge>pipeline</Badge>} {h.changed && <Badge>changed</Badge>} {h.source === "made" && <Badge>designed by a planner</Badge>} {h.id === boot.settings.default_harness && <Badge kind="accent">default</Badge>}
                <div className="small muted clamp">{h.error ? `Problem: ${h.error}` : h.description}</div></div>
              {h.source !== "made" && <span onClick={(e) => e.stopPropagation()}><Toggle checked={h.enabled} onChange={async (v: boolean) => { await api.put(`/harnesses/${enc(h.id)}/enabled`, { enabled: v }); load(); refreshBoot(); }} /></span>}
            </div>
            {narrow && selected === h.id && <InlineDetail id={h.id}>{detailView}</InlineDetail>}</React.Fragment>
          ))}
          {narrow && selected === "new" && <InlineDetail id="new">{detailView}</InlineDetail>}
        </div>
        {!narrow && <div className="detail-col">{detailView}</div>}
      </SplitPane>
    </div>
  );
}
