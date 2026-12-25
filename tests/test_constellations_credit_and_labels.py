"""Constellation data, the ESA credit line, package licence metadata, and label placement."""
import io
import json
import re
import sys
from datetime import datetime
from importlib import resources
from pathlib import Path

import numpy as np
import pytest

from skyprint.cli import build_parser, main, run
from skyprint.places import resolve_place
from skyprint.render import CREDIT_LINE, Caption, Options, draw_poster
from skyprint.sky import compute_sky
from skyprint.themes import get_theme
from skyprint.when import get_zone

ROOT = Path(__file__).resolve().parents[1]
DATA = resources.files("skyprint.data")
SMALL = ["--size", "8x10", "--dpi", "72"]
PARIS = (48.8534, 2.3488)


# 1. Serpens -------------------------------------------------------------------------------------

def test_all_88_constellations_have_lines_and_serpens_has_both_halves():
    table = json.loads(DATA.joinpath("constellations.json").read_text(encoding="utf-8"))
    assert len(table) == 88
    assert all(c["lines"] and all(len(seg) >= 2 for seg in c["lines"]) for c in table.values())
    assert len({c["latin"] for c in table.values()}) == 88
    serpens = table["Ser"]
    assert serpens["latin"] == "Serpens"
    points = np.array([pt for seg in serpens["lines"] for pt in seg])
    # Head (Caput, around RA 236) and tail (Cauda, around RA 275) are both there...
    assert (points[:, 0] < 245).any() and (points[:, 0] > 265).any()
    # ...and the head's figure passes through Alpha Serpentis (Unukalhai, RA 236.07, Dec +6.43).
    assert np.hypot(points[:, 0] - 236.07, points[:, 1] - 6.43).min() < 0.05


def test_the_builder_merges_features_that_share_an_id(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "tools"))
    import build_data

    def feature(fid, name, lon, lat):
        return {"id": fid, "properties": {"name": name, "rank": "3"}, "geometry": {"coordinates": [lon, lat]}}

    def figure(fid, *segments):
        return {"id": fid, "geometry": {"coordinates": [list(map(list, seg)) for seg in segments]}}

    raw, out = tmp_path / "raw", tmp_path / "out"
    raw.mkdir(); out.mkdir()
    (raw / "constellations.json").write_text(json.dumps({"features": [
        feature("Ser", "Serpens Caput", -127.5, 5), feature("Ser", "Serpens Cauda", -79.5, 3), feature("Lyr", "Lyra", -80, 36)]}))
    (raw / "constellations.lines.json").write_text(json.dumps({"features": [
        figure("Ser", [(-124, 6), (-123, 10)]), figure("Ser", [(-84, -3), (-76, 4)], [(-76, 4), (-75, 5)]),
        figure("Lyr", [(-81, 38), (-78, 33)])]}))
    monkeypatch.setattr(build_data, "OUT", out)
    assert build_data.build_constellations(raw) == 2
    built = json.loads((out / "constellations.json").read_text())
    assert built["Ser"]["latin"] == "Serpens" and len(built["Ser"]["lines"]) == 3     # 1 + 2, nothing overwritten
    assert built["Ser"]["label"] == [232.5, 5]                                        # labelled at the head
    assert built["Lyr"]["latin"] == "Lyra" and len(built["Lyr"]["lines"]) == 1


# 2. Catalogue licence: metadata and the credit line ---------------------------------------------

def test_package_is_not_presented_as_plain_mit():
    meta = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    licence = re.search(r'^license = "(.*)"$', meta, re.M).group(1)
    assert licence.startswith("MIT AND ") and "CC-BY-NC-3.0-IGO" in licence
    description = re.search(r'^description = "(.*)"$', meta, re.M).group(1)
    assert "non-commercial" in description and "CC BY-NC 3.0 IGO" in description
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "not plain MIT" in readme and licence in readme


