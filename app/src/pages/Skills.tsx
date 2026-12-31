import React, { useEffect, useState } from "react";
import { BookOpen, Download, Lightbulb, MessageSquarePlus, Plus, RotateCcw, Trash2, Upload } from "lucide-react";
import { api, enc } from "../api";
import { go, useApp, useEvent } from "../store";
import { Badge, Button, ConfirmButton, Field, Markdown, Modal, PageHeader, Spinner, Toggle } from "../components/ui";
import { SplitPane } from "../components/Resizable";
import { InlineDetail, useNarrow } from "../components/InlineDetail";

export async function startAgentChat(text: string, harness = "agent") {
  const chat = await api.post("/chats", { harness });
  await api.post(`/chats/${chat.id}/messages`, { text });
  go("chat", chat.id);
}

function NewSkill({ onClose, onDone }: any) {
  const { toast } = useApp();
  const [f, setF] = useState({ name: "", description: "", body: "## Steps\n1. \n\n## Rules\n- " });
  return (
    <Modal wide title="New skill" onClose={onClose} footer={<Button kind="primary" onClick={async () => {
      try { const s = await api.post("/skills", f); toast("Skill saved", "ok"); onDone(); onClose(); go("skills", s.id); } catch (e: any) { toast(e.message, "error"); }
    }}>Save skill</Button>}>
      <Field label="Name" help="lowercase-with-dashes"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="monthly-report" /></Field>
      <Field label="When to use it" help="One sentence. This is what the agent sees to decide when to load the skill."><input className="input" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} placeholder="Use when writing the monthly project report" /></Field>
      <Field label="Instructions (Markdown)"><textarea className="input mono" rows={14} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} /></Field>
    </Modal>
  );
}

// 2.56.0: skills made for Claude or ChatGPT are the same kind of folder and are brought in as they are.
const said = (r: any) => `Added: ${r.added.join(", ")}${r.skipped?.length ? `. Left out: ${r.skipped.join("; ")}` : ""}`;

function ImportSkills({ onClose, onDone }: any) {
  const { toast } = useApp();
  const [found, setFound] = useState<any[] | null>(null);
  const [pick, setPick] = useState<string[]>([]);
  const [folder, setFolder] = useState("");
  const [replace, setReplace] = useState(false);
  const [busy, setBusy] = useState(false);
  const look = () => api.get("/skills-found").then((r) => setFound(r.skills)).catch(() => setFound([]));
  useEffect(() => { look(); }, []);
  const run = async (job: () => Promise<any>) => {
    setBusy(true);
    try { const r = await job(); toast(said(r), "ok"); onDone(); look(); setPick([]); } catch (e: any) { toast(e.message, "error"); }
    setBusy(false);
  };
  return (
    <Modal wide title="Import skills from Claude or ChatGPT" onClose={onClose}>
      <p className="muted small">A skill can hold instructions and programs that your agents will follow. Import only skills whose source you trust, and read them first.</p>
      <Field label="From a file" help="The .skill or .zip that Claude or ChatGPT gave you (one skill or several), or a single SKILL.md.">
        <label className="btn btn-default"><Upload size={14} /><span>Choose files</span>
          <input type="file" accept=".zip,.skill,.md" multiple hidden disabled={busy} onChange={(e) => {
            const files = Array.from(e.target.files || []); e.target.value = "";
            if (files.length) run(async () => {
              const all: any = { added: [], skipped: [] };
              for (const f of files) try { const r = await api.upload(`/skills-upload?replace=${replace}`, f); all.added.push(...r.added); all.skipped.push(...r.skipped); } catch (err: any) { all.skipped.push(`${f.name}: ${err.message}`); }
              if (!all.added.length) throw new Error(all.skipped.join("; "));
              return all;
            });
          }} /></label>
      </Field>
      <Field label="Found on this computer" help="Skills of Claude Code (~/.claude/skills), Codex (~/.codex/skills) and the shared folder (~/.agents/skills).">
        {found === null ? <Spinner /> : found.length === 0 ? <div className="muted small">None.</div> : <>
          {found.map((f) => <label key={f.path} className="check" title={f.path}><input type="checkbox" disabled={f.have && !replace} checked={pick.includes(f.path)}
            onChange={(e) => setPick(e.target.checked ? [...pick, f.path] : pick.filter((x) => x !== f.path))} /> <b>{f.name}</b> <span className="muted small">{f.app}{f.have ? " · you have it" : ""} · {f.description}</span></label>)}
          <Button small disabled={!pick.length || busy} onClick={() => run(() => api.post("/skills-import", { folders: pick, replace }))}>Import the chosen ones</Button></>}
      </Field>
      <Field label="From a folder" help="A skill's folder, or a folder with several skills in it.">
        <div className="row gap-s"><input className="input" value={folder} onChange={(e) => setFolder(e.target.value)} placeholder="/home/me/skills" />
          <Button disabled={!folder || busy} onClick={() => run(() => api.post("/skills-import", { folders: [folder], replace }))}>Import</Button></div>
      </Field>
      <Toggle checked={replace} onChange={setReplace} label="Replace a skill I already have (the old one is moved aside, not deleted)" />
    </Modal>
  );
}

