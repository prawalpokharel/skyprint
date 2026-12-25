"""Caption text in any script.

Matplotlib on its own draws empty boxes for letters the font lacks and does not
join up scripts such as Devanagari or Arabic. This module picks a font that
has every letter (bundled fonts first, then fonts installed on the computer),
shapes the text with HarfBuzz, and hands matplotlib finished outlines.
"""
from __future__ import annotations

import os
import re
import unicodedata
from contextlib import ExitStack
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

import numpy as np
import uharfbuzz as hb
from matplotlib.patches import PathPatch
from matplotlib.path import Path

from . import SkyprintError

_files = ExitStack()

SERIF = "Cormorant-Medium.ttf"
SANS = "Jost-Regular.ttf"
SANS_MEDIUM = "Jost-Medium.ttf"
FALLBACKS = [
    "NotoSansDevanagari-Medium.ttf",
    "NotoSansArabic-Medium.ttf",
    "NotoSansHebrew-Medium.ttf",
    "NotoSansThai-Medium.ttf",
    "NotoSansBengali-Medium.ttf",
    "NotoSansTamil-Medium.ttf",
    "NotoSans-Medium.ttf",            # Latin with every accent, Greek, Cyrillic
    "NotoEmoji-Regular.ttf",          # single-colour emoji that print in the poster's ink
]
# Fonts on the computer are tried in this order (matched against the file name).
SYSTEM_PREFERENCE = [
    "pingfang", "hiragino", "ヒラギノ", "notosanscjk", "notoserifcjk", "sourcehansans", "sourcehan",
    "msyh", "yugoth", "meiryo", "malgun", "applesdgothic", "applegothic", "stheiti", "songti", "simsun",
    "arial unicode", "arialuni", "notosans", "noto", "dejavusans", "freesans", "segoe ui", "nirmala",
    "kohinoor", "geeza",
]
SYSTEM_SKIP = ("lastresort", "braille", "keyboard", "emoji")
COLOUR_TABLES = {"sbix", "CBDT", "COLR", "SVG "}
# Scripts whose letters stand apart, so extra letter-spacing is safe.
SPACED_SCRIPTS = {"Latn", "Grek", "Cyrl", "Hani", "Hira", "Kana", "Hang", "Zyyy", "Zinh", "Armn", "Geor"}
_IGNORABLE = {0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0xFEFF}


class _Pen:
    def __init__(self):
        self.verts: list[tuple[float, float]] = []
        self.codes: list[int] = []

    def moveTo(self, p):
        self.verts.append(p); self.codes.append(Path.MOVETO)

    def lineTo(self, p):
        self.verts.append(p); self.codes.append(Path.LINETO)

    def qCurveTo(self, *pts):
        self.verts.extend(pts); self.codes.extend([Path.CURVE3] * len(pts))

    def curveTo(self, *pts):
        self.verts.extend(pts); self.codes.extend([Path.CURVE4] * len(pts))

    def closePath(self):
        self.verts.append((0.0, 0.0)); self.codes.append(Path.CLOSEPOLY)

    def endPath(self):
        pass


def _family_name(face) -> str:
    try:
        return face.get_name(hb.OTNameIdPredefined.FONT_FAMILY) or ""
    except Exception:
        return ""


class Face:
    def __init__(self, path: str, index: int = 0):
        self.path, self.index = path, index
        self.face = hb.Face(hb.Blob.from_file_path(path), index)
        self.font = hb.Font(self.face)
        self.upem = self.face.upem or 1000
        self.name = _family_name(self.face) or os.path.splitext(os.path.basename(path))[0]
        self._outlines: dict[int, tuple[np.ndarray, np.ndarray]] = {}

    def has(self, codepoint: int) -> bool:
        return self.font.get_nominal_glyph(codepoint) is not None

    def covers(self, text: str) -> bool:
        return all(self.has(ord(ch)) for ch in text if _needs_glyph(ch))

    def outline(self, gid: int) -> tuple[np.ndarray, np.ndarray]:
        if gid not in self._outlines:
            pen = _Pen()
            self.font.draw_glyph_with_pen(gid, pen)
            self._outlines[gid] = (np.array(pen.verts, dtype=float).reshape(-1, 2), np.array(pen.codes, dtype=np.uint8))
        return self._outlines[gid]


def _needs_glyph(ch: str) -> bool:
    cp = ord(ch)
    if ch.isspace() or cp in _IGNORABLE or 0xFE00 <= cp <= 0xFE0F or 0xE0100 <= cp <= 0xE01EF:
        return False
    return unicodedata.category(ch) not in ("Cc", "Cf")


