// 2.62.0: a phone on the home network (engine/kimilm/phone.py), and newer versions of the app (electron/main.cjs).
import React, { useEffect, useState } from "react";
import { Download, RefreshCw, Smartphone, Trash2 } from "lucide-react";
import { api, desktop, fmtTime } from "../api";
import { useApp, useEvent } from "../store";
import { Button, ConfirmButton, Field, Progress, Toggle } from "./ui";

export function PhoneCard() {
  const { toast } = useApp();
  const [s, setS] = useState<any>(null);
  const [code, setCode] = useState<any>(null);
  const [left, setLeft] = useState(0);
  const [port, setPort] = useState("");
  const take = (r: any) => { setS(r); setPort(String(r.port)); };
  const load = () => api.get("/phone").then(take).catch(() => {});
  useEffect(() => { load(); }, []);
  useEvent((e) => { if (e.kind === "phones_changed") { setCode(null); load(); } });
  useEffect(() => {
    if (!code) return;
    const end = Date.now() + code.seconds * 1000;
    const t = setInterval(() => { const n = Math.round((end - Date.now()) / 1000); setLeft(n); if (n <= 0) setCode(null); }, 1000);
    setLeft(code.seconds);
    return () => clearInterval(t);
  }, [code]);
  if (!s) return null;
  const put = async (v: any) => { try { setCode(null); take(await api.put("/phone", v)); } catch (e: any) { toast(e.message, "error"); } };
  return <div className="card stack-s">
    <h3><Smartphone size={16} /> KimiLM on your phone</h3>
    <p className="muted small">A page for phones on your home network: talk with Kimi face to face, make music, recordings and podcasts and hear them, read and write chats, see what is running, stop it, and answer when Kimi asks. The work stays on this computer. A phone gets no files, settings or keys, and moving a real device is approved here only.</p>
    <Toggle checked={s.enabled} onChange={(v: boolean) => put({ enabled: v })} label="Let paired phones in" />
    {s.error && <div className="note bad">The page could not start: {s.error}</div>}
    {s.running && !code && <div><Button small kind="primary" onClick={() => api.post("/phone/code").then(setCode).catch((e) => toast(e.message, "error"))}>Pair a phone</Button></div>}
    {code && <div className="phone-code"><div className="phone-qr" dangerouslySetInnerHTML={{ __html: code.qr }} />
      <div className="stack-s small"><div>Scan this with the phone's camera, on the same network. It is good for one phone, for {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}.</div>
        <div>Or open <b>{code.url.split("/#")[0]}</b> and type <b className="mono">{code.code}</b>.</div>
        <div className="muted">The phone warns once that it does not know this computer's certificate: it was made here. To be sure, compare its SHA-256 fingerprint: <span className="mono">{code.fingerprint.slice(0, 23)} … {code.fingerprint.slice(-11)}</span></div>
        <div className="muted">Nothing opens? A firewall on this computer may hold port {s.port} back.</div></div></div>}
    {s.phones.map((p: any) => <div key={p.id} className="row between gap-m"><div className="grow"><b>{p.name}</b> <span className="muted small">paired {fmtTime(p.added)}, last here {fmtTime(p.seen)}</span></div>
      <ConfirmButton small kind="ghost" onConfirm={() => api.del(`/phone/${p.id}`).then(take).catch((e) => toast(e.message, "error"))}><Trash2 size={13} /> Remove</ConfirmButton></div>)}
    {s.enabled && <Field label="Port"><div className="row gap-s"><input className="input narrow" value={port} onChange={(e) => setPort(e.target.value)} /><Button small disabled={port === String(s.port)} onClick={() => put({ port: Number(port) })}>Save</Button></div></Field>}
  </div>;
}

export function UpdateCard() {
  const [u, setU] = useState<any>({ state: "idle" });
  const [daily, setDaily] = useState(false);
  useEffect(() => { if (!desktop?.updateState) return; desktop.updateState().then(setU); desktop.getShellPrefs().then((p: any) => setDaily(p.checkUpdates === true)); return desktop.onUpdate(setU); }, []);
  if (!desktop?.updateState) return null;
  const says: Record<string, string> = { idle: "", checking: "Looking…", current: "This is the newest version.", kimios: "KimiOS updates KimiLM together with the system.",
    available: `KimiLM ${u.version} is out.`, downloading: `Downloading ${u.version}…`, ready: `KimiLM ${u.version} is here. Installing it closes KimiLM and what it is working on.`, failed: `That did not work: ${u.error}` };
  return <div className="card stack-s"><h3>Newer versions</h3>
    {says[u.state] && <div className="small">{says[u.state]}</div>}
    {u.state === "downloading" && <Progress value={u.percent || 0} total={100} />}
    <div className="row gap-s">
      {["idle", "current", "failed"].includes(u.state) && <Button small icon={<RefreshCw size={13} />} onClick={() => desktop.updateCheck().then(setU)}>Look for a newer version</Button>}
      {u.state === "available" && <Button small kind="primary" icon={<Download size={13} />} onClick={() => desktop.updateGet()}>{u.installs ? "Download it" : "Open the download page"}</Button>}
      {u.state === "ready" && <Button small kind="primary" onClick={() => desktop.updateInstall()}>Install and start again</Button>}</div>
    {u.state !== "kimios" && <Toggle checked={daily} onChange={(v: boolean) => { setDaily(v); desktop.setShellPrefs({ checkUpdates: v }); }} label="Look once a day (asks GitHub which version is the newest; nothing else is sent)" />}
  </div>;
}
