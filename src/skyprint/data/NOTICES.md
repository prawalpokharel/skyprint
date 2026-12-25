# Data and font notices

skyprint's own code is MIT licensed (see `LICENSE`). The files in this folder come
from other people and keep their own terms, set out below. Each entry gives the
source, the terms as the publisher states them, and the date they were read.
All terms were read from the publisher's own pages on 9 December 2026, except
where an archived copy is named.

**The short version:** everything here may be used and passed on, including
commercially, **except the star catalogue**, which ESA licenses for
non-commercial use only. Because of that one file, posters made with skyprint are
for personal, non-commercial use unless you get ESA's permission.

## Stars: the Hipparcos Catalogue (non-commercial)

- File: `stars.csv.gz`, 8,870 stars to magnitude 6.5 (position, proper motion,
  parallax, V magnitude, B-V colour), cut from the main catalogue `hip_main.dat`
  (ESA 1997, The Hipparcos and Tycho Catalogues, ESA SP-1200; CDS catalogue I/239).
- Source: <https://www.cosmos.esa.int/web/hipparcos/catalogues>
- Credit: ESA
- Terms, quoted from that page: "The Hipparcos and Tycho Catalogues are distributed
  under the CC BY-NC 3.0 IGO licence and the Terms and Conditions for the use of
  these data require users to acknowledge ESA using “Credit: ESA”."
- Licence text: <https://creativecommons.org/licenses/by-nc/3.0/igo/>
- Commercial use: ESA's terms (<https://www.cosmos.esa.int/web/esdc/terms-and-conditions>)
  ask for "a detailed request for authorisation/licence" before any commercial use,
  sent to data.licences@esa.int.
- Changes made: reduced to the stars and columns listed above. Nothing else altered.
- On the poster: every poster carries the line "Star data: Hipparcos Catalogue · Credit: ESA" at the
  foot, which is the acknowledgement ESA asks for. `--no-credit` removes it for a print you keep to yourself.

