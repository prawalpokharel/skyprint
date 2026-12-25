"""Draw the poster with matplotlib."""
from __future__ import annotations

import logging
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path

logging.getLogger("matplotlib").setLevel(logging.ERROR)

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib import patheffects  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from matplotlib.colors import to_rgb  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.patches import Circle, Polygon  # noqa: E402
from matplotlib.textpath import TextPath  # noqa: E402
from PIL import Image  # noqa: E402

from . import SkyprintError, text  # noqa: E402
from .sky import BRIGHT_STAR_NAMES, Sky, milky_way_brightness, project  # noqa: E402
from .themes import Theme  # noqa: E402

_fonts = ExitStack()
REFERENCE_RADIUS_IN = 7.2   # chart radius on an 18x24 in poster; all sizes scale from this
SKY_MODEL_PX = 1000         # the Milky Way model is computed on this grid, then smoothed up to print size
SKY_MAX_PX = 6000
TITLE_MIN_SCALE = 0.55      # a title is never shrunk below this fraction of its normal size
TITLE_MAX_LINES = 3
TITLE_MAX_CHARS = 120


@dataclass
class Caption:
    title: str = ""
    place: str = ""
    coordinates: str = ""
    date: str = ""


@dataclass
class Options:
    constellation_lines: bool = True
    constellation_names: bool = True
    star_names: bool = False
    milky_way: bool = True
    planets: bool = True
    moon: bool = True
    sun: bool = True
    compass: bool = True
    mag_limit: float = 6.0
    dpi: int = 300
    bleed_in: float = 0.0       # extra background beyond the trim edge, on every side
    credit: bool = True         # the small line ESA's licence asks for


CREDIT_LINE = "Star data: Hipparcos Catalogue  ·  Credit: ESA"


@lru_cache(maxsize=None)
def font(name: str) -> font_manager.FontProperties:
    path = _fonts.enter_context(resources.as_file(resources.files("skyprint.data").joinpath("fonts", name)))
    return font_manager.FontProperties(fname=str(path))


SERIF_ITALIC, SANS, SANS_MEDIUM = "Cormorant-MediumItalic.ttf", "Jost-Regular.ttf", "Jost-Medium.ttf"


def _text_width_in(words: str, fp, size_pt: float) -> float:
    if not words:
        return 0.0
    return TextPath((0, 0), words, size=size_pt, prop=fp).get_extents().width / 72.0


def _advance_in(ch: str, fp, size_pt: float) -> float:
    # Width of "x<ch>x" minus "xx" gives the advance, including for spaces.
    return _text_width_in(f"x{ch}x", fp, size_pt) - _text_width_in("xx", fp, size_pt)


def tracked_text(ax, x, y, words, fp, size_pt, color, tracking=0.2, alpha=1.0, zorder=10, clip=None, halo=None):
    """Draw centred, letter-spaced text. `tracking` is extra space per letter, in em."""
    extra = tracking * size_pt / 72.0
    widths = [_advance_in(ch, fp, size_pt) for ch in words]
    total = sum(widths) + extra * (len(words) - 1)
    cursor = -total / 2
    for ch, w in zip(words, widths):
        if not ch.isspace():
            t = ax.text(x + cursor + w / 2, y, ch, fontproperties=fp, fontsize=size_pt, color=color, alpha=alpha,
                        ha="center", va="baseline", zorder=zorder)
            if halo:
                t.set_path_effects(halo)
            if clip is not None:
                t.set_clip_path(clip)
        cursor += w + extra
    return total


def _mix(a, b, t: float):
    a3, b3 = np.array(to_rgb(a)), np.array(to_rgb(b))
    return tuple(a3 * (1 - t) + b3 * t)


def _star_radius_pt(mag: np.ndarray, scale: float) -> np.ndarray:
    return scale * np.clip(4.3 * 10 ** (-0.135 * mag), 0.62, 8.5)


