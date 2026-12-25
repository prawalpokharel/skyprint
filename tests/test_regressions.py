"""One test (or a few) for each bug that has been fixed, so it stays fixed."""
import io
import logging
import os
import struct
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from skyprint import SkyprintError, text
from skyprint.cli import announce_font_setup, main, protect_negative_coordinates, run
from skyprint.render import Caption, draw_poster, name_rank_limit
from skyprint.sky import compute_sky, constellation_table
from skyprint.themes import SIZES, get_theme, parse_size, pixels
from skyprint.when import format_offset, parse_when, settle_clock_change

SMALL = ["--size", "8x10", "--dpi", "72"]
ROOT = Path(__file__).resolve().parents[1]


def png_size(path):
    return struct.unpack(">II", Path(path).read_bytes()[16:24])


# 1. Coordinates that start with a minus sign ---------------------------------------------------

@pytest.mark.parametrize("place, lat_word, lon_word", [
    ("-33.8688,151.2093", "33.8688° S", "151.2093° E"),      # Sydney
    ("-33.45, -70.66", "33.4500° S", "70.6600° W"),          # Santiago
    ("-1.2921 36.8219", "1.2921° S", "36.8219° E"),          # Nairobi, typed with a space
])
def test_southern_coordinates_are_a_place_not_an_option(tmp_path, place, lat_word, lon_word):
    log = io.StringIO()
    out = tmp_path / "south.png"
    run(["2022-12-08 22:00", place, *SMALL, "-o", str(out)], out=log)
    assert out.exists()
    assert lat_word in log.getvalue() and lon_word in log.getvalue()


def test_western_coordinates_and_real_options_still_work(tmp_path, capsys):
    out = tmp_path / "west.png"
    assert main(["2022-12-08 22:00", "40.7,-74", *SMALL, "-q", "-o", str(out)]) == 0
    assert protect_negative_coordinates(["-q", "--dpi", "72", "-o", "x.png"]) == ["-q", "--dpi", "72", "-o", "x.png"]


# 2. Text in other scripts ----------------------------------------------------------------------

def glyph_ids(line):
    return [gid for _face, gid, _x, _y in line.glyphs]


def fonts_used(line):
    return {os.path.basename(face.path) for face, *_ in line.glyphs}


@pytest.mark.parametrize("words, font", [
    ("हाम्रो रात", "NotoSansDevanagari-Medium.ttf"),
    ("काठमाडौं", "NotoSansDevanagari-Medium.ttf"),
    ("Αθήνα", "NotoSans-Medium.ttf"),
    ("ليلة لقائنا", "NotoSansArabic-Medium.ttf"),
    ("שלום עולם", "NotoSansHebrew-Medium.ttf"),
    ("กรุงเทพ", "NotoSansThai-Medium.ttf"),
    ("কলকাতা", "NotoSansBengali-Medium.ttf"),
    ("சென்னை", "NotoSansTamil-Medium.ttf"),
    ("Emma ❤️ Jack 🌙", "NotoEmoji-Regular.ttf"),
])
def test_bundled_fonts_cover_the_main_scripts(words, font, monkeypatch):
    monkeypatch.setattr(text, "USE_SYSTEM_FONTS", False)       # bundled fonts only
    text._system_face_for.cache_clear(); text.shape.cache_clear()
    line = text.shape(words, text.SERIF, 0.0, "title")
    assert font in fonts_used(line)
    assert 0 not in glyph_ids(line)            # glyph 0 is the "missing" box
    assert line.width > 0


def test_devanagari_is_shaped_into_conjuncts():
    # म + ् + र must fuse into one conjunct, so there are fewer glyphs than letters.
    line = text.shape("हाम्रो", text.SERIF)
    assert len(line.glyphs) < len("हाम्रो")


