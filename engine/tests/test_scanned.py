"""2.59.0: scanned pages in knowledge files, and the model that orders the passages a search found.

    cd engine && python -m pytest -q tests/test_scanned.py      (reading scans needs tesseract; skipped without it)
"""
import asyncio
import shutil
import time
import types

import httpx
import pytest
from PIL import Image, ImageDraw, ImageFont
from test_apps import engine  # noqa: F401  (the fixture)
from test_engine import tiny_gguf

from kimilm import embed, knowledge, ocr

needs_reader = pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract is not installed")


def scan(lines, size=(1240, 1754)):
    img = Image.new("L", size, 255)
    pen, font = ImageDraw.Draw(img), ImageFont.load_default(size=36)
    for i, ln in enumerate(lines):
        pen.text((100, 120 + 70 * i), ln, fill=0, font=font)
    return img


def scanned_pdf(path, *pages):
    imgs = [scan(p) for p in pages]
    imgs[0].save(path, save_all=True, append_images=imgs[1:], resolution=150)
    return path


def mixed_pdf(path, tmp_path):
    """A typed page, a scanned page, an empty page."""
    from reportlab.pdfgen import canvas
    scan(["The second page is a scan", "Reference KX 4471"]).save(tmp_path / "p.png")
    c = canvas.Canvas(str(path))
    c.drawString(72, 700, "The first page has a text layer of its own.")
    c.showPage()
    c.drawImage(str(tmp_path / "p.png"), 0, 0, 595, 842)
    c.showPage()
    c.showPage()
    c.save()
    return path


def reader_for(tmp_path, said=None):
    app = types.SimpleNamespace(db=types.SimpleNamespace(setting=lambda _k, d=None: d), paths=types.SimpleNamespace(data=tmp_path))
    return ocr.Reader(app, (said if said is not None else []).append)


@needs_reader
def test_only_scanned_pages_are_read_from_their_picture(tmp_path):
    async def go():
        said = []
        reader = reader_for(tmp_path, said)
        asked = []
        inner = reader.__call__
        text = await asyncio.to_thread(knowledge.extract_text, mixed_pdf(tmp_path / "mixed.pdf", tmp_path),
                                       lambda path, which=None: asked.append(which) or inner(path, which))
        return text, said, asked
    text, said, asked = asyncio.run(go())
    assert asked == [[1]] and said == ["Reading scanned page 1 of 1"]            # not the typed page, not the empty one
    assert "text layer of its own" in text and "KX 4471" in text
    chunks = knowledge.chunk_text(text)
    assert any(c.startswith("(page 2) ") and "4471" in c for c in chunks), chunks
    assert not list((tmp_path / "tmp").glob("*")), "pictures of pages were left behind"


@needs_reader
def test_a_picture_of_text_is_read(tmp_path):
    scan(["Meter reading 58213"]).save(tmp_path / "meter.png")

    async def go():
        return await asyncio.to_thread(knowledge.extract_text, tmp_path / "meter.png", reader_for(tmp_path))
    assert "58213" in asyncio.run(go())


def test_without_the_reader_the_reason_is_said(tmp_path, monkeypatch):
    f = scanned_pdf(tmp_path / "s.pdf", ["Hello"])
    with pytest.raises(ValueError, match="it is scanned"):
        knowledge.extract_text(f)
    monkeypatch.setattr(ocr, "program", lambda _app: None)

    async def go(installing):
        reader = reader_for(tmp_path)
        reader.app.db.setting = lambda k, d=None: installing if k == "install_programs" else d
        return await asyncio.to_thread(knowledge.extract_text, f, reader)
    with pytest.raises(ocr.OcrError, match="switched off in Settings"):
        asyncio.run(go(False))

    async def no(*_a, **_k):
        raise ocr.installer.InstallError("no network")
    monkeypatch.setattr(ocr.installer, "install", no)
    with pytest.raises(ocr.OcrError, match="could not be installed: no network"):
        asyncio.run(go(True))
    (tmp_path / "broken.pdf").write_bytes(b"%PDF-1.4 nonsense")
    with pytest.raises(ValueError, match="could not be read"):
        knowledge.extract_text(tmp_path / "broken.pdf")


