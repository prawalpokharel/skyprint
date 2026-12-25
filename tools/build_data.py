"""Rebuild the data files bundled in src/skyprint/data from their public sources.

You only need this if you want to regenerate the bundled data. Download the raw
files listed in the README ("Data sources") into one folder, then run:

    python tools/build_data.py RAW_DIR

Expected files in RAW_DIR:
    hip_main.dat                 Hipparcos main catalogue (CDS I/239)
    constellations.json          d3-celestial data/constellations.json
    constellations.lines.json    d3-celestial data/constellations.lines.json
    cities15000.txt              GeoNames cities15000 (unzipped)
    countryInfo.txt              GeoNames
    admin1CodesASCII.txt         GeoNames
    de421.bsp                    JPL DE421 ephemeris
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import os
import shutil
import sys
import unicodedata
from pathlib import Path

MAG_LIMIT = 6.5
OUT = Path(__file__).resolve().parents[1] / "src" / "skyprint" / "data"


def gz_write(path: Path, text: str) -> None:
    # mtime=0 keeps the output byte-identical between runs.
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as fh:
        fh.write(text.encode("utf-8"))


def build_stars(raw: Path) -> int:
    rows = []
    with open(raw / "hip_main.dat", encoding="ascii") as fh:
        for line in fh:
            f = line.split("|")
            try:
                mag = float(f[5])
                ra, dec = float(f[8]), float(f[9])
            except ValueError:
                continue  # entries without a position or magnitude
            if mag > MAG_LIMIT:
                continue

            def num(s: str, default: float = 0.0) -> float:
                try:
                    return float(s)
                except ValueError:
                    return default

            rows.append((int(f[1]), ra, dec, num(f[11]), num(f[12]), num(f[13]), mag, num(f[37], 0.6)))
    rows.sort(key=lambda r: r[6])
    buf = io.StringIO()
    buf.write("hip,ra_deg,dec_deg,parallax_mas,pm_ra_mas_yr,pm_dec_mas_yr,vmag,b_v\n")
    for r in rows:
        buf.write(f"{r[0]},{r[1]:.6f},{r[2]:.6f},{r[3]:.2f},{r[4]:.2f},{r[5]:.2f},{r[6]:.2f},{r[7]:.2f}\n")
    gz_write(OUT / "stars.csv.gz", buf.getvalue())
    return len(rows)


def build_constellations(raw: Path) -> int:
    names = json.loads((raw / "constellations.json").read_text(encoding="utf-8"))
    lines = json.loads((raw / "constellations.lines.json").read_text(encoding="utf-8"))
    out: dict[str, dict] = {}
    for feat in names["features"]:
        lon, lat = feat["geometry"]["coordinates"]
        if feat["id"] in out:
            # Serpens is listed twice, as its head (Caput) and tail (Cauda). It is one constellation:
            # keep one entry, named "Serpens", labelled at the head, which has its brightest star.
            shared = os.path.commonprefix([out[feat["id"]]["latin"].split(), feat["properties"]["name"].split()])
            out[feat["id"]]["latin"] = " ".join(shared)
            if "Caput" not in feat["properties"]["name"]:
                continue
        out[feat["id"]] = {
            "latin": out.get(feat["id"], {}).get("latin") or feat["properties"]["name"],
            "label": [round(lon % 360.0, 3), round(lat, 3)],
            "rank": int(feat["properties"].get("rank") or 3),
            "lines": [],
        }
    for feat in lines["features"]:
        segs = [[[round(lon % 360.0, 4), round(lat, 4)] for lon, lat in seg] for seg in feat["geometry"]["coordinates"]]
        # Serpens is drawn in two separate halves that share the id "Ser": keep both.
        out[feat["id"]]["lines"].extend(segs)
    (OUT / "constellations.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return len(out)


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).casefold().strip()


def build_cities(raw: Path) -> int:
    countries = {}
    with open(raw / "countryInfo.txt", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("#") or not line.strip():
                continue
            f = line.split("\t")
            countries[f[0]] = f[4]
    (OUT / "countries.tsv").write_text("".join(f"{k}\t{v}\n" for k, v in sorted(countries.items())), encoding="utf-8")

    admin1 = {}
    with open(raw / "admin1CodesASCII.txt", encoding="utf-8") as fh:
        for line in fh:
            f = line.rstrip("\n").split("\t")
            admin1[f[0]] = f[1]

    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, escapechar="\\")
    n = 0
    with open(raw / "cities15000.txt", encoding="utf-8") as fh:
        for line in fh:
            f = line.rstrip("\n").split("\t")
            name, ascii_name, alts = f[1], f[2], f[3]
            lat, lon, cc, a1, pop, tz = float(f[4]), float(f[5]), f[8], f[10], int(f[14]), f[17]
            if not tz:
                continue
            seen = {fold(name), fold(ascii_name)}
            keep = []
            for a in alts.split(","):
                k = fold(a)
                if not k or k in seen or len(k) < 3:
                    continue
                if not all(ord(c) < 0x250 for c in a):  # Latin scripts only
                    continue
                seen.add(k)
                keep.append(a)
            alt_out = "|".join(keep)
            capital = "1" if f[7] == "PPLC" else ""
            w.writerow([name, ascii_name, alt_out, cc, a1, admin1.get(f"{cc}.{a1}", ""), f"{lat:.4f}", f"{lon:.4f}", pop, tz, capital])
            n += 1
    gz_write(OUT / "cities.tsv.gz", buf.getvalue())
    return n


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    raw = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    print("stars:", build_stars(raw))
    print("constellations:", build_constellations(raw))
    print("cities:", build_cities(raw))
    shutil.copyfile(raw / "de421.bsp", OUT / "de421.bsp")
    print("ephemeris copied")


if __name__ == "__main__":
    main()