def test_arabic_letters_join_and_run_right_to_left():
    joined = text.shape("ليلة", text.SERIF)
    apart = [text.shape(ch, text.SERIF).glyphs[0][1] for ch in "ليلة"]
    assert glyph_ids(joined) != apart[::-1]            # contextual forms, not the stand-alone letters
    mixed = text.shape("ليلة 2019", text.SERIF)
    arabic_x = [x for face, _g, x, _y in mixed.glyphs if "Arabic" in face.path]
    digit_x = [x for face, _g, x, _y in mixed.glyphs if "Cormorant" in face.path and x > 0 or "Cormorant" in face.path]
    assert max(digit_x) < min(arabic_x)                # the number ends up on the left


def test_latin_caption_keeps_its_own_fonts():
    assert fonts_used(text.shape("The night we met", text.SERIF)) == {"Cormorant-Medium.ttf"}
    assert fonts_used(text.shape("PARIS, FRANCE", text.SANS_MEDIUM, 0.26)) == {"Jost-Medium.ttf"}
    assert text.shape("PARIS", text.SANS, 0.3).width > text.shape("PARIS", text.SANS, 0.0).width


def test_text_no_font_can_print_is_refused_and_nothing_is_saved(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(text, "USE_SYSTEM_FONTS", False)
    text._system_face_for.cache_clear(); text.shape.cache_clear()
    out = tmp_path / "boxes.png"
    code = main(["2019-06-14 23:00", "Paris", "--title", "東京の夜", *SMALL, "-o", str(out)])
    err = capsys.readouterr().err
    assert code == 2
    assert "font that can print" in err and "東" in err and "Traceback" not in err
    assert not out.exists()
    text._system_face_for.cache_clear(); text.shape.cache_clear()


def test_place_label_is_checked_too(tmp_path, capsys):
    code = main(["2019-06-14 23:00", "Paris", "--place-label", "Home \U000F0000", *SMALL, "-o", str(tmp_path / "x.png")])
    assert code == 2 and "place name" in capsys.readouterr().err
    assert not (tmp_path / "x.png").exists()


def test_cjk_uses_a_computer_font_when_there_is_one(tmp_path):
    text._system_face_for.cache_clear(); text.shape.cache_clear()
    try:
        line = text.shape("東京の夜", text.SERIF)
    except SkyprintError:
        pytest.skip("no Chinese/Japanese font installed on this machine")
    assert 0 not in glyph_ids(line) and len(line.glyphs) == 4


def test_nepali_poster_renders_without_warnings(tmp_path):
    out = tmp_path / "nepali.png"
    with warnings.catch_warnings():
        warnings.simplefilter("error")          # any "Glyph missing" warning fails the test
        run(["2022-12-08 22:00", "Kathmandu", "--title", "हाम्रो रात", "--place-label", "काठमाडौं",
             *SMALL, "-o", str(out), "-q"])
    assert out.stat().st_size > 20_000


def test_vector_output_with_other_scripts(tmp_path):
    paths = run(["2022-12-08 22:00", "Kathmandu", "--title", "हाम्रो रात ❤", *SMALL, "--format", "svg,pdf",
                 "-o", str(tmp_path / "v"), "-q"])
    assert all(p.stat().st_size > 10_000 for p in paths)


# 3. Awkward output paths -----------------------------------------------------------------------

def test_output_dot_saves_into_the_current_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    paths = run(["2019-06-14 23:00", "Paris", *SMALL, "-q", "-o", "."])
    assert (tmp_path / "paris-france-2019-06-14.png").exists() and len(paths) == 1


def test_output_folder_named_like_a_file(tmp_path):
    folder = tmp_path / "d.png"
    folder.mkdir()
    run(["2019-06-14 23:00", "Paris", *SMALL, "-q", "-o", str(folder)])
    assert (folder / "paris-france-2019-06-14.png").exists()


def test_folder_in_the_way_is_explained(tmp_path, capsys):
    (tmp_path / "e.png").mkdir()
    assert main(["2019-06-14 23:00", "Paris", *SMALL, "-o", str(tmp_path / "e")]) == 2
    err = capsys.readouterr().err
    assert "folder with that name is in the way" in err and "Traceback" not in err


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root can write anywhere")
def test_unwritable_location_is_explained(tmp_path, capsys):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o555)
    try:
        code = main(["2019-06-14 23:00", "Paris", *SMALL, "-o", str(locked / "x.png")])
    finally:
        locked.chmod(0o755)
    err = capsys.readouterr().err
    assert code == 2 and "couldn't save" in err and "Traceback" not in err


