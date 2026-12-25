"""Licence notices, place lookup, old time zones, print output, and the finer points of the sky."""
import io
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from importlib import resources
from pathlib import Path

import numpy as np
import pytest

from skyprint import SkyprintError, sky as sky_module, text
from skyprint.cli import announce_font_setup, build_parser, main, parse_bleed, run
from skyprint.places import resolve_place
from skyprint.render import (Caption, Options, _star_radius_pt, draw_poster, fit_title, planet_radius_pt, save,
                             srgb_profile)
from skyprint.sky import compute_sky, time_of
from skyprint.themes import get_theme
from skyprint.when import fixed_offset, format_offset, get_zone

ROOT = Path(__file__).resolve().parents[1]
DATA = resources.files("skyprint.data")
SMALL = ["--size", "8x10", "--dpi", "72"]
PARIS = (48.8534, 2.3488)


# 1. Licences ------------------------------------------------------------------------------------

def test_the_non_commercial_limit_is_stated_up_front():
    top = "\n".join((ROOT / "README.md").read_text(encoding="utf-8").splitlines()[:14])
    assert "non-commercial" in top and "Credit: ESA" in top
    help_text = build_parser().format_help()
    assert "non-commercial" in help_text and "Credit: ESA" in help_text and "CC BY-NC 3.0 IGO" in help_text


def test_notices_quote_each_source():
    notices = DATA.joinpath("NOTICES.md").read_text(encoding="utf-8")
    for needle in ("CC BY-NC 3.0 IGO", "Credit: ESA", "cosmos.esa.int/web/hipparcos/catalogues",
                   "naif.jpl.nasa.gov/naif/rules.html", "as long as they have not been", "IAU", "Sky &",
                   "Creative Commons Attribution 4.0", "geonames.org", "in the public domain", "9 December 2026"):
        assert needle in " ".join(notices.split()), needle
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Free to use with acknowledgement" not in readme
    assert not re.search(r"DE421[^\n]*Public domain", readme)
    assert readme.startswith("# skyprint")          # nothing but the project itself above the title


def test_every_font_matches_its_name_and_has_its_own_notice():
    from fontTools.ttLib import TTFont

    fonts = DATA.joinpath("fonts")
    with resources.as_file(fonts) as folder:
        files = sorted(Path(folder).glob("*.ttf"))
        assert len(files) == 12
        for f in files:
            names = TTFont(f)["name"]
            style = f.stem.split("-")[1].replace("MediumItalic", "Medium Italic")
            assert names.getDebugName(4).endswith(style), f.name            # no "Light" or "Thin" inside a Medium file
            family = names.getDebugName(16)
            notice = Path(folder) / f"OFL-{family.replace(' ', '')}.txt"
            assert notice.exists(), family
            lines = notice.read_text(encoding="utf-8")
            # that family's own copyright line, not another family's
            assert lines.splitlines()[0].casefold()[:40] == names.getDebugName(0).strip().casefold()[:40]
            assert "SIL Open Font License, Version 1.1" in lines


def test_only_the_latin_constellation_names_are_shipped():
    table = json.loads(DATA.joinpath("constellations.json").read_text(encoding="utf-8"))
    assert len(table) == 88 and all(set(c) == {"latin", "label", "rank", "lines"} for c in table.values())


def test_package_metadata_names_an_author_and_links():
    meta = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "authors = [" in meta and "[project.urls]" in meta and "NOTICES.md" in meta


# 2. Places --------------------------------------------------------------------------------------

@pytest.mark.parametrize("typed, expected", [
    ("Calcutta", "Kolkata, West Bengal, India"),
    ("Victoria", "Melbourne, Victoria, Australia"),
    ("St. Petersburg", "Saint Petersburg, Russia"),
    ("Bali", "Denpasar, Bali, Indonesia"),
    ("Goa", "Mormugao, Goa, India"),
    ("Tuscany", "Florence, Tuscany, Italy"),
    ("St Petersburg, Russia", "Russia"),
    ("Victoria, BC", "Victoria, British Columbia, Canada"),
    ("Toronto, ON", "Toronto, Ontario, Canada"),
    ("Sydney, NSW", "Sydney, New South Wales, Australia"),
    ("Santiago, Spain", "Santiago de Compostela, Galicia, Spain"),
    ("Nepal", "Kathmandu"),
])
def test_place_names_resolve_to_the_place_people_mean(typed, expected):
    place = resolve_place(typed)
    assert place.full_label.endswith(expected) or expected in place.full_label, place.full_label