@lru_cache(maxsize=None)
def bundled(name: str) -> Face:
    path = _files.enter_context(resources.as_file(resources.files("skyprint.data").joinpath("fonts", name)))
    return Face(str(path))


def _system_font_files() -> list[str]:
    """Font files installed on this computer, likeliest first. A plain folder scan: quick and predictable."""
    home = os.path.expanduser("~")
    folders = [
        "/System/Library/Fonts", "/Library/Fonts", os.path.join(home, "Library", "Fonts"),
        os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"),
        "/usr/share/fonts", "/usr/local/share/fonts",
        os.path.join(home, ".fonts"), os.path.join(home, ".local", "share", "fonts"),
    ]
    files: list[str] = []
    for folder in folders:
        if not folder or not os.path.isdir(folder):
            continue
        for root, _dirs, names in os.walk(folder):
            for name in names:
                low = name.lower()
                if low.endswith((".ttf", ".otf", ".ttc", ".otc")) and not any(s in low for s in SYSTEM_SKIP):
                    files.append(os.path.join(root, name))

    def rank(path: str) -> tuple[int, str]:
        name = os.path.basename(path).lower().replace(" ", "").replace("-", "")
        for i, key in enumerate(SYSTEM_PREFERENCE):
            if key.replace(" ", "") in name:
                return i, name
        return len(SYSTEM_PREFERENCE), name

    return sorted(set(files), key=rank)


_system_files: list[str] | None = None
_system_faces: dict[str, list[Face]] = {}
USE_SYSTEM_FONTS = True      # tests switch this off to imitate a computer with no extra fonts


def _faces_in(path: str) -> list[Face]:
    if path not in _system_faces:
        faces: list[Face] = []
        try:
            blob = hb.Blob.from_file_path(path)
            for i in range(max(1, min(hb.Face(blob, 0).count, 32))):
                face = Face(path, i)
                if face.face.glyph_count and not (COLOUR_TABLES & set(face.face.table_tags)):
                    faces.append(face)
        except Exception:
            faces = []
        _system_faces[path] = faces
    return _system_faces[path]


@lru_cache(maxsize=None)
def _system_face_for(chars: str) -> Face | None:
    """A font installed on this computer that has every one of these characters."""
    global _system_files
    if not USE_SYSTEM_FONTS:
        return None
    if _system_files is None:
        _system_files = _system_font_files()
    for path in _system_files:
        for face in _faces_in(path):
            if face.covers(chars):
                return face
    return None


@dataclass
class _Run:
    text: str
    face: Face
    rtl: bool = False
    space: bool = False


def _pick_face(chunk: str, chain: list[Face]) -> Face | None:
    for face in chain:
        if face.covers(chunk):
            return face
    needed = "".join(sorted({ch for ch in chunk if _needs_glyph(ch)}))
    face = _system_face_for(needed)
    if face is not None:
        system_fonts_used.add(face.name)
    return face


def _is_rtl(text: str) -> bool:
    for ch in text:
        kind = unicodedata.bidirectional(ch)
        if kind in ("R", "AL"):
            return True
        if kind == "L":
            return False
    return False


def clean(text: str) -> str:
    """Normalise pasted text: line breaks and tabs become spaces, other control characters go."""
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"[\t\n\r\x0b\x0c\x85\u2028\u2029]+", " ", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cc")
    return re.sub(r" {2,}", " ", text).strip()


def title_lines(text: str) -> str:
    """Tidy a title, keeping the line breaks the user asked for (real ones, or a typed \\n)."""
    parts = re.split(r"\r\n|\r|\n|\\n|\u2028", text)
    return "\n".join(p for p in (clean(part) for part in parts) if p)


system_fonts_used: set[str] = set()     # fonts borrowed from this computer for the current poster


def _itemise(text: str, primary: str) -> tuple[list[_Run], list[str]]:
    chain = [bundled(primary)] + [bundled(n) for n in FALLBACKS]
    runs: list[_Run] = []
    missing: list[str] = []
    word = ""

    def flush_word():
        nonlocal word
        if not word:
            return
        face = _pick_face(word, chain)
        if face is not None:
            runs.append(_Run(word, face, _is_rtl(word)))
        else:
            # No single font has the whole word: go letter by letter.
            current, current_face = "", None
            for ch in word:
                if not _needs_glyph(ch) or (unicodedata.category(ch).startswith("M") and current_face and current_face.has(ord(ch))):
                    current += ch
                    continue
                face = _pick_face(ch, chain)
                if face is None:
                    if ch not in missing:
                        missing.append(ch)
                    continue
                if face is not current_face and current:
                    runs.append(_Run(current, current_face, _is_rtl(current)))
                    current = ""
                current, current_face = current + ch, face
            if current and current_face:
                runs.append(_Run(current, current_face, _is_rtl(current)))
        word = ""

    for ch in text:
        if ch.isspace():
            flush_word()
            runs.append(_Run(" ", chain[0], space=True))
        else:
            word += ch
    flush_word()
    return runs, missing