@pytest.mark.parametrize("target, expect", [("missing-folder/x.png", "does not exist"), ("missing-folder/", "does not exist")])
def test_missing_folder_is_explained(tmp_path, monkeypatch, capsys, target, expect):
    monkeypatch.chdir(tmp_path)
    assert main(["2019-06-14 23:00", "Paris", *SMALL, "-o", target]) == 2
    assert expect in capsys.readouterr().err


# 5. Reported pixel size ------------------------------------------------------------------------

@pytest.mark.parametrize("dpi", [72, 100, 150, 300, 600])
def test_every_preset_is_a_whole_number_of_pixels(dpi):
    per_inch = {"in": 1.0, "mm": 25.4, "px": float(dpi)}
    for name, (w, h, unit) in SIZES.items():
        try:
            w_in, h_in, _ = parse_size(name, dpi)
        except SkyprintError:
            continue                            # too small or too large at this dpi
        assert pixels(w_in, h_in, dpi) == (round(w / per_inch[unit] * dpi), round(h / per_inch[unit] * dpi)), name


@pytest.mark.parametrize("size, dpi, expected", [("a3", 100, (1169, 1654)), ("50x70cm", 72, (1417, 1984)), ("a4", 150, (1240, 1754))])
def test_reported_pixels_match_the_file(tmp_path, size, dpi, expected):
    log = io.StringIO()
    out = tmp_path / "metric.png"
    run(["2019-06-14 23:00", "Paris", "--size", size, "--dpi", str(dpi), "-o", str(out)], out=log)
    assert png_size(out) == expected
    assert f"{expected[0]:,} × {expected[1]:,} px" in log.getvalue()


# 6. Date range ---------------------------------------------------------------------------------

@pytest.mark.parametrize("when", ["1899-12-31 22:00", "2053-01-01 00:30", "2053-12-01 22:00"])
def test_dates_outside_the_stated_range_are_refused(when, capsys):
    assert main([when, "Paris", *SMALL]) == 2
    assert "from 1900 to 2052" in capsys.readouterr().err


@pytest.mark.parametrize("when", [datetime(1900, 1, 1, 0, 30), datetime(2052, 12, 31, 23, 30)])
def test_dates_at_the_edges_of_the_range_work(when):
    sky = compute_sky(48.85, 2.35, when.replace(tzinfo=ZoneInfo("Europe/Paris")))
    assert sky.moon is not None


# 7. UTC offsets --------------------------------------------------------------------------------

def test_offsets_are_formatted_properly():
    paris = ZoneInfo("Europe/Paris")
    assert format_offset(datetime(2019, 6, 14, 21, 30, tzinfo=paris)) == "UTC+02:00"
    assert format_offset(datetime(1900, 6, 1, 22, 0, tzinfo=paris)) == "UTC+00:09:21"     # local mean time
    assert format_offset(datetime(2020, 1, 1, tzinfo=ZoneInfo("America/St_Johns"))) == "UTC-03:30"
    assert format_offset(datetime(2020, 1, 1, tzinfo=ZoneInfo("Asia/Kathmandu"))) == "UTC+05:45"
    assert format_offset(datetime(2020, 1, 1, tzinfo=timezone.utc)) == "UTC+00:00"


def test_old_date_prints_a_clean_offset(tmp_path):
    log = io.StringIO()
    run(["1900-06-01 22:00", "Paris", *SMALL, "-o", str(tmp_path / "old.png")], out=log)
    assert "UTC+00:09:21" in log.getvalue() and "0921," not in log.getvalue()


# 8. Daylight-saving changes --------------------------------------------------------------------

