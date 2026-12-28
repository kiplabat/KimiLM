import React, { useEffect, useRef, useState } from "react";
import { ChevronDown, ChevronRight, Copy, Eye, Pencil, Play, Plus, RotateCcw, Sparkles, Trash2, Zap } from "lucide-react";
import { api, enc, fmtTime } from "../api";
import { go, useApp, useEvent } from "../store";
import { Badge, Button, ConfirmButton, Empty, Field, FolderInput, Modal, PageHeader, Spinner, Toggle } from "../components/ui";
import { ConnectorPicker, HarnessPicker, ModelPicker } from "../components/Pickers";
import { EMPTY_SETUP, SetupCard, limitsText } from "../components/Setup";

// 2.58.0: trigger tasks: work that starts by itself when something happens. The same tasks as Schedules, with an event
// in place of a time (engine/kimilm/triggers.py).

const START: Record<string, any> = {
  folder: { type: "folder", path: "", pattern: "", recursive: false, on: ["new"], existing: false },
  webhook: { type: "webhook" },
  page: { type: "page", url: "", mode: "changed" },
  connector: { type: "connector", connector: "", tool: "", arguments: {}, mode: "new_items" },
  device: { type: "device", device: "", on: "connected" },
  reading: { type: "reading", device: "", channel: "", mode: "above", value: "" },
  computer: { type: "computer", metric: "battery", mode: "below", value: 20 },
  task: { type: "task", task: "", outcome: "done" },
  start: { type: "start" },
  check: { type: "check", mode: "changed", code: "# Runs without a model, in this task's own folder.\n# Print a last line like this to decide yourself, or print a value: a change of it starts the task.\nimport json\n\nprint(json.dumps({\"start\": False, \"summary\": \"what happened\", \"data\": {}}))\n" },
};
const STATUS: Record<string, [string, string]> = {
  pending: ["waits", "accent"], running: ["running", "accent"], done: ["done", "ok"], failed: ["failed", "bad"],
  skipped: ["condition not met", "neutral"], stopped: ["stopped", "warn"], dropped: ["cleared", "neutral"],
};

function Compare({ t, set, modes, only }: any) {
  const list = Object.entries(modes || {}).filter(([k]) => !only || only.includes(k));
  const needs = !["changed", "new_items"].includes(t.mode);
  return <>
    <Field label="It counts when it"><select className="input narrow-auto" value={t.mode} onChange={(e) => set({ mode: e.target.value })}>
      {list.map(([k, v]) => <option key={k} value={k}>{v as string}</option>)}</select></Field>
    {needs && <Field label={["above", "below"].includes(t.mode) ? "Value" : "Text"}><input className="input" value={t.value ?? ""} onChange={(e) => set({ value: e.target.value })} /></Field>}
  </>;
}

function Every({ t, set, least, usual }: any) {
  const unit = least < 1 ? "seconds" : "minutes";
  const k = unit === "seconds" ? 60 : 1;
  return <Field label={`Look every (${unit})`} help={`At least ${Math.round(least * k)}. Looking uses no model.`}>
    <input className="input narrow" type="number" min={Math.round(least * k)} value={t.every ? Math.round(t.every * k) : ""} placeholder={String(Math.round(usual * k))}
      onChange={(e) => set({ every: e.target.value === "" ? null : Number(e.target.value) / k })} /></Field>;
}

