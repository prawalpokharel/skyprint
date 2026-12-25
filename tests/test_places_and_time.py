from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest

from skyprint import SkyprintError
from skyprint.places import resolve_place
from skyprint.themes import SIZES, THEMES, get_theme, parse_size
from skyprint.when import format_date, format_time, parse_when


@pytest.mark.parametrize("query, label, tz", [
    ("Paris, France", "Paris, France", "Europe/Paris"),
    ("paris", "Paris, France", "Europe/Paris"),
    ("Paris, Texas", "Paris, Texas", "America/Chicago"),
    ("New York", "New York City, New York", "America/New_York"),
    ("NYC", "New York City, New York", "America/New_York"),
    ("austin tx", "Austin, Texas", "America/Chicago"),
    ("Sao Paulo", "São Paulo, Brazil", "America/Sao_Paulo"),
    ("München", "Munich, Germany", "Europe/Berlin"),
    ("Bombay", "Mumbai, India", "Asia/Kolkata"),
    ("London, UK", "London, United Kingdom", "Europe/London"),
    ("Kathmandu", "Kathmandu, Nepal", "Asia/Kathmandu"),
    ("Tokyo, Japan", "Tokyo, Japan", "Asia/Tokyo"),
])
def test_city_lookup(query, label, tz):
    place = resolve_place(query)
    assert place.label == label
    assert place.tz == tz


def test_paris_coordinates():
    place = resolve_place("Paris, France")
    assert place.lat == pytest.approx(48.85, abs=0.05)
    assert place.lon == pytest.approx(2.35, abs=0.05)


@pytest.mark.parametrize("query, lat, lon, tz", [
    ("27.7172,85.3240", 27.7172, 85.324, "Asia/Kathmandu"),
    ("40.7 N, 74 W", 40.7, -74.0, "America/New_York"),
    ("-33.87, 151.21", -33.87, 151.21, "Australia/Sydney"),
    ("33.87S 151.21E", -33.87, 151.21, "Australia/Sydney"),
])
def test_coordinates(query, lat, lon, tz):
    place = resolve_place(query)
    assert (place.lat, place.lon) == (pytest.approx(lat), pytest.approx(lon))
    assert place.tz == tz
    assert place.from_coordinates


def test_open_ocean_falls_back_to_longitude_time():
    place = resolve_place("0,-140")
    when, _ = parse_when("2020-01-01 12:00", ZoneInfo(place.tz))
    assert when.utcoffset() == timedelta(hours=-9)
    assert "--tz" in place.tz_note


def test_unknown_city_suggests_a_fix():
    with pytest.raises(SkyprintError) as err:
        resolve_place("Pariss")
    assert "Paris, Île-de-France, France" in err.value.hint
    assert "coordinates" in err.value.hint


def test_wrong_country_lists_the_real_ones():
    with pytest.raises(SkyprintError) as err:
        resolve_place("Paris, Germany")
    assert "Paris, Île-de-France, France" in err.value.hint


def test_bad_latitude():
    with pytest.raises(SkyprintError):
        resolve_place("120, 10")


@pytest.mark.parametrize("text, expected", [
    ("2019-06-14 21:30", (2019, 6, 14, 21, 30)),
    ("2019-06-14T21:30", (2019, 6, 14, 21, 30)),
    ("14 June 2019 9:30pm", (2019, 6, 14, 21, 30)),
    ("June 14, 2019 9:30 PM", (2019, 6, 14, 21, 30)),
    ("Jun 14 2019 at 9 pm", (2019, 6, 14, 21, 0)),
    ("14th June 2019 21:30", (2019, 6, 14, 21, 30)),
    ("2019/06/14 00:05", (2019, 6, 14, 0, 5)),
])
def test_date_formats(text, expected):
    when, used_default = parse_when(text, ZoneInfo("Europe/Paris"))
    assert (when.year, when.month, when.day, when.hour, when.minute) == expected
    assert not used_default


def test_local_time_uses_the_places_timezone():
    summer, _ = parse_when("2019-06-14 21:30", ZoneInfo("Europe/Paris"))
    winter, _ = parse_when("2019-12-14 21:30", ZoneInfo("Europe/Paris"))
    assert summer.utcoffset() == timedelta(hours=2)     # daylight saving time
    assert winter.utcoffset() == timedelta(hours=1)


def test_date_without_time_defaults_to_ten_pm():
    when, used_default = parse_when("June 14, 2019", ZoneInfo("Europe/Paris"))
    assert used_default and when.hour == 22


@pytest.mark.parametrize("text", ["banana", "06/07/2019", "2019-13-45 10:00", ""])
def test_bad_dates_are_explained(text):
    with pytest.raises(SkyprintError) as err:
        parse_when(text, ZoneInfo("UTC"))
    assert "2019-06-14 21:30" in err.value.hint


def test_caption_formatting():
    when, _ = parse_when("2019-06-14 21:30", ZoneInfo("Europe/Paris"))
    assert format_date(when) == "14 June 2019"
    assert format_time(when) == "9:30 PM"
    assert format_time(when, twelve_hour=False) == "21:30"


def test_themes_and_sizes():
    assert len(THEMES) >= 5
    assert {"midnight", "ink", "blueprint"} <= set(THEMES)
    assert {"a3", "18x24", "phone"} <= set(SIZES)
    assert parse_size("18x24", 300)[:2] == (pytest.approx(18, abs=1e-5), pytest.approx(24, abs=1e-5))
    w, h, _ = parse_size("a3", 300)
    assert (w, h) == (pytest.approx(11.69, abs=0.01), pytest.approx(16.54, abs=0.01))
    w, h, _ = parse_size("phone", 300)
    assert (round(w * 300), round(h * 300)) == (1290, 2796)
    assert parse_size("50x70cm", 300)[0] == pytest.approx(19.685, abs=0.005)
    with pytest.raises(SkyprintError):
        parse_size("huge", 300)
    with pytest.raises(SkyprintError):
        get_theme("neon")