def test_time_that_never_existed_moves_forward_with_a_note():
    when, _ = parse_when("2021-03-14 02:30", ZoneInfo("America/New_York"))
    fixed, note = settle_clock_change(when)
    assert (fixed.hour, fixed.minute) == (3, 30) and fixed.utcoffset() == timedelta(hours=-4)
    assert "did not exist" in note and "3:30 AM" in note


def test_time_that_happened_twice_can_be_either():
    when, _ = parse_when("2021-11-07 01:30", ZoneInfo("America/New_York"))
    first, note1 = settle_clock_change(when)
    second, note2 = settle_clock_change(when, later=True)
    assert first.utcoffset() == timedelta(hours=-4) and "first" in note1 and "--later" in note1
    assert second.utcoffset() == timedelta(hours=-5) and "second" in note2
    assert second.astimezone(timezone.utc) - first.astimezone(timezone.utc) == timedelta(hours=1)


def test_ordinary_times_get_no_note():
    when, _ = parse_when("2021-06-14 21:30", ZoneInfo("America/New_York"))
    assert settle_clock_change(when) == (when, "")


def test_clock_change_note_reaches_the_user(tmp_path):
    log = io.StringIO()
    run(["2021-03-14 02:30", "New York", *SMALL, "-o", str(tmp_path / "gap.png")], out=log)
    assert "did not exist" in log.getvalue() and "14 March 2021, 3:30 AM" in log.getvalue()


# 9. First-run font message ---------------------------------------------------------------------

def test_first_run_is_announced_in_plain_words(tmp_path, monkeypatch):
    import matplotlib

    monkeypatch.setattr(matplotlib, "get_cachedir", lambda: str(tmp_path))
    said = []
    announce_font_setup(said.append)
    assert len(said) == 1 and "first run" in said[0] and "only once" in said[0]
    assert logging.getLogger("matplotlib").level >= logging.ERROR     # the raw message is silenced
    (tmp_path / "fontlist-v390.json").write_text("{}")
    said.clear()
    announce_font_setup(said.append)
    assert said == []


# 10. Small formats -----------------------------------------------------------------------------

def test_phone_size_shows_only_the_best_known_constellations():
    when = datetime(2021, 9, 4, 20, 45, tzinfo=ZoneInfo("America/Chicago"))
    sky = compute_sky(30.2672, -97.7431, when)
    caption = Caption("Emma & Jack", "Austin, Texas", "", "4 September 2021")
    theme = get_theme("dusk")
    phone = draw_poster(sky, theme, caption, 4.3, 9.32).constellation_names
    poster = draw_poster(sky, theme, caption, 18, 24).constellation_names
    best_known = {c["latin"] for c in constellation_table().values() if c["rank"] == 1}
    assert phone and set(phone) <= best_known
    assert len(phone) < len(poster) / 2
    assert (name_rank_limit(0.24), name_rank_limit(0.45), name_rank_limit(1.0)) == (1, 2, 3)


def test_names_keep_clear_of_planets_the_moon_and_each_other():
    when = datetime(2021, 9, 4, 20, 45, tzinfo=ZoneInfo("America/Chicago"))
    sky = compute_sky(30.2672, -97.7431, when)        # four planets up, a crowded sky
    for size in ((18, 24), (8, 10), (4.3, 9.32)):
        fig = draw_poster(sky, get_theme("midnight"), Caption("x", "y", "", "z"), *size)
        assert len(fig.label_obstacles) >= 4

        def overlap(a, b):
            return abs(a[0] - b[0]) < a[2] + b[2] and abs(a[1] - b[1]) < a[3] + b[3]

        names = fig.name_boxes
        assert names
        assert not any(overlap(n, o) for n in names for o in fig.label_obstacles)
        assert not any(overlap(a, b) for i, a in enumerate(names) for b in names[i + 1:])


# 11 and 4. Documentation -----------------------------------------------------------------------

def test_readme_commands_work_on_a_plain_mac():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "python3 -m venv" in readme
    assert "\npython -m venv" not in readme and " python -m venv" not in readme
    assert "YOUR-USERNAME" not in readme
    assert "docs/demo.gif" in readme and (ROOT / "docs" / "demo.gif").exists()