function Start({ t, set, info, tasks, self }: any) {
  const [connectors, setConnectors] = useState<any[]>([]);
  const [tools, setTools] = useState<any[] | null>(null);
  const [toolError, setToolError] = useState("");
  const [devices, setDevices] = useState<any[]>([]);
  const [args, setArgs] = useState(JSON.stringify(t.arguments || {}));
  const [badArgs, setBadArgs] = useState(false);
  useEffect(() => { if (t.type === "connector") api.get("/connectors").then((r) => setConnectors(r.connectors.filter((c: any) => c.enabled))).catch(() => {}); }, [t.type]);
  useEffect(() => { if (["device", "reading"].includes(t.type)) api.get("/devices").then((r) => setDevices(r.devices || [])).catch(() => {}); }, [t.type]);
  useEffect(() => {
    setTools(null); setToolError("");
    if (t.type !== "connector" || !t.connector) return;
    let here = true;
    api.get(`/triggers/tools?connector=${enc(t.connector)}`).then((r) => here && setTools(r.tools)).catch((e) => here && setToolError(e.message));
    return () => { here = false; };
  }, [t.type, t.connector]);
  const usual = info.usual[t.type], least = info.least[t.type];
  const tool = tools?.find((x) => x.name === t.tool);
  if (t.type === "folder") return <div className="stack-s">
    <Field label="Folder"><FolderInput value={t.path} onChange={(v: string) => set({ path: v })} placeholder="/home/you/Documents/Invoices" /></Field>
    <div className="row gap-m wrap trigger-fields">
      <Field label="Which files" help="Empty: every file. Several with commas."><input className="input" value={t.pattern || ""} onChange={(e) => set({ pattern: e.target.value })} placeholder="*.pdf, *.docx" /></Field>
      <Field label="It counts when a file is"><div className="row gap-m">{[["new", "added"], ["changed", "changed"], ["deleted", "removed"]].map(([k, label]) => (
        <label key={k} className="row gap-s small"><input type="checkbox" checked={(t.on || []).includes(k)} onChange={(e) => set({ on: e.target.checked ? [...t.on, k] : t.on.filter((x: string) => x !== k) })} /> {label}</label>))}</div></Field>
    </div>
    <Toggle checked={t.recursive} onChange={(v: boolean) => set({ recursive: v })} label="Folders inside it too" />
    <Toggle checked={t.existing} onChange={(v: boolean) => set({ existing: v })} label="Also the files that are there now, once" />
  </div>;
  if (t.type === "webhook") return <p className="small muted">{self ? "Its address and secret are on the task's card." : "Save it to get its address and secret."} Programs on this computer can call it (POST, with JSON, a form or text). For a call from the internet, point a tunnel of your own at it. GitHub's signature is understood.</p>;
  if (t.type === "page") return <div className="stack-s">
    <Field label="Address" help="A web page, an RSS or Atom feed, or an address that answers with JSON."><input className="input" value={t.url} onChange={(e) => set({ url: e.target.value })} placeholder="https://…" /></Field>
    <div className="row gap-m wrap trigger-fields"><Compare t={t} set={set} modes={info.modes} />
      <Field label="Only this part (optional)" help="A CSS selector for a page."><input className="input mono" value={t.select || ""} onChange={(e) => set({ select: e.target.value })} placeholder="#prices" /></Field>
      <Field label="Only this value (optional)" help="Its place in JSON."><input className="input mono" value={t.pick || ""} onChange={(e) => set({ pick: e.target.value })} placeholder="data.0.price" /></Field>
      <Every t={t} set={set} usual={usual} least={least} /></div>
  </div>;
  if (t.type === "connector") return <div className="stack-s">
    <div className="row gap-m wrap trigger-fields">
      <Field label="Service"><select className="input" value={t.connector} onChange={(e) => set({ connector: e.target.value, tool: "" })}><option value="">Choose…</option>
        {connectors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
      <Field label="Ask with" help={toolError ? <span className="bad">{toolError}</span> : "Only tools that change nothing are listed: it is asked again and again."}>
        <select className="input" value={t.tool} disabled={!tools} onChange={(e) => set({ tool: e.target.value })}><option value="">{t.connector && !tools && !toolError ? "Asking the service…" : "Choose…"}</option>
          {(tools || []).map((x) => <option key={x.name} value={x.name}>{x.name}</option>)}{t.tool && tools && !tool && <option value={t.tool}>{t.tool}</option>}</select></Field>
    </div>
    {tool?.description && <div className="small muted">{tool.description}</div>}
    <Field label="With (JSON)" help={badArgs ? <span className="bad">This is not JSON</span> : tool ? `It takes: ${Object.keys(tool.parameters?.properties || {}).join(", ") || "nothing"}` : ""}>
      <input className="input mono" value={args} onChange={(e) => { setArgs(e.target.value); try { const v = JSON.parse(e.target.value || "{}"); setBadArgs(false); set({ arguments: v }); } catch { setBadArgs(true); } }} /></Field>
    <div className="row gap-m wrap trigger-fields"><Compare t={t} set={set} modes={info.modes} />
      <Field label="Only this part (optional)" help="Its place in the answer."><input className="input mono" value={t.pick || ""} onChange={(e) => set({ pick: e.target.value })} placeholder="items" /></Field>
      <Every t={t} set={set} usual={usual} least={least} /></div>
  </div>;
  if (t.type === "device" || t.type === "reading") return <div className="row gap-m wrap trigger-fields">
    <Field label="Device" help={t.type === "device" ? "Empty: any device." : "By its name."}><input className="input" list="trigger-devices" value={t.device} onChange={(e) => set({ device: e.target.value })} placeholder={t.type === "device" ? "any" : ""} />
      <datalist id="trigger-devices">{devices.map((d) => <option key={d.id} value={d.name}>{d.what || d.kind}</option>)}</datalist></Field>
    {t.type === "device" ? <Field label="It counts when it is"><select className="input narrow-auto" value={t.on} onChange={(e) => set({ on: e.target.value })}>
      <option value="connected">connected</option><option value="disconnected">disconnected</option><option value="both">either</option></select></Field>
      : <><Field label="Reading" help="Empty when it has one."><input className="input" value={t.channel || ""} onChange={(e) => set({ channel: e.target.value })} placeholder="temperature" /></Field>
        <Compare t={t} set={set} modes={info.modes} only={["above", "below", "changed", "equals", "contains", "missing"]} /><Every t={t} set={set} usual={usual} least={least} /></>}
  </div>;
  if (t.type === "computer") return <div className="row gap-m wrap trigger-fields">
    <Field label="Watch"><select className="input narrow-auto" value={t.metric} onChange={(e) => set({ metric: e.target.value })}>
      {Object.entries(info.metrics).map(([k, v]) => <option key={k} value={k}>{v as string}</option>)}</select></Field>
    <Compare t={t} set={set} modes={info.modes} only={["above", "below"]} />
    {t.metric === "disk_free_gb" && <Field label="On the drive of"><input className="input" value={t.path || ""} onChange={(e) => set({ path: e.target.value })} placeholder="your home folder" /></Field>}
    <Every t={t} set={set} usual={usual} least={least} />
  </div>;
  if (t.type === "task") return <div className="row gap-m wrap trigger-fields">
    <Field label="Task"><select className="input" value={t.task} onChange={(e) => set({ task: e.target.value })}><option value="">Choose…</option>
      {tasks.filter((x: any) => x.id !== self).map((x: any) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>
    <Field label="It counts when it"><select className="input narrow-auto" value={t.outcome} onChange={(e) => set({ outcome: e.target.value })}>
      <option value="done">has finished</option><option value="failed">has failed</option><option value="any">has ended either way</option></select></Field>
  </div>;
  if (t.type === "check") return <div className="stack-s">
    <Field label="Python" help="Runs confined to this task's folder on Linux, for at most a minute, without a model. Files it keeps are there next time.">
      <textarea className="input mono" rows={9} spellCheck={false} value={t.code} onChange={(e) => set({ code: e.target.value })} /></Field>
    <div className="row gap-m wrap trigger-fields"><Compare t={t} set={set} modes={info.modes} /><Every t={t} set={set} usual={usual} least={least} /></div>
    <div className="small muted">“It counts when” is for a check that prints a value; one that prints {"{"}"start": true{"}"} decides itself.</div>
  </div>;
  return <p className="small muted">Each time KimiLM starts.</p>;
}

function Editor({ s, info, onClose, onDone }: any) {
  const { toast, projects } = useApp();
  const [f, setF] = useState<any>(s ? { ...s } : { name: "", prompt: "", harness: "planner", model: "", project_id: null, chat_mode: "new", connectors: [],
    catch_up: true, only_on_ac: false, max_runs_per_day: 0, enabled: true, trigger: { ...START.folder } });
  const [ask, setAsk] = useState("");
  const [planning, setPlanning] = useState(false);
  const [note, setNote] = useState("");
  const [allowable, setAllowable] = useState<Record<string, string>>({});
  const [tasks, setTasks] = useState<any[]>([]);
  const [seen, setSeen] = useState<any>(null);
  const [trying, setTrying] = useState(false);
  const [saving, setSaving] = useState(false);
  const [more, setMore] = useState(false);
  useEffect(() => {
    api.get("/missions").then((r) => setAllowable(r.allowable)).catch(() => {});
    Promise.all([api.get("/schedules"), api.get("/triggers")]).then(([a, b]) => setTasks([...a.schedules, ...b.triggers])).catch(() => {});
  }, []);
  const t = f.trigger;
  const set = (patch: any) => { setSeen(null); setF((cur: any) => ({ ...cur, trigger: { ...cur.trigger, ...patch } })); };
  const long = f.setup?.kind === "mission";
  const outside = info.outside.includes(t.type);
  const approves = t.self_approve ?? !outside;
  const plan = async () => {
    setPlanning(true);
    try {
      const { setup } = await api.post("/triggers/plan", { text: ask, model: f.model || undefined });
      setNote(setup.note || (setup.planned_by ? `Set up by ${setup.planned_by}. Change anything, then save.` : ""));
      setSeen(null);
      setF((cur: any) => ({ ...cur, name: cur.name || setup.name, prompt: setup.goal, trigger: setup.trigger || cur.trigger,
        setup: { kind: setup.kind, done_when: setup.done_when, team: setup.team, limits: setup.limits, allow: setup.allow, outline: setup.outline } }));
    } catch (e: any) { toast(e.message, "error"); }
    setPlanning(false);
  };
  const tryIt = async () => {
    setTrying(true);
    try { setSeen(await api.post("/triggers/try", { trigger: t, id: s?.id })); } catch (e: any) { setSeen({ error: e.message }); }
    setTrying(false);
  };
  const save = async () => {
    setSaving(true);
    try {
      const body = { name: f.name, prompt: f.prompt, harness: f.harness, model: f.model, project_id: f.project_id, chat_mode: f.chat_mode, connectors: f.connectors,
        catch_up: f.catch_up, only_on_ac: f.only_on_ac, max_runs_per_day: f.max_runs_per_day, setup: f.setup || {}, trigger: t };
      const row = s ? await api.put(`/triggers/${s.id}`, body) : await api.post("/triggers", { ...body, enabled: true });
      toast("Trigger task saved", "ok"); onDone(row); onClose();
    } catch (e: any) { toast(e.message, "error"); }
    setSaving(false);
  };
  return (
    <Modal wide title={s ? "Edit trigger task" : "New trigger task"} onClose={onClose} footer={<Button kind="primary" busy={saving} disabled={!f.name || !f.prompt.trim()} onClick={save}>Save</Button>}>
      {!s && <Field label="Describe it and let the planner set it up" help={note || "Optional. One sentence: what should start it, and what should be done. You can change all of it below."}>
        <div className="row gap-s"><input className="input grow" value={ask} onChange={(e) => setAsk(e.target.value)} onKeyDown={(e) => e.key === "Enter" && ask.trim() && !planning && plan()}
          placeholder="e.g. when a PDF arrives in my Invoices folder, read it and add the amount and date to a table" />
          <Button icon={<Sparkles size={14} />} disabled={!ask.trim() || planning} busy={planning} onClick={plan}>Set it up</Button></div>
      </Field>}
      <Field label="What starts it">
        <select className="input" aria-label="What starts it" value={t.type} onChange={(e) => { setSeen(null); setF({ ...f, trigger: { ...START[e.target.value], only_if: t.only_if, gather: null, pause: t.pause, per_hour: t.per_hour, quiet: t.quiet } }); }}>
          {Object.entries(info.kinds).map(([k, v]) => <option key={k} value={k}>{v as string}</option>)}</select>
      </Field>
      <Start key={t.type} t={t} set={set} info={info} tasks={tasks} self={s?.id} />
      {!["webhook", "task", "start"].includes(t.type) && <div className="row gap-s wrap trigger-see"><Button small icon={<Eye size={13} />} busy={trying} onClick={tryIt}>What does it see now?</Button>
        {seen && (seen.error ? <span className="small bad">{seen.error}</span> : <span className="small">{seen.seen}{seen.items?.length ? `: ${seen.items.join(" · ")}` : ""}{seen.note ? <span className="muted"> {seen.note}</span> : null}{seen.warning ? <span className="warn"> {seen.warning}</span> : null}</span>)}</div>}
      <Field label="Only if (optional)" help="A condition on what is in the event, in plain words. A small model on this computer answers it before a run; most events then cost no run.">
        <input className="input" value={t.only_if || ""} onChange={(e) => set({ only_if: e.target.value })} placeholder="it is an invoice of more than 1,000" /></Field>
      <Field label="Name"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="File the invoices" /></Field>
      <Field label="What should it do?" help="Each run is given what happened: the file, the message, the new items, the value.">
        <textarea className="input" rows={4} value={f.prompt} onChange={(e) => setF({ ...f, prompt: e.target.value })} /></Field>
      <div className="row gap-m wrap trigger-fields">
        <Field label="Harness"><HarnessPicker value={f.harness} onChange={(v: string) => setF({ ...f, harness: v })} /></Field>
        <Field label="Model"><ModelPicker value={f.model} onChange={(v: string) => setF({ ...f, model: v })} /></Field>
        <Field label="Connectors" help="None chosen: every connector that is switched on"><ConnectorPicker value={f.connectors || []} onChange={(v: string[]) => setF({ ...f, connectors: v })} /></Field>
        <Field label="Project"><select className="input" value={f.project_id || ""} onChange={(e) => setF({ ...f, project_id: e.target.value || null })}>
          <option value="">— none —</option>{projects.map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
        <Field label="How it runs"><select className="input narrow-auto" value={long ? "mission" : "reply"} onChange={(e) => setF({ ...f, setup: e.target.value === "mission" ? { ...EMPTY_SETUP, ...(f.setup || {}), kind: "mission" } : { ...(f.setup || {}), kind: "reply" } })}>
          <option value="reply">A single run</option><option value="mission">A long-running task (team, limits)</option></select></Field>
      </div>
      {long && <SetupCard setup={f.setup} onChange={(v: any) => setF({ ...f, setup: v })} allowable={allowable} />}
      <Toggle checked={approves} onChange={(v: boolean) => set({ self_approve: v })} label="Its runs approve their own actions" />
      {outside && approves && <div className="small warn">What starts this task can be written by somebody else. A message made to mislead the agent could then act without you seeing it first. Leave this on only if you trust everyone who can cause it.</div>}
      {!approves && !long && <Field label="It may do this without asking" help="Anything else waits for you and sends a notification.">
        <div className="setup-allow">{Object.entries(allowable).map(([key, label]) => (
          <label key={key} className="row gap-s small"><input type="checkbox" checked={(f.setup?.allow || []).includes(key)}
            onChange={(e) => { const allow = f.setup?.allow || []; setF({ ...f, setup: { ...(f.setup || {}), kind: "reply", allow: e.target.checked ? [...allow, key] : allow.filter((a: string) => a !== key) } }); }} /> {label as string}</label>))}</div>
      </Field>}
      <div><button className="link" onClick={() => setMore(!more)}>{more ? "Fewer choices" : "When and how often it may run"}</button></div>
      {more && <div className="stack-s">
        <div className="row gap-m wrap trigger-fields">
          <Field label="Gather for (seconds)" help="Events this close together go into one run."><input className="input narrow" type="number" min={0} value={t.gather ?? ""} placeholder={t.type === "folder" ? "10" : "0"} onChange={(e) => set({ gather: e.target.value === "" ? null : Number(e.target.value) })} /></Field>
          <Field label="Pause between runs (minutes)"><input className="input narrow" type="number" min={0} value={t.pause ?? 0} onChange={(e) => set({ pause: Number(e.target.value) })} /></Field>
          <Field label="Runs an hour, at most" help="Further events wait."><input className="input narrow" type="number" min={1} max={60} value={t.per_hour ?? 12} onChange={(e) => set({ per_hour: Number(e.target.value) })} /></Field>
          <Field label="Runs a day, at most (0: no limit)"><input className="input narrow" type="number" min={0} value={f.max_runs_per_day} onChange={(e) => setF({ ...f, max_runs_per_day: Number(e.target.value) })} /></Field>
          <Field label="Tries after a failure"><input className="input narrow" type="number" min={0} max={5} value={t.retries ?? 1} onChange={(e) => set({ retries: Number(e.target.value) })} /></Field>
          <Field label="Results"><select className="input" value={f.chat_mode} onChange={(e) => setF({ ...f, chat_mode: e.target.value })}><option value="new">A new chat each run</option><option value="same">Keep adding to one chat</option></select></Field>
        </div>
        <Toggle checked={!!f.catch_up} onChange={(v: boolean) => setF({ ...f, catch_up: v })} label="Notice what happened while KimiLM was closed" />
        <Toggle checked={!!f.only_on_ac} onChange={(v: boolean) => setF({ ...f, only_on_ac: v })} label="Run only when plugged in (events wait)" />
        <Toggle checked={!!t.quiet} onChange={(v: boolean) => set({ quiet: v })} label="Tell me only when something goes wrong" />
      </div>}
    </Modal>
  );
}

function Address({ s }: any) {
  const { toast } = useApp();
  const [a, setA] = useState<any>(null);
  const copy = (text: string, what: string) => navigator.clipboard?.writeText(text).then(() => toast(`${what} copied`, "ok"));
  if (!a) return <div className="row gap-s small"><span className="mono">{s.address}</span><Button small onClick={async () => setA(await api.get(`/triggers/${s.id}/address`))}>Show how to call it</Button></div>;
  const example = `curl -X POST ${a.address} -H "Authorization: Bearer ${a.secret}" -H "Content-Type: application/json" -d '{"title": "Hello"}'`;
  return (
    <div className="stack-xs">
      <div className="row gap-s small wrap"><span className="mono">{a.address}</span><Button small icon={<Copy size={12} />} onClick={() => copy(a.address, "Address")}>Address</Button>
        <Button small icon={<Copy size={12} />} onClick={() => copy(a.secret, "Secret")}>Secret</Button>
        <Button small icon={<Copy size={12} />} onClick={() => copy(`${a.address}/${a.secret}`, "Address with the secret")}>Both in one</Button>
        <ConfirmButton small onConfirm={async () => { setA(await api.post(`/triggers/${s.id}/address`)); toast("New secret: the old one no longer works", "ok"); }}>New secret</ConfirmButton></div>
      <pre className="code small" style={{ whiteSpace: "pre-wrap", margin: 0 }}>{example}</pre>
    </div>
  );
}

function Events({ s }: any) {
  const { toast } = useApp();
  const [list, setList] = useState<any[] | null>(null);
  const load = () => api.get(`/triggers/${s.id}/events?limit=50`).then((r) => setList(r.events)).catch(() => {});
  useEffect(() => { load(); }, [s.id]);
  useEvent((e) => { if (e.kind === "triggers_changed" && e.id === s.id) load(); });
  if (!list) return <Spinner />;
  if (!list.length) return <div className="small muted">Nothing has happened yet.</div>;
  return (
    <div className="stack-xs">
      {list.map((e) => { const [word, kind] = STATUS[e.status] || [e.status, "neutral"]; return (
        <div key={e.id} className="row gap-s small trigger-event">
          <span className="muted" style={{ whiteSpace: "nowrap" }}>{fmtTime(e.created)}</span>
          <Badge kind={kind}>{word}</Badge>
          <span className="grow ellipsis" title={JSON.stringify(e.data, null, 1).slice(0, 1500)}>{e.summary}{e.data?.and_more ? ` (and ${e.data.and_more} more)` : ""}{e.reason ? <span className="muted"> · {e.reason}</span> : null}</span>
          {e.chat_id && <button className="link" onClick={() => go("chat", e.chat_id)}>Open</button>}
          {!["pending", "running"].includes(e.status) && <button className="icon-btn" title="Do this event again" aria-label="Do this event again" onClick={async () => { try { await api.post(`/triggers/${s.id}/events/${e.id}/again`); toast("It waits for a run", "ok"); } catch (x: any) { toast(x.message, "error"); } }}><RotateCcw size={13} /></button>}
        </div>); })}
      {list.some((e) => e.status === "pending") && <div><ConfirmButton small onConfirm={() => api.del(`/triggers/${s.id}/events`)}>Clear what waits</ConfirmButton></div>}
    </div>
  );
}

export default function Triggers() {
  const { toast } = useApp();
  const [info, setInfo] = useState<any>(null);
  const [edit, setEdit] = useState<any>(null);
  const [open, setOpen] = useState<string | null>(null);
  const timer = useRef<any>(null);
  const load = () => api.get("/triggers").then(setInfo).catch((e) => toast(e.message, "error"));
  useEffect(() => { load(); return () => clearTimeout(timer.current); }, []);
  useEvent((e) => {
    if (!["triggers_changed", "schedules_changed", "job"].includes(e.kind)) return;
    clearTimeout(timer.current);                  // many events at once: one look
    timer.current = setTimeout(load, 250);
  });
  if (!info) return <div className="page"><Spinner /></div>;
  const list: any[] = info.triggers;
  return (
    <div className="page">
      <PageHeader title="Triggers" subtitle="Tasks that start by themselves when something happens. Watching uses no model; one is loaded when there is work. They run while KimiLM is open."
        actions={<Button kind="primary" icon={<Plus size={14} />} onClick={() => setEdit({})}>New trigger task</Button>} />
      {list.length === 0 && <Empty icon={<Zap size={32} />} title="No trigger tasks yet">A file that arrives, a page that changes, a device you plug in, a reading that gets too high: choose what starts the work, or ask an agent in any chat (“when a PDF arrives in …”).</Empty>}
      {list.map((s) => (
        <div key={s.id} className="card stack-s">
          <div className="schedule-row trigger-row">
            <div className="grow">
              <div className="row gap-s wrap"><h3>{s.name}</h3>{s.running && <Badge kind="accent">running</Badge>}{s.waiting > 0 && <Badge kind="accent">{s.waiting} waiting{s.waits ? `: ${s.waits}` : ""}</Badge>}
                {s.setup?.kind === "mission" && <Badge>long-running</Badge>}{!s.trigger.self_approve && <Badge title="Its runs ask before they change something">asks first</Badge>}{s.routine?.enabled && <Badge kind="ok" title={s.routine.summary || ""}>runs by its routine</Badge>}</div>
              <div className="small">{s.when}{s.trigger.only_if ? `, if ${s.trigger.only_if}` : ""}</div>
              <div className="muted small">{[!s.enabled && "switched off", s.enabled && s.seen && `now: ${s.seen}`, s.enabled && s.looked && s.trigger.type !== "folder" && `looked ${fmtTime(s.looked)}`, s.last_run && `last run ${fmtTime(s.last_run)}`, s.harness || "default harness", s.model].filter(Boolean).join(" · ")}</div>
              {s.enabled && s.error ? <div className="small bad">{s.error}</div> : null}
              <div className="small clamp">{s.prompt}</div>
              {s.setup?.kind === "mission" && <div className="small muted">Team: {(s.setup.team || []).map((a: any) => a.name).join(", ")} · {limitsText(s.setup.limits)}</div>}
            </div>
            <div className="row gap-s">
              <Toggle checked={!!s.enabled} onChange={async (v: boolean) => { try { await api.put(`/triggers/${s.id}`, { enabled: v }); } catch (e: any) { toast(e.message, "error"); } load(); }} />
              <Button small icon={<Play size={13} />} disabled={s.running} title="A run without an event" onClick={async () => { try { const r = await api.post(`/triggers/${s.id}/run`); go("chat", r.chat_id); } catch (e: any) { toast(e.message, "error"); } }}>Run now</Button>
              <Button small icon={<Pencil size={13} />} onClick={() => setEdit(s)}>Edit</Button>
              <ConfirmButton small icon={<Trash2 size={13} />} onConfirm={async () => { await api.del(`/triggers/${s.id}`); load(); }}>Delete</ConfirmButton>
            </div>
          </div>
          {s.trigger.type === "webhook" && <Address s={s} />}
          <div className="row gap-s wrap"><button className="link row gap-s" aria-expanded={open === s.id} onClick={() => setOpen(open === s.id ? null : s.id)}>{open === s.id ? <ChevronDown size={13} /> : <ChevronRight size={13} />} <span>What happened</span></button>{s.last_event && open !== s.id ? <span className="muted small">last: {s.last_event.summary}, {fmtTime(s.last_event.created)}</span> : null}</div>
          {open === s.id && <Events s={s} />}
        </div>
      ))}
      {edit && <Editor s={edit.id ? edit : null} info={info} onClose={() => setEdit(null)} onDone={(row: any) => { load(); if (row?.trigger?.type === "webhook") setOpen(row.id); }} />}
    </div>
  );
}
