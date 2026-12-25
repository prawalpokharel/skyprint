"""Command line: skyprint "2019-06-14 21:30" "Paris, France" --title "The night we met"."""
from __future__ import annotations

import argparse
import re
import sys
import time
import unicodedata
from pathlib import Path

from . import SkyprintError, __version__
from .themes import DEFAULT_SIZE, DEFAULT_THEME, SIZES, THEMES, get_theme, parse_size, pixels

FORMATS = ("png", "svg", "pdf")

EXAMPLES = """\
examples:
  skyprint "2019-06-14 21:30" "Paris, France" --title "The night we met"
  skyprint "1 January 2000 00:00" "New York" --theme ink --size a3
  skyprint tonight "27.7172,85.3240" --theme blueprint --format png,pdf
  skyprint "2022-12-08 22:00" "-33.8688,151.2093" --title "Sydney"
  skyprint "2021-09-04 20:15" "Austin, TX" --size phone -o wallpaper.png

run "skyprint --themes" or "skyprint --sizes" to see the choices.

personal use only:
  the star positions come from ESA's Hipparcos Catalogue (Credit: ESA), which
  ESA licenses for non-commercial use (CC BY-NC 3.0 IGO). Make posters for
  yourself and as gifts. Selling them needs ESA's permission first.
  The README lists every data source and its terms.
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="skyprint",
        description="Make a poster of the night sky for any date, time and place, sized for printing. Runs offline. "
                    "For personal, non-commercial use (see the note at the end).",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("when", nargs="?", help='date and local time, e.g. "2019-06-14 21:30" (or "now", "tonight")')
    p.add_argument("place", nargs="?", help='city like "Paris, France", or coordinates like "48.8566,2.3522"')
    p.add_argument("-t", "--title", default="", help='headline under the chart, e.g. "The night we met"')
    p.add_argument("--place-label", default=None, help='text to print instead of the place name, e.g. "Our backyard"')
    p.add_argument("--theme", default=DEFAULT_THEME, help=f"colour theme (default {DEFAULT_THEME}); see --themes")
    p.add_argument("--size", default=DEFAULT_SIZE, help=f'paper size (default {DEFAULT_SIZE}); a preset or e.g. "16x20", "50x70cm"')
    p.add_argument("--dpi", type=int, default=300, help="print resolution (default 300)")
    p.add_argument("-o", "--output", default=None, help="file or folder to save to (default: a name made from the title and date)")
    p.add_argument("--format", default=None, help="png, svg, pdf, or several separated by commas (default png)")
    p.add_argument("--tz", default=None, help='timezone of the time you typed, e.g. "Europe/Paris", or an offset from UTC like "+02:00" '
                                               "(normally worked out from the place)")
    p.add_argument("--bleed", default="0", help='extra background past the trim edge for a print shop, e.g. "0.125in" or "3mm" (default none)')
    p.add_argument("--later", action="store_true", help="when the clocks went back and your time happened twice, use the second one")
    p.add_argument("--24h", dest="twenty_four", action="store_true", help="print the time as 21:30 rather than 9:30 PM")
    p.add_argument("--no-time", action="store_true", help="leave the time of day off the caption")
    p.add_argument("--no-lines", action="store_true", help="hide constellation lines")
    p.add_argument("--no-names", action="store_true", help="hide constellation names")
    p.add_argument("--star-names", action="store_true", help="label the brightest stars")
    p.add_argument("--no-milky-way", action="store_true", help="hide the Milky Way band")
    p.add_argument("--no-planets", action="store_true", help="hide the planets")
    p.add_argument("--no-sun", action="store_true", help="hide the Sun (it is only drawn when it is above the horizon)")
    p.add_argument("--no-moon", action="store_true", help="hide the Moon")
    p.add_argument("--no-credit", action="store_true",
                   help='leave the small "Credit: ESA" line off the poster. ESA asks for this credit wherever its '
                        "star data is used, so keep it on anything you share")
    p.add_argument("--mag-limit", type=float, default=6.0, help="faintest stars to draw (default 6.0, the naked-eye limit; max 6.5)")
    p.add_argument("--themes", action="store_true", help="list the themes and exit")
    p.add_argument("--sizes", action="store_true", help="list the size presets and exit")
    p.add_argument("-q", "--quiet", action="store_true", help="print nothing but errors")
    p.add_argument("--version", action="version", version=f"skyprint {__version__}")
    return p


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:60]


_NEGATIVE_OFFSET = re.compile(r"^[-−]\d{1,2}(?::?\d{2}){0,2}$")
_NEGATIVE_COORDS = re.compile(r"^-\s*\d+(?:\.\d+)?\s*°?\s*[NSns]?\s*[,;\s]\s*[+-]?\s*\d+(?:\.\d+)?\s*°?\s*[EWew]?\s*$")


def protect_negative_coordinates(argv: list[str]) -> list[str]:
    """Let "-33.8688,151.2093" through as a place. Without this the leading minus reads as an option."""
    fixed = []
    for i, a in enumerate(argv):
        after_tz = i > 0 and argv[i - 1] == "--tz" and _NEGATIVE_OFFSET.match(a)     # --tz -05:00
        fixed.append(" " + a if _NEGATIVE_COORDS.match(a) or after_tz else a)
    return fixed


def parse_bleed(text: str) -> float:
    """'0.125in', '3mm', '0.3cm' or a bare number of inches, as inches."""
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(in|inch|inches|\"|mm|cm)?\s*$", text.lower())
    if not m:
        raise SkyprintError(f'I couldn\'t read the bleed "{text}".', 'Write it like --bleed 0.125in or --bleed 3mm.')
    value = float(m.group(1)) / {"mm": 25.4, "cm": 2.54}.get(m.group(2) or "in", 1.0)
    if value > 1.0:
        raise SkyprintError("That bleed is larger than an inch.", "Print shops usually ask for 0.125in (3mm).")
    return value


def output_paths(args, title: str, place_label: str, when) -> list[Path]:
    formats: list[str] = []
    if args.format:
        for f in args.format.split(","):
            f = f.strip().lower().lstrip(".")
            if f not in FORMATS:
                raise SkyprintError(f'I can\'t write "{f}" files.', "Choose from png, svg and pdf.")
            if f not in formats:
                formats.append(f)
    default_name = f"{slugify(title) or slugify(place_label) or 'night-sky'}-{when:%Y-%m-%d}"
    args.output = (args.output or "").strip() or None
    try:
        out = Path(args.output).expanduser() if args.output else None
    except RuntimeError:
        raise SkyprintError(
            f'I couldn\'t work out the folder in "{args.output}".',
            'A path starting with "~name" means that user\'s home folder, and there is no such user here. '
            "Try -o ~/Desktop/poster.png",
        ) from None
    if out is not None and (out.is_dir() or args.output.endswith(("/", "\\"))):
        # A folder was given: save inside it under the usual name.
        if not out.is_dir():
            raise SkyprintError(f'The folder "{out}" does not exist.', "Create it first, or choose another place to save.")
        stem = out / default_name
        if not formats:
            formats = ["png"]
    elif out is not None:
        ext = out.suffix.lower().lstrip(".")
        if ext and ext not in FORMATS:
            raise SkyprintError(f'I can\'t write "{out.suffix}" files.', "End the file name with .png, .svg or .pdf.")
        if not formats:
            formats = [ext or "png"]
        stem = out.with_suffix("") if ext else out
        if not stem.name:
            raise SkyprintError(f'"{args.output}" is not a file name I can save to.', 'Try something like -o poster.png')
    else:
        stem = Path(default_name)
        if not formats:
            formats = ["png"]
    paths = [stem.with_name(stem.name + "." + f) for f in formats]
    for path in paths:
        if not path.parent.exists():
            raise SkyprintError(f'The folder "{path.parent}" does not exist.', "Create it first, or choose another place to save.")
    return paths


def run(argv: list[str] | None = None, out=None) -> list[Path]:
    out = out or sys.stdout
    parser = build_parser()
    args = parser.parse_args(protect_negative_coordinates(sys.argv[1:] if argv is None else list(argv)))

    if args.themes:
        for t in THEMES.values():
            print(f"  {t.name:<10} {t.blurb}", file=out)
        return []
    if args.sizes:
        for name, (w, h, unit) in SIZES.items():
            print(f"  {name:<8} {w:g} × {h:g} {unit}", file=out)
        print('  or your own, like "16x20", "50x70cm" or "1080x1920px"', file=out)
        return []
    if not args.when or not args.place:
        raise SkyprintError(
            "I need a date and a place.",
            'Try:  skyprint "2019-06-14 21:30" "Paris, France" --title "The night we met"',
        )
    if not 72 <= args.dpi <= 1200:
        raise SkyprintError("--dpi should be between 72 and 1200.", "300 is right for printing.")
    if not 1.0 <= args.mag_limit <= 6.5:
        raise SkyprintError("--mag-limit should be between 1 and 6.5.", "6 shows every star you could see by eye on a dark night.")

    def say(msg: str) -> None:
        if args.quiet:
            return
        try:
            print(msg, file=out, flush=True)
        except BrokenPipeError:
            # Whatever was reading our messages has gone (for example "| head"). Carry on quietly.
            args.quiet = True
            _silence_stdout()

    started = time.perf_counter()
    theme = get_theme(args.theme)
    width_in, height_in, size_label = parse_size(args.size, args.dpi)
    bleed_in = round(parse_bleed(args.bleed) * args.dpi) / args.dpi       # a whole number of pixels

    # Imports are delayed so --help and simple mistakes answer instantly.
    from .places import format_coordinates, resolve_place
    from .when import (RELIABLE_FROM_YEAR, format_date, format_offset, format_time, get_zone, parse_when,
                       settle_clock_change, zone_name)

    place = resolve_place(args.place)
    zone = get_zone(args.tz) if args.tz else get_zone(place.tz)
    when, used_default_time = parse_when(args.when, zone)
    when, clock_note = settle_clock_change(when, later=args.later)
    place_label = args.place_label if args.place_label is not None else place.label
    paths = output_paths(args, args.title.replace("\\n", " "), "" if place.from_coordinates else place.label, when)

    say(f"✦ {place.label}" if place.from_coordinates
        else f"✦ {place.full_label}  ({format_coordinates(place.lat, place.lon)})")
    for note in place.notes:
        say(f"  note: {note}")
    say(f"✦ {format_date(when)}, {format_time(when, not args.twenty_four)}  ({format_offset(when)}, {zone_name(zone)})")
    if clock_note:
        say(f"  note: {clock_note}")
    if when.year < RELIABLE_FROM_YEAR and getattr(zone, "key", None):
        say(f"  caution: clock time before {RELIABLE_FROM_YEAR} is less certain. I took {format_offset(when)} for "
            f"{zone.key} from the time zone database. If you know the offset that was in use, "
            'give it yourself, for example --tz "+01:00".')
    if place.tz_note and not args.tz:
        say(f"  note: {place.tz_note}")
    if used_default_time:
        say("  note: no time given, so I used 10:00 PM. Add one like \"21:30\" after the date.")

    announce_font_setup(say)
    from . import text
    from .render import Caption, Options, draw_poster, save
    from .sky import compute_sky

    # Fail now, before any drawing, if part of the caption cannot be printed.
    text.system_fonts_used.clear()
    title = text.title_lines(args.title)
    for part in title.split("\n"):
        text.check(part, text.SERIF, "title")
    text.check(place_label.upper(), text.SANS_MEDIUM, "place name")

    sky = compute_sky(place.lat, place.lon, when, mag_limit=args.mag_limit)
    visible = int(((sky.star_alt > 0)).sum())
    up = [b.name for b in sky.planets if b.alt > 0]
    moon = sky.moon
    moon_text = f"{moon.phase_name}, {moon.fraction_lit * 100:.0f}% lit" + ("" if moon.alt > 0 else " (below the horizon)")
    say(f"✦ {visible:,} stars  ·  Moon: {moon_text}  ·  Planets up: {', '.join(up) if up else 'none'}")
    if sky.sun.alt > -6:
        state = "was up" if sky.sun.alt > 0 else "had only just set"
        say(f"  note: the Sun {state} at that moment, so this is the sky hidden behind the daylight. "
            "Pick a later time for the sky you would have seen.")

    date_line = format_date(when)
    if not args.no_time and not used_default_time:
        date_line += "  ·  " + format_time(when, not args.twenty_four)
    coords = format_coordinates(place.lat, place.lon)
    caption = Caption(
        title=title,
        place=place_label.strip(),
        coordinates="" if (place.from_coordinates and args.place_label is None) else coords,
        date=date_line,
    )
    options = Options(
        constellation_lines=not args.no_lines,
        constellation_names=not args.no_names,
        star_names=args.star_names,
        milky_way=not args.no_milky_way,
        planets=not args.no_planets,
        moon=not args.no_moon,
        sun=not args.no_sun,
        mag_limit=args.mag_limit,
        dpi=args.dpi,
        bleed_in=bleed_in,
        credit=not args.no_credit,
    )
    fig = draw_poster(sky, theme, caption, width_in, height_in, options)
    if text.system_fonts_used:
        say(f"  note: some of your text is in a script skyprint has no font for, so it was drawn with "
            f"{' and '.join(sorted(text.system_fonts_used))} from this computer. Its letter shapes are now part of "
            "the poster, so check that font's licence before sharing the file widely.")
    for path in paths:
        replaced = path.is_file()
        try:
            save(fig, path, args.dpi)
        except OSError as err:
            if path.is_dir():
                reason = "a folder with that name is in the way"
            elif isinstance(err, PermissionError) or err.errno in (13, 30):
                reason = "that location can't be written to"
            else:
                reason = err.strerror or "the file could not be written"
            raise SkyprintError(
                f'I couldn\'t save "{path}": {reason}.',
                "Save somewhere else with -o, for example -o ~/Desktop/poster.png",
            ) from None
        w_px, h_px = pixels(width_in + 2 * bleed_in, height_in + 2 * bleed_in, args.dpi)
        px = f"{w_px:,} × {h_px:,} px, " if path.suffix == ".png" else ""
        extra = f" plus {args.bleed.strip()} bleed on every side" if bleed_in else ""
        say(f"✔ Saved {path}  ({px}{size_label}{extra}, {theme.name} theme)"
            + ("  — replaced the file that was there" if replaced else ""))
    say(f"  done in {time.perf_counter() - started:.1f}s")
    return paths


def announce_font_setup(say) -> None:
    """Matplotlib indexes the computer's fonts the first time it runs. Say so in our own words."""
    import logging
    import tempfile

    logging.getLogger("matplotlib").setLevel(logging.ERROR)      # we explain things in our own words below
    try:
        import matplotlib

        cache = Path(matplotlib.get_cachedir())
        first_time = not any(cache.glob("fontlist-*.json"))
        temporary = cache.name.startswith("matplotlib-") and cache.parent == Path(tempfile.gettempdir())
    except Exception:
        return
    if temporary:
        say("  note: I can't save my font list on this computer (its settings folder is read-only), so each run "
            "starts a little slower. To fix that, set MPLCONFIGDIR to a folder you are allowed to write to.")
    elif first_time:
        say("  first run on this computer: setting up fonts, which takes a little longer. This happens only once.")


def _silence_stdout() -> None:
    """Point standard output at nowhere, so nothing complains about a closed pipe on the way out."""
    import os

    try:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (OSError, ValueError, AttributeError):
        pass


def main(argv: list[str] | None = None) -> int:
    import warnings

    warnings.simplefilter("ignore")      # library chatter is no use to someone making a poster
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        run(argv)
        try:
            sys.stdout.flush()
        except BrokenPipeError:
            _silence_stdout()
        return 0
    except BrokenPipeError:
        _silence_stdout()
        return 0
    except SkyprintError as err:
        print(f"skyprint: {err.message}", file=sys.stderr)
        if err.hint:
            print(f"  {err.hint}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nskyprint: stopped.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
