"""Work out what is in the sky: stars, constellation lines, Moon, planets, Milky Way."""
from __future__ import annotations

import gzip
import json
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from importlib import resources

import numpy as np
from skyfield import almanac
from skyfield.api import Angle, Star, load, load_file, wgs84
from skyfield.magnitudelib import planetary_magnitude

from . import SkyprintError

HIPPARCOS_EPOCH_YEAR = 1991.25
PLANETS = [
    ("Mercury", "mercury"),
    ("Venus", "venus"),
    ("Mars", "mars"),
    ("Jupiter", "jupiter barycenter"),
    ("Saturn", "saturn barycenter"),
]
FALLBACK_MAGNITUDE = {"Mercury": 0.0, "Venus": -4.2, "Mars": 0.5, "Jupiter": -2.3, "Saturn": 0.6}

BRIGHT_STAR_NAMES = {
    32349: "Sirius", 30438: "Canopus", 69673: "Arcturus", 71683: "Rigil Kentaurus",
    91262: "Vega", 24608: "Capella", 24436: "Rigel", 37279: "Procyon",
    7588: "Achernar", 27989: "Betelgeuse", 68702: "Hadar", 97649: "Altair",
    60718: "Acrux", 21421: "Aldebaran", 65474: "Spica", 80763: "Antares",
    37826: "Pollux", 113368: "Fomalhaut", 102098: "Deneb", 62434: "Mimosa",
    49669: "Regulus", 11767: "Polaris", 36850: "Castor",
}

# Rotation from ICRS (equatorial J2000) to galactic coordinates.
_ICRS_TO_GALACTIC = np.array([
    [-0.0548755604162154, -0.8734370902348850, -0.4838350155487132],
    [+0.4941094278755837, -0.4448296299600112, +0.7469822444972189],
    [-0.8676661490190047, -0.1980763734312015, +0.4559837761750669],
])

_exit_stack = ExitStack()


@dataclass
class Body:
    name: str
    alt: float
    az: float
    magnitude: float


@dataclass
class Moon:
    alt: float
    az: float
    fraction_lit: float       # 0 = new, 1 = full
    phase_angle: float        # 0 new, 90 first quarter, 180 full, 270 last quarter
    phase_name: str
    sun_direction: tuple[float, float]  # unit vector on the chart pointing at the lit edge


@dataclass
class Sky:
    lat: float
    lon: float
    when_utc: datetime
    star_hip: np.ndarray
    star_alt: np.ndarray
    star_az: np.ndarray
    star_mag: np.ndarray
    star_bv: np.ndarray
    constellations: list[dict] = field(default_factory=list)
    planets: list[Body] = field(default_factory=list)
    moon: Moon | None = None
    sun: Body | None = None
    altaz_to_icrs: np.ndarray | None = None   # 3x3 rotation, for the Milky Way


@lru_cache(maxsize=1)
def timescale():
    return load.timescale(builtin=True)


@lru_cache(maxsize=1)
def ephemeris():
    path = _exit_stack.enter_context(resources.as_file(resources.files("skyprint.data").joinpath("de421.bsp")))
    return load_file(str(path))


@lru_cache(maxsize=1)
def star_table() -> dict[str, np.ndarray]:
    raw = resources.files("skyprint.data").joinpath("stars.csv.gz").read_bytes()
    data = np.genfromtxt(gzip.decompress(raw).decode("ascii").splitlines(), delimiter=",", names=True)
    return {name: np.asarray(data[name]) for name in data.dtype.names}


@lru_cache(maxsize=1)
def constellation_table() -> dict[str, dict]:
    text = resources.files("skyprint.data").joinpath("constellations.json").read_text(encoding="utf-8")
    return json.loads(text)


def project(alt_deg, az_deg):
    """Stereographic projection centred on the zenith. The horizon is the unit circle.

    North is up and east is to the LEFT, as when you lie on your back and look up.
    """
    alt = np.radians(np.asarray(alt_deg, dtype=float))
    az = np.radians(np.asarray(az_deg, dtype=float))
    r = np.tan((np.pi / 2 - alt) / 2)
    return -r * np.sin(az), r * np.cos(az)


def moon_phase_name(phase_angle: float) -> str:
    a = phase_angle % 360.0
    if a < 6 or a > 354:
        return "New Moon"
    if a < 84:
        return "Waxing Crescent"
    if a <= 96:
        return "First Quarter"
    if a < 174:
        return "Waxing Gibbous"
    if a <= 186:
        return "Full Moon"
    if a < 264:
        return "Waning Gibbous"
    if a <= 276:
        return "Last Quarter"
    return "Waning Crescent"