def test_a_name_is_never_swapped_for_a_longer_one():
    with pytest.raises(SkyprintError) as err:
        resolve_place("Aspen")              # used to become Aspen Hill, Maryland
    assert "coordinates" in err.value.hint
    assert resolve_place("St Ives").full_label.startswith("Saint Ives")     # used to answer 'a place called "St"'


@pytest.mark.parametrize("typed, also", [("Valencia", "Spain"), ("Lalitpur", "Nepal"), ("Queenstown", "coordinates")])
def test_shared_names_say_so_and_show_how_to_choose(typed, also):
    notes = " ".join(resolve_place(typed).notes)
    assert "places match" in notes and also in notes and "after a comma" in notes


def test_the_resolved_place_is_always_printed_in_full(tmp_path):
    log = io.StringIO()
    run(["2019-06-14 23:00", "Valencia", *SMALL, "-o", str(tmp_path / "v.png")], out=log)
    first = log.getvalue().splitlines()[0]
    assert "Valencia, Carabobo, Venezuela" in first and "° N" in first and "° W" in first
    assert "Spain" in log.getvalue()


# 3. Time zones before 1970 ----------------------------------------------------------------------

@pytest.mark.parametrize("zone, moment, offset", [
    ("Europe/Oslo", datetime(1945, 7, 1, 12), "UTC+02:00"),
    ("Europe/Copenhagen", datetime(1945, 7, 1, 12), "UTC+02:00"),
    ("Europe/Amsterdam", datetime(1930, 1, 15, 12), "UTC+00:19:32"),
    ("Europe/Paris", datetime(2019, 6, 14, 12), "UTC+02:00"),
])
def test_bundled_zones_keep_each_places_own_history(zone, moment, offset):
    assert format_offset(moment.replace(tzinfo=get_zone(zone))) == offset


def test_every_city_time_zone_is_in_the_bundle():
    import gzip
    import zipfile

    names = set(zipfile.ZipFile(io.BytesIO(DATA.joinpath("tzdata.zip").read_bytes())).namelist())
    rows = gzip.decompress(DATA.joinpath("cities.tsv.gz").read_bytes()).decode("utf-8").splitlines()
    zones = {r.split("\t")[9] for r in rows[1:]} - {""}
    assert len(zones) > 300 and zones <= names


@pytest.mark.parametrize("typed, hours", [("+02:00", 2), ("UTC+2", 2), ("-0530", -5.5), ("utc", 0), ("GMT-3", -3)])
def test_an_explicit_utc_offset_is_accepted(typed, hours):
    assert fixed_offset(typed).utcoffset(None) == timedelta(hours=hours)
    assert get_zone(typed).utcoffset(None) == timedelta(hours=hours)


def test_old_dates_get_a_caution_and_modern_ones_do_not(tmp_path):
    log = io.StringIO()
    run(["1945-07-01 23:30", "Oslo", *SMALL, "-o", str(tmp_path / "o.png")], out=log)
    assert "caution:" in log.getvalue() and "--tz" in log.getvalue() and "UTC+02:00" in log.getvalue()
    log = io.StringIO()
    run(["1945-07-01 23:30", "Oslo", "--tz", "-05:00", *SMALL, "-o", str(tmp_path / "o2.png")], out=log)
    assert "caution:" not in log.getvalue() and "UTC-05:00" in log.getvalue()
    log = io.StringIO()
    run(["2019-06-14 23:00", "Oslo", *SMALL, "-o", str(tmp_path / "o3.png")], out=log)
    assert "caution:" not in log.getvalue()


# 4. Print output --------------------------------------------------------------------------------

def _poster(tmp_path, *extra, name="p"):
    return run(["2019-06-14 23:00", "Paris, France", "--title", "The night we met", "--star-names", "--size", "8x10",
                "-o", str(tmp_path / name), "-q", *extra])