def test_notices_record_each_rejected_catalogue():
    notices = " ".join(DATA.joinpath("NOTICES.md").read_text(encoding="utf-8").split())
    for needle in ("Yale Bright Star Catalogue", "solely for the purposes of scientific research", "SKY2000", "SAO Star Catalog",
                   "FK5", "Hipparcos, the New Reduction", "Tycho-2", "Gaia DR3", "HYG database", "License: CC-BY-NC-3.0 IGO"):
        assert needle in notices, needle


def test_posters_carry_the_esa_credit_unless_switched_off(tmp_path):
    from PIL import Image

    assert "Credit: ESA" in CREDIT_LINE and "Hipparcos" in CREDIT_LINE
    sky = compute_sky(*PARIS, datetime(2019, 6, 14, 23, 0, tzinfo=get_zone("Europe/Paris")), mag_limit=3)
    theme, caption = get_theme("midnight"), Caption("The night we met", "Paris, France", "", "14 June 2019")
    assert draw_poster(sky, theme, caption, 8, 10, Options(dpi=72)).credit_text == CREDIT_LINE
    assert draw_poster(sky, theme, caption, 8, 10, Options(dpi=72, credit=False)).credit_text == ""
    args = ["2019-06-14 23:00", "Paris, France", "--size", "8x10", "--dpi", "150", "-q"]
    with_credit, = run([*args, "-o", str(tmp_path / "a.png")])
    without, = run([*args, "--no-credit", "-o", str(tmp_path / "b.png")])
    a, b = (np.asarray(Image.open(p).convert("L")).astype(int) for p in (with_credit, without))
    foot = slice(int(0.96 * a.shape[0]), int(0.995 * a.shape[0]))
    assert np.abs(a[foot] - b[foot]).max() > 40            # there is lettering at the foot with the credit on
    assert (b[foot] == b[foot][0, 0]).all()                # and plain paper with it off
    assert (a[: foot.start] == b[: foot.start]).all()      # nothing else moves
    assert "--no-credit" in build_parser().format_help()


# 3. Smaller things ------------------------------------------------------------------------------

@pytest.mark.parametrize("when", ["2019-08-10 23:00", "2019-06-14 23:00", "2019-12-20 22:00"])
def test_star_names_do_not_sit_on_constellation_names(when):
    moment = datetime.strptime(when, "%Y-%m-%d %H:%M").replace(tzinfo=get_zone("Europe/Paris"))
    fig = draw_poster(compute_sky(*PARIS, moment), get_theme("midnight"), Caption(place="Paris"), 18, 24,
                      Options(dpi=72, star_names=True))
    assert len(fig.star_label_boxes) >= 5 and fig.name_boxes
    for name, x, y, half_w, half_h, _clashes in fig.star_label_boxes:
        for ox, oy, ow, oh in fig.name_boxes:
            assert abs(x - ox) >= half_w + ow or abs(y - oy) >= half_h + oh, name      # "Altair" used to cover "AQUILA"


def test_the_title_error_gives_the_same_limit_as_the_readme(capsys):
    assert main(["2019-06-14 23:00", "Paris, France", "--title", "word " * 60, *SMALL]) == 2
    err = capsys.readouterr().err
    assert "120 characters or fewer" in err and "60 characters" not in err
    assert "120 characters" in (ROOT / "README.md").read_text(encoding="utf-8")


def test_pdf_output_intent_matches_what_the_readme_claims(tmp_path):
    pdf, = run(["2019-06-14 23:00", "Paris, France", *SMALL, "--format", "pdf", "-o", str(tmp_path / "p"), "-q"])
    data = pdf.read_bytes()
    assert b"/GTS_PDFA1" in data and b"GTS_PDFX" not in data
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "GTS_PDFA1" in readme and "do not claim to be PDF/X or PDF/A" in readme


