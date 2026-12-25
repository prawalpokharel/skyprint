"""Offline place lookup: "lat,lon" pairs and city names from a bundled table."""
from __future__ import annotations

import csv
import difflib
import gzip
import io
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

from . import SkyprintError

COUNTRY_ALIASES = {
    "usa": "US", "us": "US", "u.s.": "US", "u.s.a.": "US", "america": "US",
    "united states of america": "US", "uk": "GB", "u.k.": "GB", "britain": "GB",
    "great britain": "GB", "uae": "AE", "holland": "NL", "czech republic": "CZ",
    "turkey": "TR", "burma": "MM", "ivory coast": "CI", "south korea": "KR",
    "north korea": "KP", "korea": "KR", "russia": "RU", "vietnam": "VN",
    "macedonia": "MK", "swaziland": "SZ", "cape verde": "CV", "congo": "CD",
    "palestine": "PS", "vatican": "VA", "the netherlands": "NL", "the bahamas": "BS",
    "the gambia": "GM", "the philippines": "PH",
}


# Province and state short forms that GeoNames stores as numbers.
REGION_CODES = {
    "CA": {"AB": "01", "BC": "02", "MB": "03", "NB": "04", "NL": "05", "NS": "07", "ON": "08", "PE": "09",
           "QC": "10", "SK": "11", "YT": "12", "NT": "13", "NU": "14"},
    "AU": {"ACT": "01", "NSW": "02", "NT": "03", "QLD": "04", "SA": "05", "TAS": "06", "VIC": "07", "WA": "08"},
}
_WORD_FORMS = {"st": "saint", "ste": "sainte", "mt": "mount", "ft": "fort"}
ALT_NAME_WEIGHT = 0.1        # a match on another name counts for less than a match on the main name
REGION_WEIGHT = 0.5          # a region or country name stands for its largest city or capital
SMALL_TOWN = 100_000
CLEAR_WINNER = 20            # no need to mention alternatives this many times smaller


@dataclass(frozen=True)
class Place:
    label: str          # what goes on the poster, e.g. "Paris, France"
    lat: float
    lon: float
    tz: str             # IANA timezone name, e.g. "Europe/Paris"
    from_coordinates: bool = False
    tz_note: str = ""   # how the timezone was chosen, when it was a guess
    full_label: str = ""          # with region and country, for the terminal
    notes: tuple = ()             # things the user should know about how the place was chosen


@dataclass(frozen=True)
class City:
    name: str
    ascii: str
    cc: str
    admin1_code: str
    admin1_name: str
    lat: float
    lon: float
    population: int
    tz: str
    capital: bool = False


def fold(text: str) -> str:
    """Lower-case, strip accents and punctuation so 'São Paulo' matches 'sao paulo'.

    'St.' and 'Saint', 'Mt' and 'Mount' come out the same.
    """
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    text = re.sub(r"[.'’`]", "", text)
    text = re.sub(r"[-_/]+", " ", text)
    words = [_WORD_FORMS.get(w, w) for w in text.split()]
    return " ".join(words)


@lru_cache(maxsize=1)
def _countries() -> dict[str, str]:
    text = resources.files("skyprint.data").joinpath("countries.tsv").read_text(encoding="utf-8")
    return dict(line.split("\t") for line in text.splitlines() if line)


@dataclass
class _Table:
    cities: list
    by_name: dict
    by_alt: dict
    regions: dict        # folded region name -> [(cc, admin1 code)]
    region_city: dict    # (cc, admin1 code) -> index of its largest city
    country_codes: dict  # folded country name or alias -> cc
    capitals: dict       # cc -> index of the capital


@lru_cache(maxsize=1)
def _table() -> _Table:
    raw = resources.files("skyprint.data").joinpath("cities.tsv.gz").read_bytes()
    text = gzip.decompress(raw).decode("utf-8")
    t = _Table([], {}, {}, {}, {}, {}, {})
    reader = csv.reader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE, escapechar="\\")
    for i, row in enumerate(reader):
        name, ascii_name, alts, cc, a1, a1name, lat, lon, pop, tz, capital = row
        city = City(name, ascii_name, cc, a1, a1name, float(lat), float(lon), int(pop), tz, capital == "1")
        t.cities.append(city)
        keys = {fold(name), fold(ascii_name)}
        for k in keys:
            t.by_name.setdefault(k, []).append(i)
        if alts:
            for a in alts.split("|"):
                k = fold(a)
                if k and k not in keys:
                    t.by_alt.setdefault(k, []).append(i)
        if a1name:
            key = (cc, a1)
            if key not in t.region_city:
                t.regions.setdefault(fold(a1name), []).append(key)
            if key not in t.region_city or city.population > t.cities[t.region_city[key]].population:
                t.region_city[key] = i
        if city.capital:
            t.capitals[cc] = i
    for cc, name in _countries().items():
        t.country_codes[fold(name)] = cc
    t.country_codes.update(COUNTRY_ALIASES)
    return t


def _country_name(cc: str) -> str:
    return _countries().get(cc, cc)