def test_bleed_adds_paper_around_an_unchanged_page(tmp_path):
    from PIL import Image

    plain, = _poster(tmp_path, "--dpi", "100", "--format", "png", name="plain")
    bled, = _poster(tmp_path, "--dpi", "100", "--format", "png", "--bleed", "0.25in", name="bled")
    a, b = np.asarray(Image.open(plain).convert("RGB")), np.asarray(Image.open(bled).convert("RGB"))
    assert a.shape[:2] == (1000, 800) and b.shape[:2] == (1050, 850)
    assert np.abs(a.astype(int) - b[25:-25, 25:-25].astype(int)).mean() < 0.5    # the page itself is the same
    assert (b[:25] == b[0, 0]).all()                                             # the bleed is plain background
    assert parse_bleed("3mm") == pytest.approx(3 / 25.4) and parse_bleed("0.125in") == 0.125 and parse_bleed("0") == 0
    with pytest.raises(SkyprintError):
        parse_bleed("lots")


def test_pdf_has_trim_and_bleed_boxes_a_colour_profile_and_real_fonts(tmp_path):
    pdf, = _poster(tmp_path, "--format", "pdf", "--bleed", "0.125in")
    data = pdf.read_bytes()
    box = lambda name: [float(v) for v in re.search(name + rb" \[([^\]]*)\]", data).group(1).split()]   # noqa: E731
    # 8x10 in is 576 x 720 points; the bleed is rounded to whole pixels (38 px at 300 dpi = 9.12 points).
    assert box(b"/TrimBox") == pytest.approx([9.12, 9.12, 585.12, 729.12], abs=0.01)
    assert box(b"/MediaBox") == pytest.approx([0, 0, 594.24, 738.24], abs=0.01) and box(b"/BleedBox") == box(b"/MediaBox")
    assert b"/OutputIntents" in data and b"/DestOutputProfile" in data and b"sRGB" in data
    assert b"/Type3" not in data and b"/CIDFontType2" in data       # TrueType outlines, not bitmap-style Type 3
    # The sky is stored at the size it prints at (the chart's width at 300 dpi), not enlarged from a small picture.
    from skyprint.render import layout

    across = round(2 * layout(8, 10, 1)["radius"] * 300)
    assert across > 1800 and int(re.search(rb"/Subtype /Image.*?/Width (\d+)", data, re.S).group(1)) == across


def test_png_carries_the_srgb_profile(tmp_path):
    from PIL import Image

    png, = _poster(tmp_path, "--dpi", "72", "--format", "png")
    assert Image.open(png).info.get("icc_profile") == srgb_profile()


def test_vector_files_are_identical_from_run_to_run(tmp_path):
    first = _poster(tmp_path, "--dpi", "72", "--format", "pdf,svg", name="one")
    second = _poster(tmp_path, "--dpi", "72", "--format", "pdf,svg", name="two")
    for a, b in zip(first, second):
        assert a.read_bytes() == b.read_bytes(), a.suffix
    assert b"CreationDate" not in first[0].read_bytes()


# 5. Paths, pipes and the font cache -------------------------------------------------------------

def test_an_unknown_home_folder_is_explained(capsys):
    assert main(["2019-06-14 23:00", "Paris", "-o", "~no-such-user-here/x.png"]) == 2
    err = capsys.readouterr().err
    assert "Traceback" not in err and "no such user" in err


def test_a_closed_pipe_is_not_an_error(tmp_path):
    out = tmp_path / "piped.png"
    code = (f"import subprocess, sys; p = subprocess.Popen([sys.executable, '-m', 'skyprint', '2019-06-14 23:00', 'Paris', "
            f"'--size', '8x10', '--dpi', '72', '-o', {str(out)!r}], stdout=subprocess.PIPE, stderr=subprocess.PIPE); "
            "p.stdout.close(); err = p.stderr.read(); p.wait(); sys.stdout.write(str(p.returncode) + '|' + err.decode())")
    import os

    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=600)
    assert result.stdout == "0|", result.stdout          # exit 0 and nothing on stderr
    assert out.exists()                                  # and the poster was still made


def test_a_read_only_cache_is_explained_without_promising_it_happens_once(monkeypatch, tmp_path):
    import logging
    import tempfile

    import matplotlib

    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    cache = tmp_path / "matplotlib-abc123"
    cache.mkdir()
    monkeypatch.setattr(matplotlib, "get_cachedir", lambda: str(cache))
    said = []
    announce_font_setup(said.append)
    assert len(said) == 1 and "MPLCONFIGDIR" in said[0] and "only once" not in said[0]
    assert logging.getLogger("matplotlib").level >= logging.ERROR      # matplotlib's own wording stays hidden