// 2.71.0: the files beside a skill's SKILL.md: what its links lead to. A reference is read here, a program shown as it is, and
// both can be changed; links between references work too ("../references/x.md", "x.md").
const joined = (from: string, to: string) => {
  const parts = to.startsWith("/") ? [] : from.split("/").slice(0, -1);
  for (const p of to.split("#")[0].split("/")) { if (p === "..") parts.pop(); else if (p && p !== ".") parts.push(p); }
  return parts.join("/");
};
// a link is written from the file it stands in, or from the skill's folder: whichever of the two is there
const follow = (skill: any, from: string, to: string) => {
  const have = (skill.files || []).map((f: string) => f.replace(/\\/g, "/")), near = joined(from, to), top = joined("", to);
  return have.includes(near) || !have.includes(top) ? near : top;
};

function SkillFile({ skill, path, onOpen, onChanged }: { skill: any; path: string; onOpen: (p: string) => void; onChanged: () => void }) {
  const { toast } = useApp();
  const [file, setFile] = useState<any>(null);
  const [error, setError] = useState("");
  const [text, setText] = useState<string | null>(null);
  const url = `/skills/${enc(skill.id)}/file?path=${encodeURIComponent(path)}`;
  useEffect(() => { setFile(null); setError(""); setText(null); api.get(url).then(setFile).catch((e) => setError(e.message)); }, [url]);
  if (error) return <div className="note bad mt">{error}</div>;
  if (!file) return <div className="mt"><Spinner /></div>;
  if (text !== null) return <>
    <textarea className="input mono mt" rows={22} value={text} onChange={(e) => setText(e.target.value)} />
    <div className="row gap-s mt">
      <Button kind="primary" onClick={async () => { try { setFile(await api.put(url, { text })); setText(null); toast("Saved (previous version kept)", "ok"); onChanged(); } catch (e: any) { toast(e.message, "error"); } }}>Save</Button>
      <Button kind="ghost" onClick={() => setText(null)}>Cancel</Button>
    </div></>;
  return <>
    <div className="mt">{file.text === null ? <div className="muted">This file is not text and cannot be shown here.</div>
      : file.markdown ? <Markdown onFile={(p) => onOpen(follow(skill, file.path, p))}>{file.text}</Markdown>
        : <pre className="skill-code">{file.text}</pre>}</div>
    {file.text !== null && <div className="row gap-s mt"><Button onClick={() => setText(file.text)}>Edit this file</Button></div>}
  </>;
}