def _is_qualifier(qual: str) -> bool:
    """Is this a country, state or province we know (rather than part of a city's name)?"""
    t = _table()
    q = fold(qual)
    return bool(q) and (
        q in t.country_codes or q in t.regions or len(q) == 2 and q.upper() in _countries()
        or any(q.upper() in codes for codes in REGION_CODES.values())
        or q.upper() in _us_states()
    )


@lru_cache(maxsize=1)
def _us_states() -> frozenset:
    return frozenset(c.admin1_code for c in _table().cities if c.cc == "US")


def _qualifier_matches(city: City, qual: str) -> bool:
    q = fold(qual)
    if not q:
        return True
    cc = _table().country_codes.get(q)
    if cc and city.cc == cc:
        return True
    if q == city.cc.casefold() or q == fold(city.admin1_name) or q == city.admin1_code.casefold():
        return True
    return REGION_CODES.get(city.cc, {}).get(q.upper()) == city.admin1_code


def city_label(city: City) -> str:
    if city.cc == "US" and city.admin1_name:
        return f"{city.name}, {city.admin1_name}"
    return f"{city.name}, {_country_name(city.cc)}"


def full_label(city: City) -> str:
    parts = [city.name]
    if city.admin1_name and fold(city.admin1_name) != fold(city.name):
        parts.append(city.admin1_name)
    parts.append(_country_name(city.cc))
    return ", ".join(parts)


@dataclass
class Found:
    city: City
    how: str                 # "name", "alt", "region" or "country"
    others: list             # other cities the words could have meant, likeliest first
    typed: str = ""


def _search(name: str, quals: list[str]) -> Found | None:
    """Everything the words could mean, scored; the likeliest wins and the rest are remembered."""
    t = _table()
    key = fold(name)
    if not key:
        return None
    ok = lambda i: all(_qualifier_matches(t.cities[i], q) for q in quals)   # noqa: E731
    order = {"name": 0, "alt": 1, "country": 2, "region": 3}
    best: dict[int, tuple[float, str]] = {}

    as_place: dict[int, str] = {}          # cities standing in for a region or country of this name

    def offer(i: int, weight: float, kind: str) -> None:
        if kind in ("region", "country"):
            as_place[i] = kind
        score = t.cities[i].population * weight
        if i not in best or order[kind] < order[best[i][1]]:
            best[i] = (max(score, best.get(i, (0, ""))[0]), kind)
        elif score > best[i][0]:
            best[i] = (score, best[i][1])

    for i in t.by_name.get(key, []):
        if ok(i):
            offer(i, 1.0, "name")
    for i in t.by_alt.get(key, []):
        if ok(i):
            offer(i, ALT_NAME_WEIGHT, "alt")
    for region in t.regions.get(key, []):          # "Tuscany", "Bali": use the region's largest city
        if ok(t.region_city[region]):
            offer(t.region_city[region], REGION_WEIGHT, "region")
    cc = t.country_codes.get(key)
    if cc and cc in t.capitals and not quals:      # "Nepal": use the capital
        offer(t.capitals[cc], REGION_WEIGHT, "country")
    if not best:
        return None
    pop = lambda i: t.cities[i].population   # noqa: E731
    if any(kind in ("region", "country") for _s, kind in best.values()):
        # A small town that shares its name with a region or country is rarely what was meant.
        for i, (score, kind) in list(best.items()):
            if kind == "name" and pop(i) < SMALL_TOWN:
                best[i] = (score * 0.4, kind)
    ranked = sorted(best, key=lambda i: (-best[i][0], order[best[i][1]]))
    top = ranked[0]
    if best[top][1] == "alt":
        # Another name only wins over a real name when its city is far bigger ("Calcutta").
        # It never wins over a region or country of exactly that name ("Goa" is not Genoa).
        proper = [i for i in ranked if best[i][1] != "alt"]
        places = [i for i in ranked if i in as_place]
        if places and top not in as_place:
            top = places[0]
            best[top] = (best[top][0], as_place[top])
        elif proper and pop(top) < 10 * max(pop(i) for i in proper):
            top = proper[0]
    # Every other place with exactly this name is always mentioned, however small, so the note is
    # there for London and Alexandria as much as for Valencia. Looser matches need to be close rivals.
    rest = [i for i in ranked if i != top and (
        best[i][1] == "name"
        or (best[i][0] * CLEAR_WINNER > best[top][0] and (best[i][1] != "alt" or pop(i) * 2 >= pop(top))))]
    rest.sort(key=lambda i: (order[best[i][1]], -best[i][0]))
    return Found(t.cities[top], best[top][1], [t.cities[i] for i in rest], name)