# 6. Astronomy -----------------------------------------------------------------------------------

# Altitude and azimuth from astropy 7 (ERFA), without refraction, for Paris at 21:00 UT on 14 June.
ASTROPY = {
    2019: {91262: (47.2658, 80.5217), 32349: (-31.3152, 280.5853), 69673: (59.8310, 191.4811)},
    1900: {91262: (47.7463, 81.1919), 32349: (-31.9271, 281.6596), 69673: (60.2689, 193.8770)},
}


@pytest.mark.parametrize("year", [2019, 1900])
def test_positions_agree_with_astropy(monkeypatch, year):
    monkeypatch.setattr(sky_module, "REFRACTION", {"temperature_C": 10.0, "pressure_mbar": 0.0})   # no air
    sky = compute_sky(*PARIS, datetime(year, 6, 14, 21, 0, tzinfo=timezone.utc), mag_limit=1.5)
    for hip, (alt, az) in ASTROPY[year].items():
        i = int(np.flatnonzero(sky.star_hip == hip)[0])
        # 1900 used to be about 0.17 degrees out, because the clock time was read as modern UTC.
        assert sky.star_alt[i] == pytest.approx(alt, abs=0.01)
        assert (sky.star_az[i] - az) * np.cos(np.radians(alt)) == pytest.approx(0, abs=0.01)


def test_clock_times_before_1972_are_read_as_ut1():
    old = time_of(datetime(1900, 6, 14, 21, 0, tzinfo=timezone.utc))
    assert old.ut1 % 1 == pytest.approx(0.375, abs=1e-8)          # 21:00 is 0.375 of a day past noon
    new = time_of(datetime(2019, 6, 14, 21, 0, tzinfo=timezone.utc))
    assert new.utc_strftime("%H:%M:%S") == "21:00:00"


def test_refraction_lifts_things_near_the_horizon(monkeypatch):
    when = datetime(2019, 6, 14, 21, 0, tzinfo=timezone.utc)
    with_air = compute_sky(*PARIS, when)
    monkeypatch.setattr(sky_module, "REFRACTION", {"temperature_C": 10.0, "pressure_mbar": 0.0})
    without = compute_sky(*PARIS, when)
    lift = with_air.star_alt - without.star_alt
    low = (without.star_alt > 0) & (without.star_alt < 1)
    high = without.star_alt > 60
    assert low.sum() > 5 and 0.3 < lift[low].mean() < 0.6      # about half a degree at the horizon
    assert np.abs(lift[high]).max() < 0.02                     # and next to nothing overhead


def _moon_just_risen():
    """A moment when the Moon is between 0.1 and 0.9 degrees up."""
    when = datetime(2019, 6, 14, 12, 0, tzinfo=timezone.utc)
    for _ in range(24 * 30):
        sky = compute_sky(*PARIS, when, mag_limit=2)
        if 0.1 < sky.moon.alt < 0.9:
            return sky
        when += timedelta(minutes=2)
    raise AssertionError("no such moment found")


def test_a_body_just_above_the_horizon_is_drawn():
    sky = _moon_just_risen()
    fig = draw_poster(sky, get_theme("midnight"), Caption(place="Paris"), 8, 10, Options(dpi=72))
    assert "Moon" in fig.bodies_drawn                          # used to vanish below 1 degree


def test_hiding_planets_leaves_the_sun_and_the_sun_has_its_own_switch():
    noon = compute_sky(*PARIS, datetime(2019, 6, 14, 11, 0, tzinfo=timezone.utc), mag_limit=2)
    theme, caption = get_theme("midnight"), Caption(place="Paris")
    drawn = draw_poster(noon, theme, caption, 8, 10, Options(dpi=72, planets=False)).bodies_drawn
    assert "Sun" in drawn and not {"Mercury", "Venus", "Mars", "Jupiter", "Saturn"} & set(drawn)
    assert "Sun" not in draw_poster(noon, theme, caption, 8, 10, Options(dpi=72, sun=False)).bodies_drawn
    assert "--no-sun" in build_parser().format_help()