def test_the_source_archive_includes_the_readme_images():
    meta = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    included = re.search(r"\[tool\.hatch\.build\.targets\.sdist\]\ninclude = \[(.*)\]", meta).group(1)
    assert '"docs"' in included and '"examples"' in included
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for image in re.findall(r'(?:src="|\]\()((?:docs|examples)/[^")]+)', readme):
        assert (ROOT / image).is_file(), image


@pytest.mark.parametrize("typed, other", [
    ("London", "London, Ontario, Canada"),
    ("Alexandria", "Alexandria, Virginia, United States"),
    ("St. Petersburg", "St. Petersburg, Florida, United States"),
    ("Valencia", "Valencia, Spain"),
])
def test_every_shared_name_gets_the_same_note(typed, other):
    notes = " ".join(resolve_place(typed).notes)
    assert "places match" in notes and other in notes and "after a comma" in notes


def test_a_name_that_is_unique_or_qualified_gets_no_note():
    assert resolve_place("Kathmandu").notes == ()
    assert resolve_place("London, England").notes == ()
    assert resolve_place("Paris, France").notes == ()


def test_a_title_of_exactly_the_limit_is_accepted_and_one_more_is_refused():
    from skyprint import SkyprintError
    from skyprint.render import TITLE_MAX_CHARS, fit_title

    exact = " ".join(["word"] * 24)                      # 24 words and 23 spaces
    assert len(exact) == 119 and TITLE_MAX_CHARS == 120
    lines, _size = fit_title(exact + "s", 12.0, 20.0)    # 120 characters: accepted
    assert sum(len(ln) for ln in lines) + len(lines) - 1 == 120
    with pytest.raises(SkyprintError) as err:
        fit_title(exact + "ss", 12.0, 20.0)              # 121: refused
    assert "120 characters or fewer" in err.value.hint


# Constellations whose brightest star is of first magnitude and sits near where the name is printed.
HOSTS = {"Aquila", "Lyra", "Cygnus", "Bootes", "Scorpius", "Virgo", "Leo", "Taurus", "Orion", "Canis Major",
         "Canis Minor", "Auriga", "Gemini", "Piscis Austrinus", "Centaurus", "Crux", "Carina", "Eridanus"}


@pytest.mark.parametrize("size", [(18, 24), (8.27, 11.69), (8, 10)])
@pytest.mark.parametrize("place, month", [((48.8534, 2.3488, "Europe/Paris"), 8), ((48.8534, 2.3488, "Europe/Paris"), 1),
                                          ((-33.87, 151.21, "Australia/Sydney"), 4)])
def test_a_bright_star_does_not_cost_its_constellation_its_name(size, place, month):
    # Paris on an August evening: Altair sits right where "AQUILA" would be printed.
    from skyprint.render import layout, name_rank_limit

    lat, lon, zone = place
    sky = compute_sky(lat, lon, datetime(2019, month, 10, 23, 0, tzinfo=get_zone(zone)))
    limit = name_rank_limit(layout(*size, 0)["u"])
    for star_names in (False, True):
        fig = draw_poster(sky, get_theme("midnight"), Caption(place="P"), *size, Options(dpi=300, star_names=star_names))
        assert not HOSTS & set(fig.names_crowded_out), (size, star_names)
        if size == (18, 24) and month == 8 and lat > 0:
            assert {"Aquila", "Lyra", "Cygnus"} <= set(fig.constellation_names) and limit == 3
        # A name that moved still clears every star and label it was moved away from.
        for x, y, half_w, half_h in fig.name_boxes:
            for ox, oy, ow, oh in fig.label_obstacles:
                assert abs(x - ox) >= half_w + ow or abs(y - oy) >= half_h + oh
        # And no star's own label covers a constellation name.
        for name, x, y, half_w, half_h, _clashes in fig.star_label_boxes:
            for ox, oy, ow, oh in fig.name_boxes:
                assert abs(x - ox) >= half_w + ow or abs(y - oy) >= half_h + oh, name