def _unit(alt_deg: float, az_deg: float) -> np.ndarray:
    alt, az = np.radians(alt_deg), np.radians(az_deg)
    return np.array([np.cos(alt) * np.cos(az), np.cos(alt) * np.sin(az), np.sin(alt)])


FIRST_YEAR, LAST_YEAR = 1900, 2052      # whole years covered by the bundled ephemeris


def _check_range(t, when: datetime) -> None:
    eph = ephemeris()
    seg = eph.spk.segments[0]
    if not (FIRST_YEAR <= when.year <= LAST_YEAR) or not (seg.start_jd + 1 < t.tdb < seg.end_jd - 1):
        raise SkyprintError(
            "That date is outside the range skyprint can calculate.",
            f"Planet and Moon positions are available from {FIRST_YEAR} to {LAST_YEAR}. Pick a date in that range.",
        )


# Air bends starlight, lifting everything near the horizon by about half a degree.
# These are ordinary sea-level conditions; the effect barely changes with the weather.
REFRACTION = {"temperature_C": 10.0, "pressure_mbar": 1010.0}
UTC_STARTED = 1972      # before this, civil time followed the Earth's rotation (GMT, i.e. UT1)


def time_of(when: datetime):
    """The Skyfield time for a timezone-aware moment.

    Modern UTC, with leap seconds, began in 1972. Earlier clock times were
    mean solar time, so they are read as UT1; treating them as modern UTC
    would turn the whole sky by about a sixth of a degree in 1900.
    """
    ts = timescale()
    utc = when.astimezone(timezone.utc)
    if utc.year < UTC_STARTED:
        return ts.ut1(utc.year, utc.month, utc.day, utc.hour, utc.minute, utc.second + utc.microsecond / 1e6)
    return ts.from_datetime(when)


def observer_at(lat: float, lon: float, when: datetime):
    t = time_of(when)
    _check_range(t, when)
    eph = ephemeris()
    site = wgs84.latlon(lat, lon)
    return eph, site, t, (eph["earth"] + site).at(t)


def star_altaz(hip: int, lat: float, lon: float, when: datetime) -> tuple[float, float]:
    """Altitude and azimuth (degrees) of one catalogue star. Used by the tests."""
    sky = compute_sky(lat, lon, when, mag_limit=99)
    i = int(np.flatnonzero(sky.star_hip == hip)[0])
    return float(sky.star_alt[i]), float(sky.star_az[i])


def compute_sky(lat: float, lon: float, when: datetime, mag_limit: float = 6.0) -> Sky:
    """Everything needed to draw the chart. `when` must be timezone-aware."""
    if when.tzinfo is None:
        raise ValueError("when must be timezone-aware")
    ts = timescale()
    eph, site, t, obs = observer_at(lat, lon, when)

    cat = star_table()
    keep = cat["vmag"] <= mag_limit
    stars = Star(
        ra=Angle(degrees=cat["ra_deg"][keep]),
        dec=Angle(degrees=cat["dec_deg"][keep]),
        ra_mas_per_year=cat["pm_ra_mas_yr"][keep],
        dec_mas_per_year=cat["pm_dec_mas_yr"][keep],
        parallax_mas=np.clip(cat["parallax_mas"][keep], 0.0, None),
        epoch=ts.tt(HIPPARCOS_EPOCH_YEAR),
    )
    alt, az, _ = obs.observe(stars).apparent().altaz(**REFRACTION)
    sky = Sky(
        lat=lat, lon=lon, when_utc=when,
        star_hip=cat["hip"][keep].astype(int),
        star_alt=alt.degrees, star_az=az.degrees,
        star_mag=cat["vmag"][keep], star_bv=cat["b_v"][keep],
    )

    # Constellation figures: every vertex is a J2000 position.
    table = constellation_table()
    ras, decs, owners = [], [], []
    for cid, c in table.items():
        ras.append(c["label"][0]); decs.append(c["label"][1]); owners.append((cid, -1))
        for si, seg in enumerate(c["lines"]):
            for ra, dec in seg:
                ras.append(ra); decs.append(dec); owners.append((cid, si))
    pts = Star(ra=Angle(degrees=np.array(ras)), dec=Angle(degrees=np.array(decs)))
    palt, paz, _ = obs.observe(pts).apparent().altaz(**REFRACTION)
    palt, paz = palt.degrees, paz.degrees
    built: dict[str, dict] = {}
    for (cid, si), a, z in zip(owners, palt, paz):
        entry = built.setdefault(cid, {"id": cid, "name": table[cid]["latin"], "label": None, "lines": {},
                                         "rank": table[cid].get("rank", 3)})
        if si < 0:
            entry["label"] = (float(a), float(z))
        else:
            entry["lines"].setdefault(si, []).append((float(a), float(z)))
    for entry in built.values():
        entry["lines"] = [np.array(v) for _, v in sorted(entry["lines"].items())]
    sky.constellations = list(built.values())

    # Sun, Moon and planets.
    sun_app = obs.observe(eph["sun"]).apparent()
    salt, saz, _ = sun_app.altaz(**REFRACTION)
    sky.sun = Body("Sun", float(salt.degrees), float(saz.degrees), -26.7)

    moon_app = obs.observe(eph["moon"]).apparent()
    malt, maz, _ = moon_app.altaz(**REFRACTION)
    fraction = float(moon_app.fraction_illuminated(eph["sun"]))
    phase = float(almanac.moon_phase(eph, t).degrees)
    m, s = _unit(malt.degrees, maz.degrees), _unit(salt.degrees, saz.degrees)
    tangent = s - np.dot(s, m) * m
    norm = np.linalg.norm(tangent)
    direction = (0.0, 1.0)
    if norm > 1e-9:
        p = m + 1e-3 * tangent / norm
        p /= np.linalg.norm(p)
        x0, y0 = project(malt.degrees, maz.degrees)
        x1, y1 = project(np.degrees(np.arcsin(p[2])), np.degrees(np.arctan2(p[1], p[0])))
        d = np.array([x1 - x0, y1 - y0])
        d /= np.linalg.norm(d)
        direction = (float(d[0]), float(d[1]))
    sky.moon = Moon(float(malt.degrees), float(maz.degrees), fraction, phase, moon_phase_name(phase), direction)

    for name, key in PLANETS:
        app = obs.observe(eph[key]).apparent()
        a, z, _ = app.altaz(**REFRACTION)
        try:
            mag = float(planetary_magnitude(app))
            if not np.isfinite(mag):
                raise ValueError
        except Exception:
            mag = FALLBACK_MAGNITUDE[name]
        sky.planets.append(Body(name, float(a.degrees), float(z.degrees), mag))

    # Rows of rotation_at are the north, east and up axes written in ICRS.
    sky.altaz_to_icrs = np.asarray(site.rotation_at(t)).T
    return sky