@needs_reader
def test_a_scanned_pdf_can_be_searched_in_a_project(engine, tmp_path):  # noqa: F811
    c = engine["client"]
    prj = c.post("/api/projects", json={"name": "Scans"}).json()
    f = scanned_pdf(tmp_path / "letter.pdf", ["Dear Sir", "The tariff is 17 shillings"], ["Page two", "Signed by Achieng"])
    doc = c.post(f"/api/projects/{prj['id']}/knowledge", files={"file": ("letter.pdf", f.read_bytes(), "application/pdf")}).json()
    for _ in range(200):
        doc = next(d for d in c.get(f"/api/projects/{prj['id']}/knowledge").json()["docs"] if d["id"] == doc["id"])
        if doc["status"] != "indexing":
            break
        time.sleep(0.2)
    assert doc["status"] == "ready", doc
    key = c.get("/api/devapi").json()["key"]
    hits = httpx.post(f"http://127.0.0.1:{engine['dev_port']}/v1/search_knowledge", trust_env=False, timeout=60,
                      headers={"Authorization": f"Bearer {key}"}, json={"project_id": prj["id"], "query": "who signed, Achieng?"}).json()["result"]
    assert "Achieng" in hits[0]["text"] and hits[0]["text"].startswith("(page 2)")


def test_passages_are_ordered_by_the_second_model(engine):  # noqa: F811
    c = engine["client"]
    model = engine["tmp"] / "rerank.gguf"
    tiny_gguf(model, name="qwen3-reranker")
    prj = c.post("/api/projects", json={"name": "Order"}).json()
    # by words alone the long file, which repeats two of them, comes first; the one that answers has all three
    texts = {"long.txt": "tariff household " * 60 + "\n\n" + "nothing else here " * 30, "answer.txt": "The household tariff in Turkana is flat."}
    for name, t in texts.items():
        c.post(f"/api/projects/{prj['id']}/knowledge", files={"file": (name, t.encode(), "text/plain")})
    key = c.get("/api/devapi").json()["key"]

    def ask(q):
        r = httpx.post(f"http://127.0.0.1:{engine['dev_port']}/v1/search_knowledge", trust_env=False, timeout=60,
                       headers={"Authorization": f"Bearer {key}"}, json={"project_id": prj["id"], "query": q})
        return r.json()["result"]
    for _ in range(50):
        if len({h["file"] for h in ask("household tariff turkana")}) == 2:
            break
        time.sleep(0.1)
    assert "relevance" not in ask("household tariff turkana")[0]
    try:
        c.put("/api/settings", json={"rerank_model_path": str(model), "rerank_seconds": 2})
        got = ask("household tariff turkana")
        assert got[0]["file"] == "answer.txt" and got[0]["relevance"] >= got[-1]["relevance"] and len(got) >= 2, got
        assert c.get("/api/search/status").json()["reranker"]["running"]
        began = time.time()
        slow = ask("take ages: household tariff turkana")            # too slow: the order of the search, and it rests
        assert slow and "relevance" not in slow[0] and time.time() - began < 5
        assert c.get("/api/search/status").json()["reranker"]["resting"] > 3000
        assert "relevance" not in ask("household tariff turkana")[0]
    finally:
        c.put("/api/settings", json={"rerank_model_path": "", "rerank_seconds": 12})


def test_the_two_small_models_keep_apart():
    assert embed.Embedder.MODEL["file"] != embed.Reranker.MODEL["file"]
    for k in ("PATH", "ON", "EVENT", "LOG", "ARGS"):
        assert getattr(embed.Embedder, k) != getattr(embed.Reranker, k)
