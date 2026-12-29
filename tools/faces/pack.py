"""Packs one exported bust and its pictures into a .face file (2.66.0; read by engine/kimilm/faces/face.js).

    node export.mjs Female_Adult_01_facial.fbx bust.json
    python pack.py bust.json character/Textures out.face

A .face file: four bytes, the length of the head (JSON); the head; positions, texture places, how much each point goes
with the head, triangles, the expressions (only the points that move), and three WebP pictures."""
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

POS, MORPH = 500, 2500                                    # steps in a centimetre


def picture(im, size, quality):
    im = im.resize((size, size), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "WEBP", quality=quality, method=6, alpha_quality=90)
    return b.getvalue()


def main(src, textures, out):
    d = json.loads(Path(src).read_text())
    tex = {p.name.split("_", 1)[1][:-4]: p for p in Path(textures).glob("*.tga")}
    centre = np.array(d["head"])
    pos = np.array(d["pos"]) - centre
    blob, at = [], {}

    def add(name, data):
        while sum(map(len, blob)) % 4:
            blob.append(b"\0")
        at[name] = [sum(map(len, blob)), len(data)]
        blob.append(data)
    add("pos", np.round(pos * POS).astype("<i2").tobytes())
    add("uv", np.array(d["uv"], dtype="<f4").tobytes())
    add("w", np.round(np.array(d["w"]) * 255).astype("u1").tobytes())
    order, parts, n = [], [], 0
    for name in ("head", "body", "opacity"):
        tri = d["faces"].get(name) or []
        if tri:
            parts.append([name, n, len(tri)])
            order += tri
            n += len(tri)
    add("tri", np.array(order, dtype="<u2").tobytes())
    morphs, rows, k = {}, [], 0
    for name, m in d["morphs"].items():
        if m:
            morphs[name] = [k, len(m)]
            k += len(m)
            for i, x, y, z in m:
                rows.append(struct.pack("<Hhhh", i, *(int(max(-32767, min(32767, round(v * MORPH)))) for v in (x, y, z))))
    add("morph", b"".join(rows))
    add("head", picture(Image.open(tex["head_color"]).convert("RGB"), 1280, 88))
    normal, shine = Image.open(tex["head_normal"]).convert("RGB"), Image.open(tex["head_specular"]).convert("L")
    r, g, _ = normal.split()
    add("detail", picture(Image.merge("RGB", (r, g, shine.resize(r.size))), 1024, 86))
    add("body", picture(Image.open(tex["body_color"]).convert("RGB"), 768, 82))
    if "opacity_color" in tex:
        add("opacity", picture(Image.open(tex["opacity_color"]).convert("RGBA"), 1024, 84))
    head = json.dumps({"v": 1, "points": len(pos), "parts": parts, "at": at, "morphs": morphs, "pos": POS, "morph": MORPH,
                       "neck": (np.array(d["neck"]) - centre).round(3).tolist(),
                       "eyes": (np.array(d["eyes"]) - centre).round(3).tolist()}, separators=(",", ":")).encode()
    head += b" " * (-(len(head) + 4) % 4)
    Path(out).write_bytes(struct.pack("<I", len(head)) + head + b"".join(blob))
    print(out, Path(out).stat().st_size // 1024, "kB")


if __name__ == "__main__":
    main(*sys.argv[1:])
