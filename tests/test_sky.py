"""The chart must put things where they really were. Checked against skyfield directly."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pytest
from skyfield.api import Star, load, load_file, wgs84
from importlib import resources

from skyprint import SkyprintError
from skyprint.render import moon_lit_outline
from skyprint.sky import REFRACTION, compute_sky, milky_way_brightness, moon_phase_name, project, star_altaz

PARIS = (48.8534, 2.3488)
WHEN = datetime(2019, 6, 14, 23, 0, tzinfo=ZoneInfo("Europe/Paris"))

# Independent J2000 positions and proper motions (SIMBAD), not taken from the bundled file.
# name: (HIP, RA hours, Dec degrees, pm RA mas/yr, pm Dec mas/yr, parallax mas)
REFERENCE_STARS = {
    "Vega": (91262, 18.615649, 38.783689, 200.94, 286.23, 130.23),
    "Arcturus": (69673, 14.261020, 19.182409, -1093.39, -2000.06, 88.83),
    "Polaris": (11767, 2.530301, 89.264109, 44.48, -11.85, 7.54),
    "Sirius": (32349, 6.752477, -16.716116, -546.01, -1223.07, 379.21),
    "Antares": (80763, 16.490128, -26.432003, -12.11, -23.30, 5.89),
}


def direct_altaz(ra_hours, dec_deg, pmra, pmdec, plx, lat, lon, when):
    """Plain skyfield, with no skyprint code involved. This shows skyprint feeds Skyfield correctly;
    it is not a check of Skyfield itself (test_licences_places_and_print.py checks against outside numbers)."""
    ts = load.timescale()
    with resources.as_file(resources.files("skyprint.data").joinpath("de421.bsp")) as path:
        eph = load_file(str(path))
    star = Star(ra_hours=ra_hours, dec_degrees=dec_deg, ra_mas_per_year=pmra, dec_mas_per_year=pmdec, parallax_mas=plx)
    observer = eph["earth"] + wgs84.latlon(lat, lon)
    alt, az, _ = observer.at(ts.from_datetime(when)).observe(star).apparent().altaz(**REFRACTION)
    return alt.degrees, az.degrees


@pytest.mark.parametrize("name", REFERENCE_STARS)
def test_star_positions_match_skyfield(name):
    hip, ra, dec, pmra, pmdec, plx = REFERENCE_STARS[name]
    want_alt, want_az = direct_altaz(ra, dec, pmra, pmdec, plx, *PARIS, WHEN)
    got_alt, got_az = star_altaz(hip, *PARIS, WHEN)
    assert got_alt == pytest.approx(want_alt, abs=0.02)
    # compare azimuth as an on-sky distance so it stays fair near the pole
    d_az = (got_az - want_az + 180) % 360 - 180
    assert abs(d_az) * np.cos(np.radians(want_alt)) < 0.02


def test_polaris_altitude_is_about_the_latitude():
    alt, az = star_altaz(11767, *PARIS, WHEN)
    assert alt == pytest.approx(PARIS[0], abs=1.0)
    assert min(az, 360 - az) < 2.0     # due north


def test_southern_sky_from_sydney():
    # The Southern Cross never sets from Sydney, and Polaris never rises.
    when = datetime(2020, 1, 1, 12, 0, tzinfo=timezone.utc)
    acrux_alt, acrux_az = star_altaz(60718, -33.87, 151.21, when)
    polaris_alt, _ = star_altaz(11767, -33.87, 151.21, when)
    assert acrux_alt > 0
    assert 90 < acrux_az < 270         # in the southern half
    assert polaris_alt < -30


@pytest.mark.parametrize("when, low, high, name", [
    # Full Moon of 16 July 2019 21:38 UTC (partial lunar eclipse)
    (datetime(2019, 7, 16, 21, 38, tzinfo=timezone.utc), 0.995, 1.0, "Full Moon"),
    # New Moon of 21 August 2017 18:30 UTC (the Great American Eclipse)
    (datetime(2017, 8, 21, 18, 30, tzinfo=timezone.utc), 0.0, 0.005, "New Moon"),
    # First Quarter of 3 January 2020 04:45 UTC
    (datetime(2020, 1, 3, 4, 45, tzinfo=timezone.utc), 0.48, 0.52, "First Quarter"),
    # Last Quarter of 17 January 2020 12:58 UTC
    (datetime(2020, 1, 17, 12, 58, tzinfo=timezone.utc), 0.48, 0.52, "Last Quarter"),
    # Apollo 11 landing, 20 July 1969: a waxing crescent
    (datetime(1969, 7, 20, 20, 17, tzinfo=timezone.utc), 0.30, 0.42, "Waxing Crescent"),
])
def test_moon_phase_on_known_dates(when, low, high, name):
    moon = compute_sky(*PARIS, when).moon
    assert low <= moon.fraction_lit <= high
    assert moon.phase_name == name


def test_moon_phase_names_cover_the_cycle():
    names = [moon_phase_name(a) for a in (0, 45, 90, 135, 180, 225, 270, 315, 359)]
    assert names == ["New Moon", "Waxing Crescent", "First Quarter", "Waxing Gibbous", "Full Moon",
                     "Waning Gibbous", "Last Quarter", "Waning Crescent", "New Moon"]


@pytest.mark.parametrize("fraction", [0.0, 0.1, 0.5, 0.93, 1.0])
def test_drawn_moon_shows_the_right_lit_area(fraction):
    pts = moon_lit_outline(fraction, (0.6, 0.8), 1.0, (0.0, 0.0))
    x, y = pts[:, 0], pts[:, 1]
    area = 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    assert area / np.pi == pytest.approx(fraction, abs=0.01)


def test_moon_lit_side_faces_the_sun():
    pts = moon_lit_outline(0.3, (0.0, 1.0), 1.0, (0.0, 0.0))
    assert pts[:, 1].mean() > 0.3      # lit part sits on the side the Sun is on


def test_projection_orientation():
    assert np.allclose(project(90, 0), (0, 0))                 # zenith in the middle
    assert np.allclose(project(0, 0), (0, 1), atol=1e-12)      # north at the top
    assert np.allclose(project(0, 90), (-1, 0), atol=1e-12)    # east on the LEFT, as when looking up
    assert np.allclose(project(0, 180), (0, -1), atol=1e-12)
    x, y = project(45, 270)
    assert x > 0 and abs(y) < 1e-12 and np.hypot(x, y) < 1


def test_planets_match_skyfield():
    sky = compute_sky(*PARIS, WHEN)
    ts = load.timescale()
    with resources.as_file(resources.files("skyprint.data").joinpath("de421.bsp")) as path:
        eph = load_file(str(path))
    obs = (eph["earth"] + wgs84.latlon(*PARIS)).at(ts.from_datetime(WHEN))
    alt, az, _ = obs.observe(eph["jupiter barycenter"]).apparent().altaz(**REFRACTION)
    jupiter = next(b for b in sky.planets if b.name == "Jupiter")
    assert jupiter.alt == pytest.approx(alt.degrees, abs=1e-6)
    assert jupiter.az == pytest.approx(az.degrees, abs=1e-6)
    # Jupiter was just past opposition in June 2019: up in the south-east and very bright.
    assert jupiter.alt > 5 and 120 < jupiter.az < 180 and jupiter.magnitude < -2


def test_milky_way_follows_the_galaxy():
    # From Austin on a September evening the galactic centre is up in the south-west.
    when = datetime(2021, 9, 4, 20, 45, tzinfo=ZoneInfo("America/Chicago"))
    lat, lon = 30.2672, -97.7431
    sky = compute_sky(lat, lon, when)
    grid = milky_way_brightness(sky, 400)

    def brightness_at(ra_hours, dec):
        alt, az = direct_altaz(ra_hours, dec, 0, 0, 0, lat, lon, when)
        assert alt > 5
        x, y = project(alt, az)
        col = int(round((x + 1) / 2 * 399))
        row = int(round((1 - y) / 2 * 399))
        return grid[row - 2:row + 3, col - 2:col + 3].mean()

    in_band = brightness_at(18.35, -24.0)       # Sagittarius star cloud
    in_cygnus = brightness_at(20.2, 38.0)       # near Sadr, in the band
    off_band = brightness_at(15.6, 27.0)        # Corona Borealis, far from the band
    assert in_band > 0.4
    assert in_cygnus > 0.15
    assert off_band < 0.05


def test_only_naked_eye_stars_by_default():
    sky = compute_sky(*PARIS, WHEN)
    assert sky.star_mag.max() <= 6.0
    assert 4500 < len(sky.star_mag) < 5500
    assert len(sky.constellations) == 88


def test_dates_outside_the_ephemeris_are_explained():
    with pytest.raises(SkyprintError) as err:
        compute_sky(*PARIS, datetime(1850, 1, 1, tzinfo=timezone.utc))
    assert "1900" in err.value.hint