def planet_radius_pt(magnitude: float, scale: float) -> float:
    """Planets follow the same brightness scale as stars, so Venus outshines Jupiter, which outshines Sirius."""
    return float(scale * np.clip(4.3 * 10 ** (-0.135 * magnitude), 3.2, 11.0))


def name_rank_limit(u: float) -> int:
    """Small formats have no room for all 88 constellation names: 1 keeps only the best known."""
    return 1 if u < 0.3 else 2 if u < 0.5 else 3


def fit_title(title: str, max_width_in: float, size_pt: float) -> tuple[list[str], float]:
    """Break a title into lines and choose its size.

    Line breaks the user typed are kept. A long single line is wrapped at a space
    before it is shrunk, and it is never shrunk into something unreadable.
    """
    lines = [ln.strip() for ln in title.split("\n") if ln.strip()]
    if not lines:
        return [], size_pt
    if sum(len(ln) for ln in lines) > TITLE_MAX_CHARS:
        raise too_long(title, f"Keep it to {TITLE_MAX_CHARS} characters or fewer.")
    if len(lines) > TITLE_MAX_LINES:
        raise too_long(title, f"Use at most {TITLE_MAX_LINES} lines.")

    def widest(parts: list[str]) -> float:
        return max(text.width_in(p, text.SERIF, size_pt) for p in parts)

    while widest(lines) > max_width_in and len(lines) < TITLE_MAX_LINES:
        # Split the widest line at the space nearest its middle.
        i = max(range(len(lines)), key=lambda k: text.width_in(lines[k], text.SERIF, size_pt))
        words = lines[i].split(" ")
        if len(words) < 2:
            break
        cuts = range(1, len(words))
        best = min(cuts, key=lambda c: abs(len(" ".join(words[:c])) - len(" ".join(words[c:]))))
        lines[i:i + 1] = [" ".join(words[:best]), " ".join(words[best:])]
    scale = min(1.0, max_width_in / widest(lines))
    if scale < TITLE_MIN_SCALE:
        raise too_long(title, "It has a line too wide for this paper size. Shorten it or use a wider size.")
    return lines, size_pt * scale


def too_long(title: str, advice: str) -> SkyprintError:
    return SkyprintError(
        f"That title is too long to print at a readable size ({len(title)} characters).",
        f"{advice} Long titles are wrapped onto up to {TITLE_MAX_LINES} lines for you, or choose the breaks "
        r'yourself by typing \n where a line should end, for example --title "Emma & Jack\nParis, 14 June 2019".',
    )


def layout(width_in: float, height_in: float, title_lines: int) -> dict:
    """Place the chart and the caption block on the page."""
    caption_units = (3.55 if title_lines else 2.45) + 0.86 * max(0, title_lines - 1)   # in units of u inches
    k = 2.18 + (0.75 + caption_units) / REFERENCE_RADIUS_IN
    radius = min(0.40 * width_in, 0.86 * height_in / k)
    u = radius / REFERENCE_RADIUS_IN
    block = k * radius
    top = (height_in - block) / 2 * 0.92
    cy = height_in - top - 1.09 * radius
    caption_top = cy - 1.09 * radius - 0.75 * u
    return {"radius": radius, "u": u, "cx": width_in / 2, "cy": cy, "caption_top": caption_top}


def sky_image(sky: Sky, theme: Theme, milky_way: bool, pixels: int) -> np.ndarray:
    """The sky disc (zenith-to-horizon gradient plus the Milky Way glow) as an RGB image.

    The glow is a smooth model, so it is computed on a modest grid and then
    smoothed up to the size it will be printed at. Nothing is left for the
    printer or PDF viewer to enlarge.
    """
    n = SKY_MODEL_PX
    lin = np.linspace(-1, 1, n)
    gx, gy = np.meshgrid(lin, lin[::-1])
    rr = np.clip(np.hypot(gx, gy), 0, 1)[..., None]
    img = np.array(to_rgb(theme.disc_centre)) * (1 - rr ** 1.6) + np.array(to_rgb(theme.disc_edge)) * rr ** 1.6
    if milky_way:
        glow = milky_way_brightness(sky, n)[..., None] * theme.milky_way_alpha
        img = img * (1 - glow) + np.array(to_rgb(theme.milky_way)) * glow
    pixels = int(min(max(pixels, 600), SKY_MAX_PX))
    if pixels > n:
        channels = [
            np.asarray(Image.fromarray(img[..., c].astype(np.float32)).resize((pixels, pixels), Image.BICUBIC))
            for c in range(3)
        ]
        img = np.stack(channels, axis=-1)
    return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)


