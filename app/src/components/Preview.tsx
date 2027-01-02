// A few words in a voice before choosing it (2.73.0). One sample plays at a time; a face that is given says it.
import React, { useEffect, useState } from "react";
import { Play, Square } from "lucide-react";
import { api, fileUrl } from "../api";
import { useApp } from "../store";
import { Spinner } from "./ui";

const clock = () => performance.now() / 1000;
let audio: HTMLAudioElement | null = null, now = "", face: any = null, turn = 0;
const watchers = new Set<(key: string) => void>();
const tell = (key: string) => { now = key; watchers.forEach((w) => w(key)); };

export function hushPreview() {
  turn++;
  audio?.pause(); audio = null;
  face?.hush?.(clock()); face = null;
  tell("");
}

/** Plays a voice's sample; `key` names the button that asked. `mouth` is a live face (or a function that gives it). */
export async function playPreview(voice: string, key = voice, mouth?: any) {
  hushPreview();
  const mine = turn;
  tell(`${key}…`);
  try {
    const r = await api.get(`/sound/voices/${encodeURIComponent(voice)}/preview`);
    if (mine !== turn) return;
    const a = audio = new Audio(fileUrl(r.path));
    a.onplaying = () => {
      if (mine !== turn) return;
      tell(key);
      face = typeof mouth === "function" ? mouth() : mouth;
      const t = clock() - a.currentTime;
      face?.lips?.(r.rows, t, r.seconds); face?.say?.(r.text, t);
    };
    a.onended = () => { if (mine === turn) hushPreview(); };
    a.onerror = () => { if (mine === turn) hushPreview(); };
    await a.play();
  } catch (e) { if (mine === turn) hushPreview(); throw e; }
}

export function usePreview() {
  const [key, setKey] = useState(now);
  useEffect(() => { watchers.add(setKey); return () => { watchers.delete(setKey); }; }, []);
  return key;
}

export function VoicePlay({ voice, name, id, mouth, before, className }: { voice: string; name?: string; id?: string; mouth?: any; before?: () => void; className?: string }) {
  const { toast } = useApp(), key = usePreview(), mine = id || voice;
  const on = key === mine, loading = key === `${mine}…`, label = on ? "Stop" : `Hear ${name || "this voice"}`;
  return <button type="button" className={`icon-btn voice-play ${className || ""}`} disabled={!voice} title={label} aria-label={label}
    onClick={(e) => { e.stopPropagation(); if (on || loading) hushPreview(); else { before?.(); playPreview(voice, mine, mouth).catch((err) => toast(err.message, "error")); } }}>
    {loading ? <Spinner size={13} /> : on ? <Square size={13} /> : <Play size={13} />}</button>;
}