def _visual_order(runs: list[_Run]) -> list[_Run]:
    """Put right-to-left words in reading order (a simple version of the Unicode rules)."""
    words = [r for r in runs if not r.space]
    if not any(r.rtl for r in words):
        return runs
    base_rtl = words[0].rtl
    for i, r in enumerate(runs):         # a space takes the direction of its neighbours
        if r.space:
            before = next((x.rtl for x in reversed(runs[:i]) if not x.space), base_rtl)
            after = next((x.rtl for x in runs[i + 1:] if not x.space), base_rtl)
            r.rtl = before if before == after else base_rtl
            if r.rtl:
                r.face = next((x.face for x in runs if not x.space and x.rtl), r.face)
    out: list[_Run] = []
    group: list[_Run] = []
    for r in runs:                       # flip each stretch that runs against the base direction
        if r.rtl != base_rtl:
            group.append(r)
        else:
            out.extend(reversed(group)); group = []
            out.append(r)
    out.extend(reversed(group))
    return list(reversed(out)) if base_rtl else out


@dataclass
class Line:
    """Shaped text, ready to measure or draw. Units are em (multiply by the size)."""
    glyphs: list[tuple[Face, int, float, float]]     # face, glyph id, x, y
    width: float


@lru_cache(maxsize=256)
def shape(text: str, primary: str, tracking: float = 0.0, what: str = "text") -> Line:
    text = clean(text)
    runs, missing = _itemise(text, primary)
    if missing:
        raise unprintable(missing, what)
    glyphs: list[tuple[Face, int, float, float]] = []
    x = 0.0
    for run in _visual_order(runs):
        buf = hb.Buffer()
        buf.add_str(run.text)
        buf.guess_segment_properties()
        if run.space:
            buf.direction = "rtl" if run.rtl else "ltr"
        hb.shape(run.face.font, buf)
        spaced = tracking and (run.space or buf.script in SPACED_SCRIPTS)
        infos, positions = buf.glyph_infos, buf.glyph_positions
        for i, (info, pos) in enumerate(zip(infos, positions)):
            em = 1.0 / run.face.upem
            glyphs.append((run.face, info.codepoint, x + pos.x_offset * em, pos.y_offset * em))
            x += pos.x_advance * em
            last_of_cluster = i + 1 == len(infos) or infos[i + 1].cluster != info.cluster
            if spaced and last_of_cluster and pos.x_advance:
                x += tracking
    if tracking and glyphs:
        x -= tracking            # no trailing gap after the last letter
    return Line(glyphs, max(x, 0.0))


def unprintable(chars: list[str], what: str) -> SkyprintError:
    shown = " ".join(chars[:8])
    return SkyprintError(
        f"I don't have a font that can print {shown} in the {what}.",
        "Take those characters out, or write them another way. The built-in fonts cover Latin, Greek, Cyrillic, "
        "Devanagari, Arabic, Hebrew, Thai, Bengali, Tamil and simple emoji. Chinese, Japanese and Korean use a "
        "font from your computer when one is installed.",
    )


def check(text: str, primary: str, what: str) -> None:
    """Raise a friendly error now if this text could not be printed."""
    shape(text, primary, 0.0, what)


def width_in(text: str, primary: str, size_pt: float, tracking: float = 0.0) -> float:
    return shape(text, primary, tracking).width * size_pt / 72.0


def draw(ax, x: float, y: float, text: str, primary: str, size_pt: float, color, tracking: float = 0.0,
         alpha: float = 1.0, zorder: float = 10) -> float:
    """Draw text centred on x with its baseline at y (inches). Returns the width in inches."""
    line = shape(text, primary, tracking)
    scale = size_pt / 72.0
    left = x - line.width * scale / 2
    verts, codes = [], []
    for face, gid, gx, gy in line.glyphs:
        v, c = face.outline(gid)
        if len(v):
            verts.append(v * (scale / face.upem) + (left + gx * scale, y + gy * scale))
            codes.append(c)
    if verts:
        patch = PathPatch(Path(np.concatenate(verts), np.concatenate(codes)), fc=color, ec="none", lw=0,
                          alpha=alpha, zorder=zorder)
        ax.add_patch(patch)
    return line.width * scale