def draw_poster(sky: Sky, theme: Theme, caption: Caption, width_in: float, height_in: float,
                options: Options | None = None) -> Figure:
    opt = options or Options()
    b = opt.bleed_in
    fig = Figure(figsize=(width_in + 2 * b, height_in + 2 * b), facecolor=theme.page)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([0, 0, 1, 1])
    # Coordinates are inches on the trimmed page; the bleed is extra paper colour outside it.
    ax.set_xlim(-b, width_in + b)
    ax.set_ylim(-b, height_in + b)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.trim_box_in = (b, b, b + width_in, b + height_in)

    title_lines, title_size_ratio = [], 1.0
    max_text_width = 0.84 * width_in
    if caption.title:
        # Size depends on the layout and the layout on the number of lines, so settle the lines first.
        probe = layout(width_in, height_in, 1)
        tu = _text_unit(probe["u"])
        title_lines, _ = fit_title(caption.title, max_text_width, 58.0 * tu)
    lay = layout(width_in, height_in, len(title_lines))
    R, u, cx, cy = lay["radius"], lay["u"], lay["cx"], lay["cy"]
    # Small formats (phones) need marks a little bolder than strict scaling gives.
    su = u ** 0.72 if u < 1 else u
    px = 72.0 / opt.dpi                       # one output pixel, in points

    def to_page(alt, az):
        x, y = project(alt, az)
        return cx + R * x, cy + R * y

    clip = Circle((cx, cy), R, transform=ax.transData)
    disc_mid = _mix(theme.disc_centre, theme.disc_edge, 0.4)
    halo = [patheffects.withStroke(linewidth=max(2.4 * su, 3 * px), foreground=disc_mid, alpha=0.85)]

    # --- sky disc, with the Milky Way blended in --------------------------------
    img = sky_image(sky, theme, opt.milky_way, int(round(2 * R * opt.dpi)))
    im = ax.imshow(img, extent=(cx - R, cx + R, cy - R, cy + R), interpolation="bilinear", zorder=1)
    im.set_clip_path(clip)

    # --- measuring grid (blueprint) ---------------------------------------------
    if theme.grid:
        for alt in (30, 60):
            ax.add_patch(Circle((cx, cy), R * np.tan(np.radians(90 - alt) / 2), fill=False, ec=theme.rim,
                                lw=0.5 * su, alpha=0.35, ls=(0, (4, 4)), zorder=2))
        for az in range(0, 360, 30):
            x0, y0 = to_page(80, az)
            x1, y1 = to_page(0, az)
            ax.plot([x0, x1], [y0, y1], color=theme.rim, lw=0.5 * su, alpha=0.3, zorder=2, solid_capstyle="butt")

    # --- constellation figures ---------------------------------------------------
    if opt.constellation_lines:
        segments = []
        for con in sky.constellations:
            for line in con["lines"]:
                ok = line[:, 0] > -35          # points far below the horizon project to infinity
                x, y = to_page(line[:, 0], line[:, 1])
                for i in range(len(line) - 1):
                    if ok[i] and ok[i + 1] and (line[i, 0] > 0 or line[i + 1, 0] > 0):
                        segments.append([(x[i], y[i]), (x[i + 1], y[i + 1])])
        lc = LineCollection(segments, colors=theme.line, linewidths=0.75 * su, alpha=theme.line_alpha,
                            zorder=3, capstyle="round")
        lc.set_clip_path(clip)
        ax.add_collection(lc)

    # --- stars -------------------------------------------------------------------
    up = (sky.star_alt > -0.5) & (sky.star_mag <= opt.mag_limit)
    mag, bv = sky.star_mag[up], sky.star_bv[up]
    sx, sy = to_page(sky.star_alt[up], sky.star_az[up])
    radius = _star_radius_pt(mag, su)
    base = np.array(to_rgb(theme.star))
    colours = np.tile(base, (len(mag), 1))
    if theme.tint_stars:
        t = np.clip((bv + 0.2) / 1.8, 0, 1)[:, None]
        tint = np.array([0.72, 0.83, 1.0]) * (1 - t) + np.array([1.0, 0.78, 0.58]) * t
        strength = np.clip((4.0 - mag) / 4.0, 0, 1)[:, None] * 0.55
        colours = base * (1 - strength) + tint * strength
    alpha = np.clip(1.25 - 0.09 * mag, 0.55, 1.0)
    rgba = np.concatenate([colours, alpha[:, None]], axis=1)
    bright = mag < 1.6
    dark_sky = float(np.dot(to_rgb(theme.disc_centre), [0.2126, 0.7152, 0.0722])) < 0.5
    if bright.any() and dark_sky:
        glow_rgba = np.concatenate([colours[bright], np.full((bright.sum(), 1), 0.13)], axis=1)
        for grow in (2.6, 1.7):
            g = ax.scatter(sx[bright], sy[bright], s=(2 * radius[bright] * grow) ** 2, c=glow_rgba, linewidths=0, zorder=4)
            g.set_clip_path(clip)
    sc = ax.scatter(sx, sy, s=(2 * radius) ** 2, c=rgba, linewidths=0, zorder=5)
    sc.set_clip_path(clip)

    # --- which bodies are drawn ----------------------------------------------------
    planets = [p for p in sky.planets if opt.planets and p.alt > 0]
    moon = sky.moon if (opt.moon and sky.moon is not None and sky.moon.alt > 0) else None
    sun = sky.sun if (opt.sun and sky.sun is not None and sky.sun.alt > 0) else None
    label_size = max(12.5 * su, 19 * px)
    # Every body's disc, so that no label is put on top of a neighbour (planets often gather near the Sun).
    marks = [(*to_page(p.alt, p.az), (planet_radius_pt(p.magnitude, su) + 3.2 * su) / 72) for p in planets]
    if sun is not None:
        marks.append((*to_page(sun.alt, sun.az), 15 * su / 72))
    if moon is not None:
        marks.append((*to_page(moon.alt, moon.az), 15 * su / 72))
    placed: list[tuple[float, float, float, float]] = []      # boxes of the labels beside stars and bodies
    fig.body_label_boxes = placed
    fig.name_boxes = []
    fig.star_label_boxes = []
    fig.names_crowded_out = []       # names with no free spot near their constellation

    # --- names -------------------------------------------------------------------
    if opt.constellation_names:
        size = max(7.4 * su, 15 * px)
        # Things a name must not sit on: the Moon, planets and their labels, and bright stars.
        boxes: list[tuple[float, float, float, float]] = []
        pad = 0.05 * su
        reach = label_size / 72 * 3.6
        for body in planets + ([moon] if moon else []) + ([sun] if sun else []):
            bx, by = to_page(body.alt, body.az)
            boxes.append((bx, by, reach + 0.25 * su, 0.2 * su))
        star_limit = 2.6 if u < 0.5 else 1.6        # small formats: keep clear of more stars
        for i in np.flatnonzero((sky.star_mag < star_limit) & (sky.star_alt > 0)):
            bx, by = to_page(sky.star_alt[i], sky.star_az[i])
            r_in = _star_radius_pt(sky.star_mag[i], su) / 72 * 1.4
            boxes.append((bx, by, r_in, r_in))
        max_rank = name_rank_limit(u)
        drawn_names: list[str] = []
        fig.label_obstacles = list(boxes)           # kept for inspection and tests
        fp = font(SANS)
        ordered = sorted(sky.constellations, key=lambda c: (c.get("rank", 3), -(c["label"] or (0, 0))[0]))
        for con in ordered:
            if con["label"] is None or con["label"][0] < 9 or con.get("rank", 3) > max_rank:
                continue
            lx, ly = to_page(*con["label"])
            name = con["name"].upper()
            half_w = (sum(_advance_in(ch, fp, size) for ch in name) + 0.22 * size / 72 * (len(name) - 1)) / 2
            half_h = 0.9 * size / 72
            if np.hypot(lx - cx, ly - cy) + half_w > 0.97 * R:
                continue        # would run off the edge of the sky

            def free(x, y):
                return np.hypot(x - cx, y - cy) + half_w <= 0.97 * R and not any(
                    abs(x - bx) < half_w + bw + pad and abs(y - by) < half_h + bh + pad for bx, by, bw, bh in boxes)

            # If a bright star or another label is in the way, slide the name a little (nearest
            # spots first) before giving up on it, so that Altair does not cost Aquila its name.
            step, side = 2.3 * half_h, 0.7 * half_w
            shifts = [(0, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1), (0, -2), (0, 2),
                      (-1, -2), (1, -2), (-1, 2), (1, 2), (-2, 0), (2, 0), (0, -3), (0, 3), (-2, -3), (2, -3), (-2, 3), (2, 3)]
            spot = next(((lx + i * side, ly + k * step) for i, k in shifts if free(lx + i * side, ly + k * step)), None)
            if spot is None:
                fig.names_crowded_out.append(con["name"])
                continue
            lx, ly = spot
            boxes.append((lx, ly, half_w, half_h))
            drawn_names.append(con["name"])
            fig.name_boxes.append((lx, ly, half_w, half_h))
            tracked_text(ax, lx, ly, name, fp, size, theme.line, tracking=0.22,
                         alpha=min(1.0, theme.line_alpha + 0.3), zorder=6, clip=clip, halo=halo)
        fig.constellation_names = drawn_names       # kept for inspection and tests
    if opt.star_names:
        for hip, name in BRIGHT_STAR_NAMES.items():
            i = np.flatnonzero(sky.star_hip == hip)
            if len(i) and sky.star_alt[i[0]] > 4:
                sx0, sy0 = to_page(sky.star_alt[i[0]], sky.star_az[i[0]])
                size = max(10.5 * su, 16 * px)
                off = (_star_radius_pt(sky.star_mag[i[0]], su) + 3 * su) / 72
                half_w = _text_width_in(name, font(SERIF_ITALIC), size) / 2
                half_h = 0.5 * size / 72
                # Try below-right first, then the other corners and sides, and take the spot that
                # covers the fewest constellation names, bodies and other labels ("Altair" on "AQUILA").
                dx, dy = off + half_w, off + half_h
                spots = [(dx, -dy), (dx, dy), (-dx, -dy), (-dx, dy), (dx + off, 0.0), (-dx - off, 0.0),
                         (0.0, -dy - off), (0.0, dy + off)]
                far = 2.6 * half_h      # a second ring, one line further out, for crowded corners
                spots += [(x, y + (far if y >= 0 else -far)) for x, y in spots[:4]] + [(0.0, -dy - off - far), (0.0, dy + off + far)]

                def clashes(lx, ly):
                    if np.hypot(lx - cx, ly - cy) + half_w > 0.99 * R:
                        return 9
                    boxes_hit = sum(1 for ox, oy, ow, oh in fig.name_boxes + placed
                                    if abs(lx - ox) < half_w + ow and abs(ly - oy) < half_h + oh)
                    return boxes_hit + sum(1 for mx, my, mr in marks
                                           if abs(lx - mx) < half_w + mr and abs(ly - my) < half_h + mr)

                ox, oy = min(spots, key=lambda spot: clashes(sx0 + spot[0], sy0 + spot[1]))
                box = (sx0 + ox, sy0 + oy, half_w, half_h)
                if any(abs(box[0] - nx) < half_w + nw and abs(box[1] - ny) < half_h + nh for nx, ny, nw, nh in fig.name_boxes):
                    continue        # nowhere to put it without covering a constellation name: leave it out
                placed.append(box)
                fig.star_label_boxes.append((name, *box, clashes(box[0], box[1]) - 1))     # minus itself
                t = ax.text(box[0], box[1], name, fontproperties=font(SERIF_ITALIC), fontsize=size,
                            color=theme.star, alpha=0.9, ha="center", va="center", zorder=7, clip_path=clip, clip_on=True)
                t.set_path_effects(halo)

    # --- planets, Sun and Moon ----------------------------------------------------
    def label(bx, by, words, offset_pt, colour):
        half_w = _text_width_in(words, font(SERIF_ITALIC), label_size) / 2
        half_h = 0.42 * label_size / 72
        off = offset_pt / 72
        d = np.array([bx - cx, by - cy])
        # Prefer the side facing the middle of the chart near the rim, so labels are never cut off.
        first = -1.0 if np.linalg.norm(d) > 0.72 * R and d[0] > 0 else 1.0
        spots = [(first * (off + half_w), 0.0), (-first * (off + half_w), 0.0),
                 (0.0, -(off + half_h)), (0.0, off + half_h)]

        def clashes(lx, ly):
            if np.hypot(lx - cx, ly - cy) + half_w > 1.0 * R:
                return 2
            hit = sum(1 for mx, my, mr in marks
                      if (mx, my) != (bx, by) and abs(lx - mx) < half_w + mr and abs(ly - my) < half_h + mr)
            return hit + sum(1 for ox, oy, ow, oh in placed if abs(lx - ox) < half_w + ow and abs(ly - oy) < half_h + oh)

        dx, dy = min(spots, key=lambda spot: clashes(bx + spot[0], by + spot[1]))
        placed.append((bx + dx, by + dy, half_w, half_h))
        t = ax.text(bx + dx, by + dy, words, fontproperties=font(SERIF_ITALIC), fontsize=label_size,
                    color=colour, ha="center", va="center", zorder=9)
        t.set_path_effects(halo)

    fig.planet_radii_pt = {}
    for body in planets:
        bx, by = to_page(body.alt, body.az)
        r_pt = planet_radius_pt(body.magnitude, su)
        fig.planet_radii_pt[body.name] = r_pt
        ax.scatter([bx], [by], s=(2 * r_pt * 2.0) ** 2, c=[(*to_rgb(theme.accent), 0.16)], linewidths=0, zorder=7)
        ax.scatter([bx], [by], s=(2 * r_pt) ** 2, c=[theme.accent], linewidths=0, zorder=8)
        ax.add_patch(Circle((bx, by), (r_pt + 3.2 * su) / 72, fill=False, ec=theme.accent, lw=0.7 * su, zorder=8))
        label(bx, by, body.name, r_pt + 7 * su, theme.accent)
    if sun is not None:
        bx, by = to_page(sun.alt, sun.az)
        r_in = 7.5 * su / 72
        ax.add_patch(Circle((bx, by), r_in, fc=theme.accent, ec="none", zorder=8))
        for ang in np.arange(0, 360, 30):
            a = np.radians(ang)
            ax.plot([bx + 1.45 * r_in * np.cos(a), bx + 1.95 * r_in * np.cos(a)],
                    [by + 1.45 * r_in * np.sin(a), by + 1.95 * r_in * np.sin(a)],
                    color=theme.accent, lw=0.9 * su, zorder=8, solid_capstyle="round")
        label(bx, by, "Sun", 20 * su, theme.accent)
    if moon is not None:
        bx, by = to_page(moon.alt, moon.az)
        r_in = 15.0 * su / 72
        ax.add_patch(Circle((bx, by), r_in * 1.9, fc=theme.moon_lit, ec="none", alpha=0.07, zorder=7))
        ax.add_patch(Circle((bx, by), r_in, fc=theme.moon_dark, ec=theme.moon_lit, lw=0.6 * su, zorder=8))
        ax.add_patch(Polygon(moon_lit_outline(moon.fraction_lit, moon.sun_direction, r_in, (bx, by)),
                             closed=True, fc=theme.moon_lit, ec="none", zorder=9))
        label(bx, by, "Moon", 15.0 * su + 7 * su, theme.moon_lit if theme.moon_lit != theme.moon_dark else theme.text)
    fig.bodies_drawn = [p.name for p in planets] + (["Sun"] if sun else []) + (["Moon"] if moon else [])

    # --- horizon ring and compass -------------------------------------------------
    ax.add_patch(Circle((cx, cy), R, fill=False, ec=theme.rim, lw=1.5 * su, zorder=10))
    if opt.compass:
        ax.add_patch(Circle((cx, cy), R * 1.028, fill=False, ec=theme.rim, lw=0.5 * su, alpha=0.8, zorder=10))
        ticks = []
        for az in range(0, 360, 5):
            a = np.radians(az)
            outer = 1.028 if az % 15 else 1.04
            dx, dy = -np.sin(a), np.cos(a)
            ticks.append([(cx + R * dx, cy + R * dy), (cx + R * outer * dx, cy + R * outer * dy)])
        ax.add_collection(LineCollection(ticks, colors=theme.rim, linewidths=0.5 * su, alpha=0.8, zorder=10))
        for letter, az in (("N", 0), ("E", 90), ("S", 180), ("W", 270)):
            a = np.radians(az)
            lx, ly = cx - R * 1.068 * np.sin(a), cy + R * 1.068 * np.cos(a)
            ax.text(lx, ly, letter, fontproperties=font(SANS_MEDIUM), fontsize=max(13 * u ** 0.85, 18 * px),
                    color=theme.rim, ha="center", va="center", zorder=10)

    # --- caption -------------------------------------------------------------------
    draw_caption(ax, caption, title_lines, theme, cx, lay["caption_top"], u, width_in, px)
    fig.credit_text = ""
    if opt.credit:
        # ESA's terms for the Hipparcos Catalogue ask users to acknowledge it with "Credit: ESA".
        fig.credit_text = CREDIT_LINE
        size = max(6.2 * _text_unit(u), 11 * px)
        text.draw(ax, cx, 0.022 * height_in, CREDIT_LINE, text.SANS, size, theme.muted, tracking=0.06, alpha=0.8)
    return fig


