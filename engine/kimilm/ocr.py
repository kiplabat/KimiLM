"""Reading scanned pages (2.59.0): PDFs without a text layer and pictures of text, for knowledge files, podcasts and
storyboards. Everything happens on this computer and no model is loaded.

A page that holds a picture and no text is drawn (pypdfium2) and read by Tesseract. KimiOS 0.20.0 has Tesseract in
its image; elsewhere it is installed the first time a scanned page turns up, the way agents install programs
(installer.py; setting `install_programs`). Pages that have text are never read this way: their own text is exact.

Languages: English and the others that are installed (`ocr_languages` names them: "eng+fra")."""
import asyncio
import os
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import installer
from .runtime import NO_WINDOW

IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
DPI = 220                    # Tesseract reads best from about 200 to 300
MOST_PIXELS = 24_000_000     # a poster is drawn smaller
PAGE_SECONDS = 180
WINDOWS = (r"%ProgramFiles%\Tesseract-OCR\tesseract.exe", r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")


class OcrError(ValueError):
    pass


def program(app):
    """Where Tesseract is, or None. (Its Windows installer does not put it on the PATH.)"""
    found = installer.which(app, "tesseract")
    if not found and os.name == "nt":
        found = next((p for p in map(os.path.expandvars, WINDOWS) if Path(p).is_file()), None)
    return found


def languages(app, exe):
    chosen = str(app.db.setting("ocr_languages", "") or "").replace(",", "+").replace(" ", "")
    try:
        out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW)
        have = [ln.strip() for ln in (out.stdout or out.stderr).splitlines()[1:] if ln.strip() and ln.strip() != "osd"]
    except (OSError, subprocess.SubprocessError):
        have = []
    if chosen:
        missing = [x for x in chosen.split("+") if have and x not in have]
        if missing:
            raise OcrError(f"The text reader has no language {', '.join(missing)}. It has: {', '.join(have)}")
        return chosen
    return "+".join(sorted(have, key=lambda x: x != "eng")[:4]) or "eng"


def draw(pdf, index, dest):
    """One page of an open PDF as a grey PNG."""
    page = pdf[index]
    try:
        width, height = page.get_size()
        scale = DPI / 72
        if width * height * scale * scale > MOST_PIXELS:
            scale = (MOST_PIXELS / (width * height)) ** 0.5
        page.render(scale=scale, grayscale=True).to_pil().save(dest, dpi=(DPI, DPI))
    finally:
        page.close()


class Reader:
    """Reads pages for one document, from a worker thread: called with (path, page numbers from 0, or None for a
    picture) it returns {page: text}. say(text) tells how far it is; stop() ends it after the pages in hand."""

    def __init__(self, app, say=None):
        self.app, self.say = app, say or (lambda _text: None)
        self.loop = asyncio.get_running_loop()
        self.ended = threading.Event()

    def stop(self):
        self.ended.set()

    def _program(self):
        exe = program(self.app)
        if exe:
            return exe
        if not self.app.db.setting("install_programs", True):
            raise OcrError("This file is scanned. Reading it needs the program tesseract, and installing programs is "
                           "switched off in Settings.")
        self.say("Getting the text reader (once)")
        try:
            asyncio.run_coroutine_threadsafe(installer.install(self.app, "tesseract", "command", by="Knowledge files"),
                                             self.loop).result(1800)
        except Exception as exc:                           # noqa: BLE001 — said in the document's row
            if not program(self.app):
                raise OcrError("This file is scanned, and the program that reads scanned pages (tesseract) could not be "
                               f"installed: {str(exc)[:200] or type(exc).__name__}") from None
        exe = program(self.app)
        if not exe:
            raise OcrError("This file is scanned, and the program that reads scanned pages (tesseract) was not found after "
                           "installing it. Restart KimiLM and try again.")
        return exe

    def _read(self, exe, langs, picture):
        env = {**os.environ, "OMP_THREAD_LIMIT": "1"}       # one page a core is faster than one page on all of them
        try:
            out = subprocess.run([exe, str(picture), "stdout", "-l", langs], capture_output=True, timeout=PAGE_SECONDS,
                                 env=env, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return ""
        if out.returncode != 0:
            raise OcrError("The text reader failed: " + (out.stderr.decode("utf-8", "replace").strip().splitlines() or ["no reason given"])[-1][:200])
        return out.stdout.decode("utf-8", errors="replace").strip()

    def __call__(self, path, pages=None):
        import tempfile
        exe = self._program()
        langs = languages(self.app, exe)
        if pages is None:
            self.say("Reading the picture")
            return {0: self._read(exe, langs, path)}
        import pypdfium2
        base = self.app.paths.data / "tmp"
        base.mkdir(exist_ok=True)
        out, workers = {}, max(1, min(4, (os.cpu_count() or 2) // 2))
        # (the folder is KimiLM's own: a Tesseract in KimiLM's toolbox sees the home folder, not every /tmp)
        with tempfile.TemporaryDirectory(dir=base) as tmp, ThreadPoolExecutor(workers) as pool:
            pdf = pypdfium2.PdfDocument(str(path))
            try:
                for start in range(0, len(pages), workers):
                    if self.ended.is_set():
                        raise OcrError("Stopped")
                    part = pages[start:start + workers]
                    self.say(f"Reading scanned page {start + 1} of {len(pages)}")
                    for i in part:                         # PDFium draws one page at a time
                        draw(pdf, i, Path(tmp) / f"{i}.png")
                    for i, text in zip(part, pool.map(lambda i: self._read(exe, langs, Path(tmp) / f"{i}.png"), part)):
                        out[i] = text
                        (Path(tmp) / f"{i}.png").unlink(missing_ok=True)
            finally:
                pdf.close()
        return out
