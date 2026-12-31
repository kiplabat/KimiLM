// The phone as an eye (2.68.0): its back camera, one picture after another, for the app in KimiLM's window that asked
// (Kimi Lab scanning an object). What the app wants said, such as "Now once more from higher up", shows in large letters.
export async function scan() {
  let on = true, stream = null, lock = null, sent = 0;
  const box = document.createElement("div"); box.style.cssText = "position:fixed;inset:0;z-index:20;background:#000;color:#fff;display:flex;flex-direction:column";
  const video = document.createElement("video"); video.muted = true; video.playsInline = true; video.style.cssText = "flex:1;min-height:0;width:100%;object-fit:contain";
  const say = document.createElement("p"); say.setAttribute("role", "status"); say.style.cssText = "position:absolute;left:12px;right:12px;top:calc(14px + env(safe-area-inset-top));margin:0;padding:12px 16px;border-radius:14px;background:rgba(0,0,0,.66);font-size:21px;font-weight:600;text-align:center"; say.textContent = "Point the camera at the mat";
  const stop = document.createElement("button"); stop.textContent = "Done"; stop.className = "main"; stop.style.cssText = "margin:12px 16px calc(16px + env(safe-area-inset-bottom));min-height:52px";
  box.append(video, say, stop); document.body.append(box);
  const end = () => { on = false; stream && stream.getTracks().forEach((t) => t.stop()); lock && lock.release().catch(() => {}); box.remove(); };
  stop.onclick = end;
  try {
    if (!navigator.mediaDevices) throw new Error("This browser gives no camera here");
    stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } } });
  } catch (e) { end(); throw new Error(e.name === "NotAllowedError" ? "The camera was not allowed. Allow it for this page in the browser's settings." : e.message || "No camera was found"); }
  video.srcObject = stream; await video.play(); try { lock = await navigator.wakeLock.request("screen"); } catch { /* the screen may dim */ }
  const c = document.createElement("canvas"), g = c.getContext("2d");
  while (on) {
    const w = video.videoWidth, h = video.videoHeight; if (!w) { await new Promise((r) => setTimeout(r, 100)); continue; }
    const k = Math.min(1, 1120 / Math.max(w, h)); c.width = Math.round(w * k); c.height = Math.round(h * k); g.drawImage(video, 0, 0, c.width, c.height);
    try {
      const jpg = await new Promise((r) => c.toBlob(r, "image/jpeg", 0.86)), r = await fetch("/frame", { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: jpg }), d = await r.json();
      if (!r.ok) throw new Error(d.error);
      if (!d.on) { say.textContent = sent ? "All done. Look at the computer." : "The computer is not scanning now."; stream.getTracks().forEach((t) => t.stop()); break; }
      sent++; if (d.say) say.textContent = d.say;
    } catch { say.textContent = "The computer cannot be reached. Trying again…"; await new Promise((r) => setTimeout(r, 1200)); }
    await new Promise((r) => setTimeout(r, 60));
  }
}