def milky_way_brightness(sky: Sky, size: int = 900) -> np.ndarray:
    """Brightness (0..1) of the Milky Way on a size x size grid covering the chart.

    This is a smooth model of the band of our galaxy (brighter and wider toward
    the galactic centre, with the dark rift), placed with real galactic
    coordinates. It is an illustration of where the band is, not a photograph.
    """
    lin = np.linspace(-1.0, 1.0, size)
    x, y = np.meshgrid(lin, lin[::-1])
    r = np.hypot(x, y)
    inside = r <= 1.0
    alt = np.pi / 2 - 2 * np.arctan(r)
    az = np.arctan2(-x, y)
    v = np.stack([np.cos(alt) * np.cos(az), np.cos(alt) * np.sin(az), np.sin(alt)], axis=-1)
    g = v @ (_ICRS_TO_GALACTIC @ sky.altaz_to_icrs).T
    b = np.degrees(np.arcsin(np.clip(g[..., 2], -1, 1)))
    lon = np.degrees(np.arctan2(g[..., 1], g[..., 0]))          # -180..180, 0 = galactic centre

    centre = np.exp(-((lon / 55.0) ** 2))
    amplitude = 0.42 + 0.58 * centre
    width = 5.5 + 6.5 * np.exp(-((lon / 30.0) ** 2))
    band = amplitude * np.exp(-0.5 * (b / width) ** 2)
    halo = 0.35 * amplitude * np.exp(-0.5 * (b / (2.6 * width)) ** 2)

    # Clouds: fixed pseudo-random ripples tied to the galaxy, so they are the same every run.
    rng = np.random.default_rng(1610)
    noise = np.zeros_like(b)
    total = 0.0
    for freq, weight in ((5, 1.0), (9, 0.8), (17, 0.55), (31, 0.35), (55, 0.2)):
        for _ in range(3):
            k = rng.normal(size=3)
            k *= freq / np.linalg.norm(k)
            noise += weight * np.sin(g @ k + rng.uniform(0, 2 * np.pi))
            total += weight
    noise /= total
    texture = np.clip(1.0 + 1.9 * noise, 0.35, 1.9)

    # The Great Rift: a dark lane from Cygnus down to the galactic centre.
    rift_window = np.clip((lon + 12) / 15, 0, 1) * np.clip((85 - lon) / 20, 0, 1)
    rift = 1.0 - 0.6 * rift_window * np.exp(-0.5 * ((b - 1.5 - 2.0 * np.sin(np.radians(lon * 3))) / 1.7) ** 2)

    out = (band * texture * rift + halo)
    out = np.clip(out / 1.05, 0.0, 1.0)
    out[~inside] = 0.0
    return out
