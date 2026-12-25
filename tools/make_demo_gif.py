"""Build docs/demo.gif: the example command typed in a terminal, its output, then the poster.

    python tools/make_demo_gif.py [--show-time]      (needs Pillow and ffmpeg)

The terminal text is the command's real output, captured when this script runs.
The "done in N s" line is left out unless you pass --show-time, because it
depends on how busy the machine is. Pass it when the machine is idle.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
COMMAND = 'skyprint "2019-06-14 23:00" "Paris, France" --title "The night we met"'
W, H, FPS = 960, 600, 12
BG, BAR, FG, DIM, GREEN, GOLD, PROMPT = "#0f1424", "#1a2138", "#e6e9f2", "#8b93ad", "#8fd6a3", "#f2c879", "#7aa2f7"
MONO_CANDIDATES = [
    "/System/Library/Fonts/Menlo.ttc",
    "/System/Library/Fonts/SFNSMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "C:/Windows/Fonts/consola.ttf",
]


def mono(size: int) -> ImageFont.FreeTypeFont:
    for path in MONO_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    raise SystemExit("No monospace font found; edit MONO_CANDIDATES.")


FONT = mono(19)
SMALL = mono(14)
LINE_H = 31
LEFT, TOP = 34, 78


def real_output(workdir: Path) -> tuple[list[str], Path]:
    args = ["2019-06-14 23:00", "Paris, France", "--title", "The night we met"]
    done = subprocess.run([sys.executable, "-m", "skyprint", *args], cwd=workdir, capture_output=True, text=True,
                          check=True, env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")})
    lines = [ln.rstrip() for ln in done.stdout.splitlines() if ln.strip()]
    return lines, next(workdir.glob("*.png"))


def draw_marker(d: ImageDraw.ImageDraw, x: int, y: int, kind: str) -> None:
    """Draw the star or tick that starts a line (monospace fonts often lack them)."""
    cx, cy = x + 6, y + 12
    if kind == "star":
        d.polygon([(cx, cy - 8), (cx + 2, cy - 2), (cx + 8, cy), (cx + 2, cy + 2),
                   (cx, cy + 8), (cx - 2, cy + 2), (cx - 8, cy), (cx - 2, cy - 2)], fill=GOLD)
    else:
        d.line([(cx - 7, cy), (cx - 2, cy + 6), (cx + 8, cy - 7)], fill=GREEN, width=3)


def terminal(typed: str, lines: list[str], cursor: bool) -> Image.Image:
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 44], fill=BAR)
    for i, colour in enumerate(("#ff5f57", "#febc2e", "#28c840")):
        d.ellipse([18 + i * 22, 15, 32 + i * 22, 29], fill=colour)
    d.text((W / 2, 22), "Terminal", font=SMALL, fill=DIM, anchor="mm")
    d.text((LEFT, TOP), "$", font=FONT, fill=PROMPT)
    x0 = LEFT + 24
    # wrap the command onto a second row if needed
    cols = int((W - x0 - LEFT) // d.textlength("m", font=FONT))
    rows = [typed[i:i + cols] for i in range(0, max(len(typed), 1), cols)] or [""]
    y = TOP
    for row in rows:
        d.text((x0, y), row, font=FONT, fill=FG)
        y += LINE_H
    if cursor:
        cx = x0 + d.textlength(rows[-1], font=FONT)
        d.rectangle([cx + 1, y - LINE_H + 2, cx + 11, y - LINE_H + 24], fill=FG)
    y += 10
    for ln in lines:
        body = ln
        x = LEFT
        if ln.startswith("✦"):
            draw_marker(d, x, y, "star"); body = ln[1:].lstrip(); x += 24
        elif ln.startswith("✔"):
            draw_marker(d, x, y, "tick"); body = ln[1:].lstrip(); x += 24
        else:
            body = ln.strip(); x += 24
        colour = GREEN if ln.startswith("✔") else (DIM if ln.startswith("  ") else FG)
        body = body.replace("×", "x").replace("·", "|")
        size_font = FONT
        while d.textlength(body, font=size_font) > W - x - 20 and size_font.size > 11:
            size_font = mono(size_font.size - 1)
        d.text((x, y + (FONT.size - size_font.size) // 2), body, font=size_font, fill=colour)
        y += LINE_H
    return im


def with_poster(base: Image.Image, poster: Image.Image, t: float) -> Image.Image:
    """Fade and slide the poster in over a dimmed terminal. t runs 0..1."""
    ease = 1 - (1 - t) ** 3
    dim = Image.blend(base, Image.new("RGB", base.size, "#05070f"), 0.78 * ease)
    ph = H - 36
    pw = round(ph * poster.width / poster.height)
    small = poster.resize((pw, ph), Image.LANCZOS)
    x, y = (W - pw) // 2, 18 + round((1 - ease) * 40)
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rectangle([x - 2, y + 6, x + pw + 2, y + ph + 10], fill=(0, 0, 0, round(170 * ease)))
    out = Image.alpha_composite(dim.convert("RGBA"), shadow.filter(ImageFilter.GaussianBlur(14)))
    layer = small.convert("RGBA")
    layer.putalpha(round(255 * ease))
    out.alpha_composite(layer, (x, y))
    return out.convert("RGB")


def main() -> None:
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is needed to assemble the GIF.")
    out = ROOT / "docs" / "demo.gif"
    out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "run").mkdir()
        lines, poster_path = real_output(tmp / "run")
        lines = [re.sub(r"\s+$", "", ln) for ln in lines]
        if "--show-time" not in sys.argv:
            lines = [ln for ln in lines if not ln.strip().startswith("done in")]
        poster = Image.open(poster_path).convert("RGB")
        poster.thumbnail((1200, 1600), Image.LANCZOS)

        frames: list[Image.Image] = []

        def hold(im: Image.Image, seconds: float) -> None:
            frames.extend([im] * max(1, round(seconds * FPS)))

        for i in range(6):                                   # blinking cursor before typing
            hold(terminal("", [], i % 2 == 0), 0.17)
        step = 2                                             # characters per frame
        for n in range(step, len(COMMAND) + step, step):
            frames.append(terminal(COMMAND[:n], [], True))
        hold(terminal(COMMAND, [], True), 0.5)
        hold(terminal(COMMAND, [], False), 0.25)
        pauses = [0.35, 0.35, 0.9, 1.5, 0.5, 0.5]
        for k in range(1, len(lines) + 1):
            hold(terminal(COMMAND, lines[:k], False), pauses[min(k - 1, len(pauses) - 1)])
        final = terminal(COMMAND, lines, False)
        hold(final, 0.9)
        for k in range(1, 9):
            frames.append(with_poster(final, poster, k / 8))
        hold(with_poster(final, poster, 1.0), 4.0)

        fdir = tmp / "frames"
        fdir.mkdir()
        for i, im in enumerate(frames):
            im.save(fdir / f"f{i:04d}.png")
        palette = tmp / "palette.png"
        src = ["-framerate", str(FPS), "-i", str(fdir / "f%04d.png")]
        quiet = ["ffmpeg", "-y", "-loglevel", "error"]
        subprocess.run([*quiet, *src, "-vf", "palettegen=max_colors=200:stats_mode=diff", str(palette)], check=True)
        subprocess.run([*quiet, *src, "-i", str(palette), "-lavfi",
                        "paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle", "-loop", "0", str(out)], check=True)
        print(f"{out.relative_to(ROOT)}: {len(frames) / FPS:.1f}s, {len(frames)} frames, {out.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
