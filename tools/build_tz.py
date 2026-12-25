"""Build src/skyprint/data/tzdata.zip from the IANA time zone database, with full history.

    python tools/build_tz.py TZDATA_DIR        (needs the `zic` compiler)

TZDATA_DIR is an unpacked tzdata release from https://data.iana.org/time-zones/releases/ .

Ordinary tzdata builds merge zones that have agreed since 1970, so "Europe/Oslo"
becomes a copy of "Europe/Berlin" and is wrong for 1945. The database's
`backzone` file has the separate pre-1970 histories; this build includes them.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REGIONS = ["africa", "antarctica", "asia", "australasia", "europe", "northamerica", "southamerica", "etcetera", "backward"]
OUT = Path(__file__).resolve().parents[1] / "src" / "skyprint" / "data" / "tzdata.zip"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    backzone = (src / "backzone").read_text(encoding="utf-8")
    restored = set(re.findall(r"^Zone\s+(\S+)", backzone, flags=re.M))
    restored |= set(re.findall(r"^Link\s+\S+\s+(\S+)", backzone, flags=re.M))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        inputs = []
        for name in REGIONS:
            kept = []
            for line in (src / name).read_text(encoding="utf-8").splitlines():
                m = re.match(r"^Link\s+\S+\s+(\S+)", line)
                if m and m.group(1) in restored:
                    continue        # backzone has the real history for this name
                kept.append(line)
            (tmp / name).write_text("\n".join(kept) + "\n", encoding="utf-8")
            inputs.append(str(tmp / name))
        (tmp / "backzone").write_text(backzone, encoding="utf-8")
        inputs.append(str(tmp / "backzone"))
        out = tmp / "zoneinfo"
        subprocess.run(["zic", "-b", "slim", "-d", str(out), *inputs], check=True)
        files = sorted(p for p in out.rglob("*") if p.is_file())
        version = (src / "version").read_text().strip()
        with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            info = zipfile.ZipInfo("VERSION", date_time=(2000, 1, 1, 0, 0, 0))
            z.writestr(info, f"IANA tzdata {version}, built with backzone\n")
            for p in files:
                info = zipfile.ZipInfo(p.relative_to(out).as_posix(), date_time=(2000, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, p.read_bytes())
    print(f"{OUT.name}: {len(files)} zones, tzdata {version}, {OUT.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