Why this catalogue is still here: we looked twice for a catalogue reaching
magnitude 6 to 6.5, with positions and proper motions, whose publisher clearly
allows commercial use, and found none. The catalogue files were read on the CfA
mirror of CDS (<https://vizier.cfa.harvard.edu/ftp/cats/>), since the CDS site
itself was down. CDS's own rules say "The commercial usage of the data is subject
to rules depending of the origin", so a file with no licence line grants nothing.

| Catalogue | What its publisher says |
|---|---|
| Yale Bright Star Catalogue, 5th ed. (CDS V/50) | No licence in the catalogue files. NASA's HEASARC copy provides it "solely for the purposes of scientific research", says it "does not own the copyright and, therefore, does not control the licensing for commercial usage", and adds that it is "possible that Yale University Observatory and/or the authors listed in the References section still retain the copyright" (<https://heasarc.gsfc.nasa.gov/W3Browse/star-catalog/bsc5p.html>). |
| SAO Star Catalog J2000 (I/131A), FK5 (I/149A), FK6 (I/264) | No licence or copyright statement in any of the three ReadMe files. FK5 and FK6 also hold only a few thousand stars. |
| Hipparcos, the New Reduction (I/311) and Hipparcos Input Catalogue (I/196) | No licence line of their own. Both are products of ESA's Hipparcos mission, so ESA's terms are the safe reading. |
| SKY2000 (CDS V/145) | No licence or copyright statement in its ReadMe. |
| Tycho-2 (I/259), XHIP (V/137D) | Tycho-2's ReadMe says "License: CC-BY-NC-3.0 IGO". XHIP is a compilation built on Hipparcos with no licence of its own. |
| Gaia DR3 and lists derived from it | "Gaia data are distributed under the CC BY-NC 3.0 IGO license" (<https://www.cosmos.esa.int/web/gaia-users/license>), and Gaia does not cover the brightest stars. |
| HYG database | CC BY-SA 4.0, but compiled from Hipparcos and the Yale catalogue, so the same questions sit underneath it. |

## Planets, Sun and Moon: JPL DE421

- File: `de421.bsp`, unmodified, as distributed by NASA's Navigation and Ancillary
  Information Facility (NAIF) at JPL.
- Source: <https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/a_old_versions/de421.bsp>
- Terms: <https://naif.jpl.nasa.gov/naif/rules.html>, which say: "Redistribution of
  SPICE kernels distributed by NAIF is permitted as long as they have not been
  modified." and "Use of SPICE components in commercial products is allowed ... No
  fees or licensing are required. Acknowledgement of the use of NASA's SPICE system
  is encouraged."
- Acknowledgement: this software uses a SPICE kernel from NASA's NAIF at JPL.
  Ephemeris: Folkner, Williams and Boggs, "The Planetary and Lunar Ephemeris DE 421".

## Constellation lines

- File: `constellations.json`: the stick figures, Latin names and label positions.
- Taken from d3-celestial by Olaf Frohn (<https://github.com/ofrohn/d3-celestial>),
  BSD 3-Clause, copy in `LICENSE-d3-celestial.txt`. Its data notes give the source
  of the lines as the "IAU Constellation page, name positions and some line
  modifications by me".
- The IAU charts were, in the IAU's words, "produced in collaboration with Sky &
  Telescope magazine (Roger Sinnott and Rick Fienberg)", using Alan MacRobert's
  constellation patterns. The IAU releases its images and web texts "under the
  Creative Commons Attribution 4.0 International license". The IAU has since
  rebuilt its website, so these were read from archived copies:
  <https://web.archive.org/web/20250108164011/https://www.iau.org/public/themes/constellations/>
  and <https://web.archive.org/web/20241217/https://www.iau.org/copyright/>.
- Credit: IAU and Sky & Telescope. Licence text: <https://creativecommons.org/licenses/by/4.0/>
- Changes made: coordinates rounded, a prominence rank added, translated names removed.
  Using this data does not imply endorsement by the IAU.

The Milky Way on the poster is drawn from a small mathematical model written for
skyprint. No outside data file is used for it.

## Places: GeoNames

- Files: `cities.tsv.gz` (from `cities15000.txt`, places with over 15,000 people)
  with region names from `admin1CodesASCII.txt`, and `countries.tsv` (from `countryInfo.txt`).
- Source: <https://download.geonames.org/export/dump/>, <https://www.geonames.org/>
- Terms, from the readme in that folder: "This work is licensed under a Creative
  Commons Attribution 4.0 License". Licence text: <https://creativecommons.org/licenses/by/4.0/>
- Credit: GeoNames (geonames.org).
- Changes made: columns reduced to name, other Latin-script names, country, region,
  coordinates, population, time zone and a capital-city flag.

## Time zones: IANA Time Zone Database

- File: `tzdata.zip`, compiled from tzdata 2026f including its `backzone` file,
  with `tools/build_tz.py`.
- Source: <https://www.iana.org/time-zones>
- Terms, from its LICENSE file (<https://data.iana.org/time-zones/tzdb/LICENSE>):
  "Unless specified below, all files in the tz code and data (including this
  LICENSE file) are in the public domain." The exceptions it lists are three C
  source files, none of which is used here.

## Colour profile

- File: `sRGB-v2-micro.icc`, from Compact ICC Profiles by Clinton Ingram
  (<https://github.com/saucecontrol/Compact-ICC-Profiles>).
- Terms: CC0 1.0 Universal (public domain dedication), <https://creativecommons.org/publicdomain/zero/1.0/>

## Fonts

All are under the SIL Open Font License 1.1, and none declares a Reserved Font
Name. Each family's copyright line and the full licence are in its own file in
`fonts/`. The Cormorant Garamond, Jost and Noto Sans files are fixed-weight
instances cut from the families' variable fonts, with the names inside each file
set to match.

| Family | Files | Copyright | Notice |
|---|---|---|---|
| Cormorant Garamond | `Cormorant-Medium.ttf`, `Cormorant-MediumItalic.ttf` | Copyright 2015 the Cormorant Project Authors (github.com/CatharsisFonts/Cormorant) | `fonts/OFL-CormorantGaramond.txt` |
| Jost | `Jost-Regular.ttf`, `Jost-Medium.ttf` | Copyright 2020 The Jost Project Authors (https://github.com/indestructible-type) | `fonts/OFL-Jost.txt` |
| Noto Sans | `NotoSans-Medium.ttf` | Copyright 2022 The Noto Project Authors (https://github.com/notofonts/latin-greek-cyrillic) | `fonts/OFL-NotoSans.txt` |
| Noto Sans Arabic | `NotoSansArabic-Medium.ttf` | Copyright 2022 The Noto Project Authors (https://github.com/notofonts/arabic) | `fonts/OFL-NotoSansArabic.txt` |
| Noto Sans Bengali | `NotoSansBengali-Medium.ttf` | Copyright 2025 The Noto Project Authors (https://github.com/notofonts/bengali) | `fonts/OFL-NotoSansBengali.txt` |
| Noto Sans Devanagari | `NotoSansDevanagari-Medium.ttf` | Copyright 2022 The Noto Project Authors (https://github.com/notofonts/devanagari) | `fonts/OFL-NotoSansDevanagari.txt` |
| Noto Sans Hebrew | `NotoSansHebrew-Medium.ttf` | Copyright 2024 The Noto Project Authors (https://github.com/notofonts/hebrew) | `fonts/OFL-NotoSansHebrew.txt` |
| Noto Sans Tamil | `NotoSansTamil-Medium.ttf` | Copyright 2022 The Noto Project Authors (https://github.com/notofonts/tamil) | `fonts/OFL-NotoSansTamil.txt` |
| Noto Sans Thai | `NotoSansThai-Medium.ttf` | Copyright 2022 The Noto Project Authors (https://github.com/notofonts/thai) | `fonts/OFL-NotoSansThai.txt` |
| Noto Emoji | `NotoEmoji-Regular.ttf` | Copyright 2013 Google LLC | `fonts/OFL-NotoEmoji.txt` |

Source for all of them: <https://github.com/google/fonts/tree/main/ofl>.

Text in a script none of these fonts covers (Chinese, Japanese and Korean, for
example) is drawn with a font already on your computer. That font's letter shapes
then become part of your poster, under that font's own licence. skyprint tells you
which font it used when this happens.