def find_city(query: str) -> Found:
    t = _table()
    parts = [p.strip() for p in query.split(",") if p.strip()]
    if len(parts) > 1:
        found = _search(parts[0], parts[1:])
        if found:
            return found
        anywhere = _search(parts[0], [])
        if anywhere:
            options = [anywhere.city] + anywhere.others[:3]
            listing = "; ".join(f'"{full_label(c)}"' for c in options)
            raise SkyprintError(
                f'I know a place called "{parts[0]}", but not one in "{", ".join(parts[1:])}".',
                f"Try one of these: {listing}. The built-in list covers cities with more than 15,000 people. "
                'For a smaller place, pass coordinates such as "48.8566,2.3522".',
            )
    else:
        found = _search(query, [])
        if found:
            return found
        # "Paris France" or "Austin TX" typed without a comma
        words = query.split()
        for cut in range(len(words) - 1, 0, -1):
            qual = " ".join(words[cut:])
            if _is_qualifier(qual):
                found = _search(" ".join(words[:cut]), [qual])
                if found:
                    return found

    wanted = fold(parts[0] if parts else query)
    pool = {**t.by_alt, **t.by_name}
    suggestions = []
    for k in difflib.get_close_matches(wanted, pool.keys(), n=6, cutoff=0.8):
        best = t.cities[max(pool[k], key=lambda i: t.cities[i].population)]
        label = f'"{full_label(best)}"'
        if label not in suggestions:
            suggestions.append(label)
    hint = ""
    if suggestions:
        hint = "Did you mean " + " or ".join(suggestions[:3]) + "? "
    hint += (
        'The built-in list covers cities with more than 15,000 people. For anywhere else, '
        'pass coordinates such as "48.8566,2.3522" (right-click a spot in any maps app to copy them).'
    )
    raise SkyprintError(f'I couldn\'t find a place called "{query}".', hint)


def _notes(found: Found) -> tuple:
    """Plain-English remarks about how the place was chosen, so a wrong guess is never silent."""
    city, notes = found.city, []
    typed = found.typed.strip()
    if found.how == "alt":
        notes.append(f'"{typed}" is another name for {full_label(city)}.')
    elif found.how == "region":
        notes.append(f'"{typed}" is a region, so I used its largest city, {full_label(city)}. '
                     "The sky is almost the same across a region.")
    elif found.how == "country":
        notes.append(f'"{typed}" is a country, so I used its capital, {full_label(city)}.')
    if found.others:
        n = len(found.others) + 1
        shown = "; ".join(f'"{full_label(c)}"' for c in found.others[:3])
        more = " and more" if len(found.others) > 3 else ""
        picked = "" if found.how in ("region", "country") else f"I picked {full_label(city)}. "
        notes.append(f'{n} places match "{typed}". {picked}Others: {shown}{more}. '
                     "To choose one, add its region or country after a comma. If yours is not among them, give its coordinates.")
    return tuple(notes)


_COORD = re.compile(
    r"^\s*([+-]?\d+(?:\.\d+)?)\s*°?\s*([NSns])?\s*[,;\s]\s*([+-]?\d+(?:\.\d+)?)\s*°?\s*([EWew])?\s*$"
)


def parse_coordinates(text: str) -> tuple[float, float] | None:
    m = _COORD.match(text)
    if not m:
        return None
    lat, ns, lon, ew = float(m.group(1)), m.group(2), float(m.group(3)), m.group(4)
    if ns and ns.lower() == "s":
        lat = -abs(lat)
    if ew and ew.lower() == "w":
        lon = -abs(lon)
    if not -90 <= lat <= 90:
        raise SkyprintError(
            f"Latitude {lat:g} is out of range.",
            "Latitude comes first and must be between -90 and 90. Longitude comes second (-180 to 180).",
        )
    if not -180 <= lon <= 180:
        raise SkyprintError(f"Longitude {lon:g} is out of range.", "Longitude must be between -180 and 180.")
    return lat, lon


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(a)))


def timezone_for(lat: float, lon: float) -> tuple[str, str]:
    """Guess the timezone for coordinates from the nearest city in the table."""
    cities = _table().cities
    best, best_d = None, 1e9
    for c in cities:
        if abs(c.lat - lat) > 6:
            continue
        d = _distance_km(lat, lon, c.lat, c.lon)
        if d < best_d:
            best, best_d = c, d
    if best is not None and best_d <= 400:
        return best.tz, f"timezone {best.tz}, taken from the nearest city ({city_label(best)}, {best_d:.0f} km away)"
    hours = round(lon / 15)
    if hours == 0:
        return "UTC", "no city nearby, so the time is read as UTC (use --tz to change it)"
    # POSIX-style names have the sign flipped: Etc/GMT-5 is UTC+5.
    name = f"Etc/GMT{'-' if hours > 0 else '+'}{abs(hours)}"
    return name, f"no city nearby, so the time is read as UTC{hours:+d} from the longitude (use --tz to change it)"


def format_coordinates(lat: float, lon: float) -> str:
    return f"{abs(lat):.4f}° {'N' if lat >= 0 else 'S'}  ·  {abs(lon):.4f}° {'E' if lon >= 0 else 'W'}"


def resolve_place(text: str) -> Place:
    if not text or not text.strip():
        raise SkyprintError("The place is empty.", 'Give a city like "Paris, France" or coordinates like "48.8566,2.3522".')
    coords = parse_coordinates(text)
    if coords:
        lat, lon = coords
        tz, note = timezone_for(lat, lon)
        return Place(format_coordinates(lat, lon), lat, lon, tz, True, note)
    found = find_city(text.strip())
    city = found.city
    return Place(city_label(city), city.lat, city.lon, city.tz, full_label=full_label(city), notes=_notes(found))