export default function Skills({ selected }: { selected?: string }) {
  const { toast } = useApp();
  const [data, setData] = useState<any>(null);
  const narrow = useNarrow();
  const [detail, setDetail] = useState<any>(null);
  const [raw, setRaw] = useState("");
  const [editing, setEditing] = useState(false);
  const [creating, setCreating] = useState(false);
  const [importing, setImporting] = useState(false);
  const [ask, setAsk] = useState("");
  const [open, setOpen] = useState("");                 // the file of the skill that is shown; "" is SKILL.md itself
  useEffect(() => { setOpen(""); }, [selected]);
  const load = () => api.get("/skills").then(setData);
  useEffect(() => { load(); }, []);
  useEvent((e) => { if (["skills_changed", "plugins_changed", "skill_suggestion"].includes(e.kind)) load(); });
  useEffect(() => {
    if (selected) api.get(`/skills/${enc(selected)}/detail`).then((d) => { setDetail(d); setRaw(d.raw); setEditing(false); }).catch(() => setDetail(null));
    else setDetail(null);
  }, [selected, data]);
  if (!data) return <div className="page"><Spinner /></div>;
  const groups = [["user", "Your skills"], ["plugin", "From plugins"], ["builtin", "Built in"]];
  // 2.32.0: beside the list on a wide window, right under the chosen row on a narrow one
  const detailView = <>
          {!detail ? <div className="muted pad">Choose a skill to read or edit it.</div> : (
            <div className="card">
              <div className="row between"><div><h2>{detail.name}</h2><div className="muted small">{detail.description}</div></div>
                <span className="row gap-s">{detail.changed && <Badge kind="accent">changed by you</Badge>}{detail.imported && <Badge>imported</Badge>}<Badge>{detail.source === "plugin" ? `plugin ${detail.plugin}` : detail.source}</Badge></span></div>
              {detail.files?.length > 0 && <div className="row gap-s wrap mt skill-files" role="tablist">
                {["", ...detail.files.map((f: string) => f.replace(/\\/g, "/")).filter((f: string) => !/^(assets|agents)\//.test(f))].map((f: string) => (
                  <button key={f} role="tab" aria-selected={open === f} className={`chip${open === f ? " chip-on" : ""}`} onClick={() => { setEditing(false); setOpen(f); }}>{f || "Instructions"}</button>))}
              </div>}
              {open ? <SkillFile skill={detail} path={open} onOpen={setOpen} onChanged={load} /> : editing ? (
                <>
                  <textarea className="input mono mt" rows={22} value={raw} onChange={(e) => setRaw(e.target.value)} />
                  <div className="row gap-s mt">
                    <Button kind="primary" onClick={async () => { try { await api.put(`/skills/${enc(detail.id)}/raw`, { raw }); toast("Saved (previous version kept)", "ok"); setEditing(false); load(); } catch (e: any) { toast(e.message, "error"); } }}>Save</Button>
                    <Button kind="ghost" onClick={() => { setEditing(false); setRaw(detail.raw); }}>Cancel</Button>
                  </div>
                </>
              ) : <div className="mt"><Markdown onFile={(p) => setOpen(joined("", p))}>{detail.body}</Markdown></div>}
              {!editing && !open && (
                <div className="row gap-s mt">
                  <Button onClick={() => setEditing(true)}>Edit</Button>
                  {detail.changed && <ConfirmButton icon={<RotateCcw size={13} />} onConfirm={async () => { try { await api.post(`/skills/${enc(detail.id)}/reset`); toast("The shipped version is back", "ok"); load(); } catch (e: any) { toast(e.message, "error"); } }}>Reset to the shipped version</ConfirmButton>}
                  <Button onClick={() => startAgentChat(`Improve my skill "${detail.name}". Load it with load_skill, ask me what isn't working, then save the improved version with save_skill under the same name.`)}>Improve with the agent</Button>
                  {detail.source === "user" && <ConfirmButton icon={<Trash2 size={13} />} onConfirm={async () => { await api.del(`/skills/${enc(detail.id)}/delete`); go("skills"); load(); }}>Delete</ConfirmButton>}
                </div>
              )}
            </div>
          )}
  </>;
  return (
    <div className="page">
      <PageHeader title="Skills" subtitle="Reusable instructions. Only each skill's one-line description is in the agent's prompt; it loads the full skill when a task matches."
        actions={<>
          <Button icon={<Download size={14} />} onClick={() => setImporting(true)}>Import</Button>
          <Button icon={<Plus size={14} />} onClick={() => setCreating(true)}>Write one</Button>
        </>} />
      <div className="card ask-card">
        <MessageSquarePlus size={18} className="accent" />
        <input className="input" value={ask} onChange={(e) => setAsk(e.target.value)} placeholder="Or describe a skill and let the agent write it, e.g. 'how I like my weekly status emails'" />
        <Button kind="primary" disabled={!ask} onClick={() => startAgentChat(`Help me create a skill: ${ask}. Load the skill-creator skill first, ask me anything you need, show me the draft, then save it.`)}>Ask the agent</Button>
      </div>
      {data.suggestions.length > 0 && (
        <div className="card">
          <h3><Lightbulb size={16} /> Suggested improvements</h3>
          <p className="muted small">Learned from your corrections in chats where a skill was used.</p>
          {data.suggestions.map((s: any) => (
            <div key={s.id} className="list-row"><span><b>{s.skill}</b>: {s.suggestion}</span>
              <span className="row gap-s"><Button small kind="primary" onClick={async () => { await api.post(`/skill-suggestions/${s.id}/apply`); toast("Skill updated", "ok"); load(); }}>Apply</Button>
                <Button small kind="ghost" onClick={async () => { await api.post(`/skill-suggestions/${s.id}/dismiss`); load(); }}>Dismiss</Button></span></div>
          ))}
        </div>
      )}
      <SplitPane id="skills" className="split" initial={0.3} min={0.15} max={0.6}>
        <div className="list-col">
          {groups.map(([src, title]) => {
            const items = data.skills.filter((s: any) => s.source === src);
            if (!items.length) return null;
            return (
              <div key={src} className="mb">
                <div className="small muted">{title}</div>
                {items.map((s: any) => (<React.Fragment key={s.id}>
                  <div className={`pick-row${selected === s.id ? " active" : ""}`} onClick={() => go("skills", s.id)}>
                    <BookOpen size={14} /><div className="grow"><b>{s.name}</b><div className="small muted clamp">{s.description}</div></div>
                    <span onClick={(e) => e.stopPropagation()}><Toggle checked={s.enabled} onChange={async (v: boolean) => { await api.put(`/skills/${enc(s.id)}/enabled`, { enabled: v }); load(); }} /></span>
                  </div>
                  {narrow && selected === s.id && <InlineDetail id={s.id}>{detailView}</InlineDetail>}</React.Fragment>
                ))}
              </div>
            );
          })}
        </div>
        {!narrow && <div className="detail-col">{detailView}</div>}
      </SplitPane>
      {importing && <ImportSkills onClose={() => setImporting(false)} onDone={load} />}
      {creating && <NewSkill onClose={() => setCreating(false)} onDone={load} />}
    </div>
  );
}