def moon_lit_outline(fraction: float, direction: tuple[float, float], radius: float,
                     centre: tuple[float, float]) -> np.ndarray:
    """Outline of the sunlit part of the Moon: the bright limb plus the terminator."""
    phi = np.linspace(-np.pi / 2, np.pi / 2, 60)
    limb = np.stack([np.cos(phi), np.sin(phi)], axis=1)
    c = 1.0 - 2.0 * float(np.clip(fraction, 0, 1))
    terminator = np.stack([c * np.cos(phi[::-1]), np.sin(phi[::-1])], axis=1)
    pts = np.concatenate([limb, terminator]) * radius
    dx, dy = direction
    rot = np.array([[dx, -dy], [dy, dx]])     # local +x axis points at the Sun
    return pts @ rot.T + np.array(centre)


def _text_unit(u: float) -> float:
    return u ** 0.9 if u < 1 else u      # keep small posters readable


def draw_caption(ax, caption: Caption, title_lines: list[str], theme: Theme, cx: float, top: float, u: float,
                 width_in: float, px: float = 0.24) -> None:
    """Title, place, coordinates and date. Drawn by the text module so any script works."""
    tu = _text_unit(u)
    y = top
    max_width = 0.84 * width_in
    if title_lines:
        size = 58.0 * tu
        widest = max(text.width_in(ln, text.SERIF, size) for ln in title_lines)
        if widest > max_width:
            size *= max_width / widest
        y -= 0.62 * tu
        for i, ln in enumerate(title_lines):
            if i:
                y -= 0.86 * tu
            text.draw(ax, cx, y, ln, text.SERIF, size, theme.text)
        y -= 0.48 * tu
        ax.plot([cx - 0.55 * tu, cx + 0.55 * tu], [y, y], color=theme.muted, lw=0.9 * tu, zorder=10,
                solid_capstyle="butt")
        y -= 0.58 * tu
    else:
        y -= 0.35 * tu

    def line(words, face, size, colour, tracking, gap):
        nonlocal y
        if not words:
            return
        w = text.width_in(words, face, size, tracking)
        if w > max_width:
            size *= max_width / w
        text.draw(ax, cx, y, words, face, size, colour, tracking=tracking)
        y -= gap * tu

    big = max(19.0 * tu if title_lines else 26.0 * tu, 30 * px)
    small = max(12.5 * tu, 20 * px)
    line(caption.place.upper(), text.SANS_MEDIUM, big, theme.text, 0.26, 0.47 if title_lines else 0.55)
    line(caption.coordinates.upper(), text.SANS, small, theme.muted, 0.22, 0.36)
    line(caption.date.upper(), text.SANS, small, theme.muted, 0.22, 0.36)