def test_planets_are_sized_by_brightness():
    sirius = float(_star_radius_pt(np.array([-1.46]), 1.0)[0])
    assert planet_radius_pt(-4.4, 1.0) > planet_radius_pt(-2.5, 1.0) > sirius      # Venus > Jupiter > Sirius
    assert planet_radius_pt(1.2, 1.0) < planet_radius_pt(-2.5, 1.0)                 # faint Mars or Saturn is smaller
    sky = compute_sky(*PARIS, datetime(2019, 6, 14, 21, 0, tzinfo=timezone.utc), mag_limit=2)
    radii = draw_poster(sky, get_theme("midnight"), Caption(place="Paris"), 8, 10, Options(dpi=72)).planet_radii_pt
    mags = {p.name: p.magnitude for p in sky.planets}
    names = sorted(radii, key=mags.get)
    assert [radii[n] for n in names] == sorted(radii.values(), reverse=True)


# 7. Text and layout -----------------------------------------------------------------------------

def test_a_long_title_wraps_before_it_shrinks():
    long_title = "A very long title that goes on and on about the night that we met in the city"
    lines, size = fit_title(long_title, 6.0, 30.0)
    assert len(lines) in (2, 3) and " ".join(lines) == long_title
    assert size >= 0.55 * 30.0
    assert fit_title("The night we met", 6.0, 30.0) == (["The night we met"], 30.0)


def test_an_absurdly_long_title_is_refused_with_advice(capsys):
    assert main(["2019-06-14 23:00", "Paris", "--title", "word " * 60, *SMALL]) == 2
    err = capsys.readouterr().err
    assert "too long" in err and r"\n" in err and "Traceback" not in err


def test_line_breaks_in_titles_are_kept_and_never_glue_words():
    assert text.title_lines("Emma & Jack\nParis") == "Emma & Jack\nParis"
    assert text.title_lines(r"Emma & Jack\nParis") == "Emma & Jack\nParis"      # typed backslash-n
    assert text.clean("Our\nbackyard\tat night") == "Our backyard at night"   # elsewhere a break becomes a space
    assert fit_title("Emma & Jack\nParis", 6.0, 30.0)[0] == ["Emma & Jack", "Paris"]


def test_small_formats_keep_labels_readable_and_off_the_stars():
    when = datetime(2021, 9, 4, 20, 45, tzinfo=get_zone("America/Chicago"))
    sky = compute_sky(30.2672, -97.7431, when)
    dpi = 300
    fig = draw_poster(sky, get_theme("dusk"), Caption("Emma & Jack", "Austin, Texas", "", "4 September 2021"),
                      4.3, 9.32, Options(dpi=dpi))
    assert fig.name_boxes
    for x, y, half_w, half_h in fig.name_boxes:
        assert half_h / 0.9 * dpi >= 14.9                      # constellation names are at least 15 pixels tall
        for ox, oy, ow, oh in fig.label_obstacles:
            assert abs(x - ox) >= half_w + ow or abs(y - oy) >= half_h + oh
    # Labels of bodies that sit close together do not cover each other.
    boxes = fig.body_label_boxes
    for i, (x, y, w, h) in enumerate(boxes):
        for ox, oy, ow, oh in boxes[i + 1:]:
            assert abs(x - ox) >= w + ow or abs(y - oy) >= h + oh


def test_replacing_a_file_is_mentioned(tmp_path):
    out = tmp_path / "again.png"
    args = ["2019-06-14 23:00", "Paris", *SMALL, "-o", str(out)]
    log = io.StringIO()
    run(args, out=log)
    assert "replaced" not in log.getvalue()
    log = io.StringIO()
    run(args, out=log)
    assert "replaced the file that was there" in log.getvalue()


def test_borrowing_a_system_font_is_reported(tmp_path):
    log = io.StringIO()
    try:
        run(["2019-06-14 23:00", "Paris", "--title", "星空", *SMALL, "-o", str(tmp_path / "cjk.png")], out=log)
    except SkyprintError:
        pytest.skip("this computer has no font for Chinese")
    assert "from this computer" in log.getvalue() and "licence" in log.getvalue()
    log = io.StringIO()
    run(["2019-06-14 23:00", "Paris", "--title", "Étoiles", *SMALL, "-o", str(tmp_path / "latin.png")], out=log)
    assert "from this computer" not in log.getvalue()
