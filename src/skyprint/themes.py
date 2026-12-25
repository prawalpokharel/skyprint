"""Colour themes and paper sizes."""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import SkyprintError


@dataclass(frozen=True)
class Theme:
    name: str
    blurb: str
    page: str            # paper colour
    disc_centre: str     # sky colour at the zenith
    disc_edge: str       # sky colour at the horizon
    star: str
    line: str
    milky_way: str
    text: str            # caption colour
    muted: str           # secondary caption colour
    rim: str             # horizon ring, ticks and compass letters
    accent: str          # planets
    moon_lit: str
    moon_dark: str
    line_alpha: float = 0.55
    milky_way_alpha: float = 0.30
    tint_stars: bool = False   # give bright stars a hint of their real colour
    grid: bool = False         # altitude circles and azimuth spokes


THEMES: dict[str, Theme] = {t.name: t for t in [
    Theme("midnight", "deep navy sky, white stars, warm gold planets",
          page="#0b1026", disc_centre="#13204a", disc_edge="#070b1c", star="#ffffff", line="#8fa3d9",
          milky_way="#9db4ff", text="#f2f0e9", muted="#9aa5c7", rim="#c9d2ee", accent="#f2c879",
          moon_lit="#f6f1dd", moon_dark="#2a3560", tint_stars=True),
    Theme("ink", "black ink on warm cream paper",
          page="#f4efe4", disc_centre="#f4efe4", disc_edge="#f4efe4", star="#1c1b19", line="#1c1b19",
          milky_way="#8a7f6a", text="#1c1b19", muted="#6f685c", rim="#1c1b19", accent="#a4502f",
          moon_lit="#1c1b19", moon_dark="#f4efe4", line_alpha=0.38, milky_way_alpha=0.22),
    Theme("classic", "white paper with a midnight-blue sky disc",
          page="#fbfaf7", disc_centre="#16234f", disc_edge="#0a1030", star="#ffffff", line="#93a6dc",
          milky_way="#a9bcff", text="#141b3a", muted="#6b7391", rim="#141b3a", accent="#f2c879",
          moon_lit="#f6f1dd", moon_dark="#2a3560", tint_stars=True),
    Theme("blueprint", "engineer's blueprint with a measuring grid",
          page="#1d4e9e", disc_centre="#1d4e9e", disc_edge="#1a4690", star="#ffffff", line="#cfe0ff",
          milky_way="#cfe0ff", text="#ffffff", muted="#c4d6f7", rim="#ffffff", accent="#ffe28a",
          moon_lit="#ffffff", moon_dark="#2c5cae", line_alpha=0.6, milky_way_alpha=0.16, grid=True),
    Theme("noir", "pure black and white",
          page="#000000", disc_centre="#0c0c0c", disc_edge="#000000", star="#ffffff", line="#bdbdbd",
          milky_way="#ffffff", text="#ffffff", muted="#9a9a9a", rim="#ffffff", accent="#ffffff",
          moon_lit="#ffffff", moon_dark="#2b2b2b", line_alpha=0.45, milky_way_alpha=0.2),
    Theme("dusk", "plum twilight with rose-gold details",
          page="#241429", disc_centre="#4a2550", disc_edge="#1d0f24", star="#fff4ea", line="#e8a9a0",
          milky_way="#ffc3b5", text="#fbe9df", muted="#c79aa6", rim="#f0c4b4", accent="#ffd089",
          moon_lit="#fff1dc", moon_dark="#5a3360", line_alpha=0.5, milky_way_alpha=0.24, tint_stars=True),
    Theme("forest", "dark evergreen with pale mint stars",
          page="#0d2420", disc_centre="#16423a", disc_edge="#081a17", star="#f3fff8", line="#8fd1b6",
          milky_way="#a8f0d2", text="#eef7ee", muted="#8fb5a5", rim="#cfe8dc", accent="#f5d58a",
          moon_lit="#f7f6e4", moon_dark="#245248", line_alpha=0.5, milky_way_alpha=0.22),
]}

DEFAULT_THEME = "midnight"

# name -> (width, height, unit); inches unless noted
SIZES: dict[str, tuple[float, float, str]] = {
    "18x24": (18, 24, "in"),
    "24x36": (24, 36, "in"),
    "12x16": (12, 16, "in"),
    "8x10": (8, 10, "in"),
    "a2": (420, 594, "mm"),
    "a3": (297, 420, "mm"),
    "a4": (210, 297, "mm"),
    "letter": (8.5, 11, "in"),
    "square": (12, 12, "in"),
    "phone": (1290, 2796, "px"),
    "desktop": (3840, 2160, "px"),
}
DEFAULT_SIZE = "18x24"

_CUSTOM = re.compile(r"^(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*(in|cm|mm|px)?$", re.I)


def get_theme(name: str) -> Theme:
    key = name.strip().lower()
    if key not in THEMES:
        raise SkyprintError(
            f'There is no theme called "{name}".',
            "Pick one of: " + ", ".join(THEMES) + ".",
        )
    return THEMES[key]


def pixels(width_in: float, height_in: float, dpi: int) -> tuple[int, int]:
    """The exact pixel size of a saved PNG."""
    return int(width_in * dpi), int(height_in * dpi)


def parse_size(text: str, dpi: int) -> tuple[float, float, str]:
    """Return (width_in, height_in, label) for a preset or a custom 'WxH[unit]'.

    The size is snapped to a whole number of pixels, so what is reported is what is written.
    """
    key = text.strip().lower()
    if key in SIZES:
        w, h, unit = SIZES[key]
    else:
        m = _CUSTOM.match(key)
        if not m:
            raise SkyprintError(
                f'I don\'t understand the size "{text}".',
                "Use a preset (" + ", ".join(SIZES) + ') or your own like "16x20", "50x70cm" or "1080x1920px".',
            )
        w, h, unit = float(m.group(1)), float(m.group(2)), (m.group(3) or "in").lower()
    per_inch = {"in": 1.0, "cm": 2.54, "mm": 25.4, "px": float(dpi)}[unit]
    w_in, h_in = w / per_inch, h / per_inch
    if min(w_in, h_in) * dpi < 300:
        raise SkyprintError("That size is too small to draw a readable poster.", "Try something larger, such as 8x10.")
    if max(w_in, h_in) * dpi > 20000:
        raise SkyprintError(
            "That size is too large to render.",
            "Lower --dpi (150 is fine for very large prints) or pick a smaller size.",
        )
    # The tiny nudge stops floating-point rounding from dropping a pixel when the file is written.
    w_in, h_in = (round(w_in * dpi) + 1e-4) / dpi, (round(h_in * dpi) + 1e-4) / dpi
    return w_in, h_in, f"{w:g}×{h:g} {unit}"
