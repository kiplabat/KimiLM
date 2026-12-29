import React, { useEffect, useState } from "react";
import { CalendarClock, Pencil, Play, Plus, Sparkles, Trash2 } from "lucide-react";
import { api, fmtTime } from "../api";
import { go, useApp, useEvent } from "../store";
import { Badge, Button, ConfirmButton, Empty, Field, Modal, PageHeader, Spinner, Toggle } from "../components/ui";
import { ConnectorPicker, HarnessPicker, ModelPicker } from "../components/Pickers";
import { EMPTY_SETUP, SetupCard, limitsText } from "../components/Setup";

function Editor({ s, onClose, onDone }: any) {
  const { toast, projects, boot } = useApp();
  const selfApproving = boot?.settings?.unattended_auto_approve !== false;   // 2.29.0
  const [f, setF] = useState<any>(s ? { ...s, when: s.when } : { name: "", prompt: "", when: "every day at 09:00", harness: "planner", model: "", project_id: null,
    chat_mode: "new", connectors: [], auto_approve: false, catch_up: true, only_on_ac: false, max_runs_per_day: 0, enabled: true });
  const [preview, setPreview] = useState<any>(null);
  const [ask, setAsk] = useState("");
  const [planning, setPlanning] = useState(false);
  const [allowable, setAllowable] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  useEffect(() => { api.get("/missions").then((r) => setAllowable(r.allowable)).catch(() => {}); }, []);
  const long = f.setup?.kind === "mission";
  // One sentence → the planner writes the task out and proposes when it runs, the team, the limits and what it
  // may do without asking. Everything it fills in stays editable; nothing is saved until Save.
  const plan = async () => {
    setPlanning(true);
    try {
      const { setup, allowable: a } = await api.post("/missions/plan", { text: ask, scheduled: true, model: f.model || undefined });
      setAllowable(a);
      setNote(setup.note || (setup.planned_by ? `Set up by ${setup.planned_by}. Change anything, then save.` : ""));
      setF({ ...f, name: f.name || setup.name, prompt: setup.goal, when: setup.when || f.when,
        setup: { kind: setup.kind, done_when: setup.done_when, team: setup.team, limits: setup.limits, allow: setup.allow, outline: setup.outline } });
    } catch (e: any) { toast(e.message, "error"); }
    setPlanning(false);
  };
  useEffect(() => {
    const t = setTimeout(() => api.post("/schedules/parse", { when: f.when }).then(setPreview).catch((e) => setPreview({ error: e.message })), 300);
    return () => clearTimeout(t);
  }, [f.when]);
  const save = async () => {
    try {
      const body = { ...f, cron: preview?.cron };
      if (s) await api.put(`/schedules/${s.id}`, body); else await api.post("/schedules", body);
      toast("Scheduled task saved", "ok"); onDone(); onClose();
    } catch (e: any) { toast(e.message, "error"); }
  };
  return (
    <Modal wide title={s ? "Edit scheduled task" : "New scheduled task"} onClose={onClose} footer={<Button kind="primary" disabled={!f.name || !preview?.cron} onClick={save}>Save</Button>}>
      <Field label="Describe it and let the planner set it up" help={note || "Optional. From one sentence the planner writes the task out for a run nobody watches and proposes the schedule, the team, the limits and what it may do without asking. You can change all of it below."}>
        <div className="row gap-s"><input className="input grow" value={ask} onChange={(e) => setAsk(e.target.value)} onKeyDown={(e) => e.key === "Enter" && ask.trim() && !planning && plan()}
          placeholder="e.g. every weekday morning, check the tariff pages of the three utilities and tell me what changed" />
          <Button icon={<Sparkles size={14} />} disabled={!ask.trim() || planning} busy={planning} onClick={plan}>Set it up</Button></div>
      </Field>
      <Field label="Name"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Morning data check" /></Field>
      <Field label="What should it do?" help="Write it for a run with nobody watching: the goal, which folders or sources, what to produce, what to do if there is nothing new.">
        <textarea className="input" rows={5} value={f.prompt} onChange={(e) => setF({ ...f, prompt: e.target.value })} />
      </Field>
      <Field label="When" help={preview?.error ? <span className="bad">{preview.error}</span> : preview ? `${preview.when} · next: ${new Date(preview.next).toLocaleString()}` : ""}>
        <input className="input" value={f.when} onChange={(e) => setF({ ...f, when: e.target.value })} placeholder="every day at 08:30 · weekdays at 9 · every 3 hours · every monday at 10:00" />
      </Field>
      <div className="row gap-m wrap">
        <Field label="Harness"><HarnessPicker value={f.harness} onChange={(v: string) => setF({ ...f, harness: v })} /></Field>
        <Field label="Model"><ModelPicker value={f.model} onChange={(v: string) => setF({ ...f, model: v })} /></Field>
        <Field label="Connectors" help="None chosen: it may use every connector that is switched on"><ConnectorPicker value={f.connectors || []} onChange={(v: string[]) => setF({ ...f, connectors: v })} /></Field>
        <Field label="Project">
          <select className="input" value={f.project_id || ""} onChange={(e) => setF({ ...f, project_id: e.target.value || null })}>
            <option value="">— none —</option>{projects.map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </Field>
        <Field label="Results">
          <select className="input" value={f.chat_mode} onChange={(e) => setF({ ...f, chat_mode: e.target.value })}>
            <option value="new">A new chat each run</option><option value="same">Keep adding to one chat</option>
          </select>
        </Field>
      </div>
      <Field label="How it runs" help={long ? "A planner gives one step at a time to an agent of the team and decides the next step from what it hands back, within the limits below." : "One reply by the chosen harness (a multi-step request is still planned and run as steps)."}>
        <select className="input narrow-auto" value={long ? "mission" : "reply"} onChange={(e) => setF({ ...f, setup: e.target.value === "mission" ? { ...EMPTY_SETUP, ...(f.setup || {}), kind: "mission" } : { ...(f.setup || {}), kind: "reply" } })}>
          <option value="reply">A single run</option><option value="mission">A long-running task (team, limits, step by step)</option>
        </select>
      </Field>
      {long ? <SetupCard setup={f.setup} onChange={(v: any) => setF({ ...f, setup: v })} allowable={allowable} />
        : selfApproving ? <div className="small muted">Scheduled runs approve their own actions (Settings → Teams and long tasks). Paying, sending your files to a website and sending private material online still ask.</div>
        : <Field label="It may do this without asking" help="Anything else waits for you and sends a notification. Leave all off to be asked about every change.">
          <div className="setup-allow">{Object.entries(allowable).map(([key, label]) => (
            <label key={key} className="row gap-s small"><input type="checkbox" checked={(f.setup?.allow || []).includes(key)}
              onChange={(e) => { const allow = f.setup?.allow || []; setF({ ...f, setup: { ...(f.setup || {}), kind: "reply", allow: e.target.checked ? [...allow, key] : allow.filter((a: string) => a !== key) } }); }} /> {label as string}</label>))}</div>
        </Field>}
      <div className="stack-s">
        <Toggle checked={f.auto_approve} onChange={(v: boolean) => setF({ ...f, auto_approve: v })} label="Approve everything automatically (overrides the list above) — use only for tasks you trust completely" />
        <Toggle checked={f.catch_up} onChange={(v: boolean) => setF({ ...f, catch_up: v })} label="If the computer was off at the time, run once when the app starts" />
        <Toggle checked={f.only_on_ac} onChange={(v: boolean) => setF({ ...f, only_on_ac: v })} label="Only when plugged in" />
        <Field label="Maximum runs per day (0 = no limit)"><input className="input narrow" type="number" min={0} value={f.max_runs_per_day} onChange={(e) => setF({ ...f, max_runs_per_day: Number(e.target.value) })} /></Field>
      </div>
    </Modal>
  );
}

export default function Schedules() {
  const { toast } = useApp();
  const [list, setList] = useState<any[] | null>(null);
  const [edit, setEdit] = useState<any>(null);
  const [routine, setRoutine] = useState<any>(null);   // 2.53.0: the routine being looked at
  const load = () => api.get("/schedules").then((r) => setList(r.schedules));
  useEffect(() => { load(); }, []);
  useEvent((e) => { if (["schedules_changed", "schedules_tick", "job"].includes(e.kind)) load(); });
  if (!list) return <div className="page"><Spinner /></div>;
  return (
    <div className="page">
      <PageHeader title="Schedules" subtitle="Tasks that run on their own, each in its own chat, with the harness and model you choose. They run while KimiLM is open (it can start with Windows and stay in the tray — see Settings)."
        actions={<Button kind="primary" icon={<Plus size={14} />} onClick={() => setEdit({})}>New scheduled task</Button>} />
      {list.length === 0 && <Empty icon={<CalendarClock size={32} />} title="No scheduled tasks yet">Create one here, ask the agent in any chat ("every morning, …"), or add a ready-made one from a plugin.</Empty>}
      {list.map((s) => (
        <div key={s.id} className="card schedule-row">
          <div className="grow">
            <div className="row gap-s"><h3>{s.name}</h3>{s.running && <Badge kind="accent">running</Badge>}{s.late && <Badge>next run starts when this one ends</Badge>}{s.setup?.kind === "mission" && <Badge>long-running</Badge>}{s.auto_approve ? <Badge>auto-approve</Badge> : null}</div>
            <div className="muted small">{s.when} · next {s.enabled ? fmtTime(s.next_run) : "—"}{s.last_run ? ` · last ${fmtTime(s.last_run)}` : ""} · {s.harness || "default harness"}{s.model ? ` · ${s.model}` : ""}{s.typical_seconds ? ` · a run takes about ${Math.max(1, Math.round(s.typical_seconds / 60))} min` : ""}</div>
            {s.typical_seconds && s.interval_seconds && s.typical_seconds > s.interval_seconds ? <div className="small" style={{ color: "var(--warn, #d9a441)" }}>Its runs take about {Math.round(s.typical_seconds / 60)} min, longer than the {Math.round(s.interval_seconds / 60)} min between them: a run that is due while the one before is still going starts when that one ends, and the times in between are merged into it. A longer interval, a smaller model or a simpler harness brings it back on time.</div> : null}
            <div className="small clamp">{s.prompt}</div>
            {s.routine && (
              <div className="small row gap-s" style={{ flexWrap: "wrap", alignItems: "center" }}>
                <Badge kind={s.routine.enabled ? "ok" : "warn"} title="A program an earlier run of this task wrote and proved. Its runs execute the program; no model is loaded. If it fails, the model takes that run and may repair it.">{s.routine.enabled ? "runs by its routine" : "routine switched off"}</Badge>
                <span className="muted">{s.routine.summary || "A program an earlier run wrote"} · {s.routine.runs || 0} run{s.routine.runs === 1 ? "" : "s"} by it{s.routine.seconds ? `, about ${s.routine.seconds < 60 ? `${Math.max(1, Math.round(s.routine.seconds))} s` : `${Math.round(s.routine.seconds / 60)} min`} each` : ""}{s.routine.by ? ` · written by ${s.routine.by}` : ""}{s.routine.why_off ? ` · off because ${s.routine.why_off}` : ""}{s.routine.failures ? ` · failed ${s.routine.failures} time${s.routine.failures === 1 ? "" : "s"} in a row` : ""}</span>
                <Button small onClick={async () => { try { setRoutine({ ...(await api.get(`/schedules/${s.id}/routine`)), name: s.name, id: s.id }); } catch (e: any) { toast(e.message, "error"); } }}>View</Button>
                <Button small onClick={async () => { await api.put(`/schedules/${s.id}/routine`, { enabled: !s.routine.enabled }); load(); }}>{s.routine.enabled ? "Switch off" : "Switch on"}</Button>
                <ConfirmButton small onConfirm={async () => { await api.del(`/schedules/${s.id}/routine`); load(); }}>Remove</ConfirmButton>
              </div>
            )}
            {s.setup?.kind === "mission" && <div className="small muted">Team: {(s.setup.team || []).map((a: any) => a.name).join(", ")} · {limitsText(s.setup.limits)}</div>}
            {s.setup?.allow?.length > 0 && !s.auto_approve && <div className="small muted">Without asking: {s.setup.allow.join(", ")}</div>}
          </div>
          <div className="row gap-s">
            <Toggle checked={!!s.enabled} onChange={async (v: boolean) => { await api.put(`/schedules/${s.id}`, { enabled: v }); load(); }} />
            <Button small icon={<Play size={13} />} disabled={s.running} onClick={async () => { try { const r = await api.post(`/schedules/${s.id}/run`); go("chat", r.chat_id); } catch (e: any) { toast(e.message, "error"); } }}>Run now</Button>
            <Button small icon={<Pencil size={13} />} onClick={() => setEdit(s)}>Edit</Button>
            <ConfirmButton small icon={<Trash2 size={13} />} onConfirm={async () => { await api.del(`/schedules/${s.id}`); load(); }}>Delete</ConfirmButton>
          </div>
        </div>
      ))}
      {edit && <Editor s={edit.id ? edit : null} onClose={() => setEdit(null)} onDone={load} />}
      {routine && (
        <Modal title={`The routine of ${routine.name}`} onClose={() => setRoutine(null)}>
          <p className="small muted">A run of this task wrote this program and proved it by running it. The task's runs now execute it in the task's own folder, without loading a model. If it fails, the model takes that run and may repair it; after three failures in a row it is switched off. Changing the task's request removes it.</p>
          <p className="small">{routine.summary}{routine.saved ? ` · kept ${fmtTime(routine.saved)}` : ""}{routine.by ? ` · written by ${routine.by}` : ""}</p>
          <pre className="code small" style={{ maxHeight: 360, overflow: "auto", whiteSpace: "pre-wrap" }}>{routine.code}</pre>
          {routine.last_output ? <><div className="small muted">What its last run printed{routine.last_ok === false ? " (it failed)" : ""}:</div><pre className="code small" style={{ maxHeight: 160, overflow: "auto", whiteSpace: "pre-wrap" }}>{routine.last_output}</pre></> : null}
        </Modal>
      )}
      <Diary />
    </div>
  );
}

/** 2.63.0: the calendar on this computer ("schedule a meeting with Sence tomorrow at three") */
function Diary() {
  const { toast } = useApp();
  const [d, setD] = useState<any>(null);
  const [f, setF] = useState({ title: "", when: "" });
  const load = () => api.get("/diary").then(setD).catch(() => {});
  useEffect(() => { load(); }, []);
  useEvent((e) => { if (e.kind === "diary_changed") load(); });
  const add = async () => { try { const r = await api.post("/diary", f); setF({ title: "", when: "" }); if (r.clash.length) toast(`At the same time as ${r.clash[0].title}`, "error"); } catch (e: any) { toast(e.message, "error"); } };
  if (!d) return null;
  const rows = d.events.filter((e: any) => !e.past);
  const at = (e: any) => new Date(e.start).toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", ...(e.minutes ? { hour: "2-digit", minute: "2-digit" } : {}) } as any);
  return <div className="card stack-s"><h3>Calendar</h3>
    <p className="small muted">Meetings and events you give Kimi, by voice or here, with a reminder ten minutes before. They stay on this computer, in <code>{d.file}</code>, which any calendar program can open. A calendar you connect under Plugins is used instead.</p>
    {rows.map((e: any) => <div key={e.id} className="row gap-s"><span className="grow"><b>{e.title}</b> <span className="muted small">{at(e)}{e.minutes ? ` · ${e.minutes} min` : " · all day"}{e.place ? ` · ${e.place}` : ""}</span></span>
      <ConfirmButton small onConfirm={() => api.del(`/diary/${e.id}`)}><Trash2 size={13} /></ConfirmButton></div>)}
    <div className="row gap-s wrap"><input className="input grow" placeholder="Meeting with Sence" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
      <input className="input grow" placeholder="tomorrow at 3 pm for an hour" value={f.when} onChange={(e) => setF({ ...f, when: e.target.value })} onKeyDown={(e) => { if (e.key === "Enter") add(); }} />
      <Button small icon={<Plus size={13} />} disabled={!f.title || !f.when} onClick={add}>Add</Button></div></div>;
}