# --- saving ---------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def srgb_profile() -> bytes:
    return resources.files("skyprint.data").joinpath("sRGB-v2-micro.icc").read_bytes()


@contextmanager
def _print_ready_pdf(trim_pt: tuple[float, float, float, float]):
    """Add what a print shop looks for: trim and bleed boxes and an sRGB output intent.

    The intent is the PDF/A kind (GTS_PDFA1), the usual way to say "these RGB
    colours are sRGB". The file does not claim to conform to PDF/A or PDF/X.

    Matplotlib writes only a MediaBox, so the page and catalogue objects are
    completed as they are written.
    """
    from matplotlib.backends import backend_pdf

    original = backend_pdf.PdfFile.writeObject
    Name = backend_pdf.Name

    def write(self, obj, contents):
        if isinstance(contents, dict):
            kind = contents.get("Type")
            if kind == Name("Catalog"):
                self._skyprint_icc = self.reserveObject("sRGB profile")
                contents["OutputIntents"] = [{
                    "Type": Name("OutputIntent"), "S": Name("GTS_PDFA1"),
                    "OutputConditionIdentifier": "sRGB IEC61966-2.1", "Info": "sRGB IEC61966-2.1",
                    "DestOutputProfile": self._skyprint_icc,
                }]
            elif kind == Name("Page"):
                contents["BleedBox"] = list(contents["MediaBox"])
                contents["TrimBox"] = [round(v, 3) for v in trim_pt]
                icc = getattr(self, "_skyprint_icc", None)
                if icc is not None and not getattr(self, "_skyprint_icc_done", False):
                    self._skyprint_icc_done = True
                    self.beginStream(icc.id, None, {"N": 3})
                    self.currentstream.write(srgb_profile())
                    self.endStream()
        return original(self, obj, contents)

    backend_pdf.PdfFile.writeObject = write
    try:
        yield
    finally:
        backend_pdf.PdfFile.writeObject = original


def save(fig: Figure, path: Path, dpi: int) -> None:
    """Write the figure. Output is identical from run to run for the same input."""
    kwargs = {"facecolor": fig.get_facecolor(), "dpi": dpi}
    suffix = path.suffix.lower()
    settings = {"pdf.fonttype": 42, "svg.fonttype": "path", "svg.hashsalt": "skyprint", "pdf.compression": 6}
    with matplotlib.rc_context(settings):
        if suffix == ".png":
            fig.savefig(path, metadata={"Software": "skyprint"},
                        pil_kwargs={"compress_level": 4, "icc_profile": srgb_profile()}, **kwargs)
        elif suffix == ".pdf":
            trim = tuple(72.0 * v for v in getattr(fig, "trim_box_in", (0, 0, *fig.get_size_inches())))
            with _print_ready_pdf(trim):
                fig.savefig(path, metadata={"Creator": "skyprint", "Producer": "skyprint", "CreationDate": None}, **kwargs)
        else:
            fig.savefig(path, metadata={"Creator": "skyprint", "Date": None}, **kwargs)
