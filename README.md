# skyprint ✦

**Stop paying $60 for the night-sky poster of your anniversary.** One command turns any date, time and place into a star map sized for printing. Free, offline, yours.

> **For personal, non-commercial use.** The star positions come from ESA's Hipparcos Catalogue (Credit: ESA), which ESA licenses under CC BY-NC 3.0 IGO. Make posters for yourself and as gifts. Selling them needs ESA's permission first. [Details below.](#data-sources-and-licences)

```bash
pipx install git+https://github.com/prawalpokharel/skyprint
```

```bash
skyprint "2019-06-14 23:00" "Paris, France" --title "The night we met"
```

![Typing the skyprint command in a terminal, then the finished poster appears](docs/demo.gif)

<p align="center">
  <img src="examples/the-night-we-met.png" width="32%" alt="Midnight theme: the sky over Paris on 14 June 2019">
  <img src="examples/new-millennium-ink.png" width="32%" alt="Ink theme: the sky over New York at midnight on 1 January 2000">
  <img src="examples/one-small-step-blueprint.png" width="32%" alt="Blueprint theme: the sky over Houston on the night of the Moon landing">
</p>

That command writes `the-night-we-met-2019-06-14.png`: 18 × 24 inches at 300 dpi (5,400 × 7,200 pixels), with an sRGB colour profile inside. Print shops and photo-print services take that as it is. If yours asks for bleed, see [Printing](#printing). It took 6 to 12 seconds in our runs on an Apple-silicon Mac.

## What you get

- **The real sky.** About 2,500 stars exactly where they were, sized by brightness, with the 88 constellations drawn in.
- **The Moon in its true phase**, the planets you could have seen (Mercury to Saturn), and the band of the Milky Way.
- **Your words underneath**: a title, the place, its coordinates and the date. A small credit to ESA for the star data sits at the foot.
- **7 themes and 11 sizes**, from A4 to 24 × 36 in, plus a phone wallpaper.
- **PNG, SVG or PDF**, with optional bleed for a print shop.
- **Nothing leaves your computer.** No account, no internet, no tracking. Stars, cities and fonts are all inside the package.

## Install

You need Python 3.9 or newer. If you don't have `pipx`, [install it first](https://pipx.pypa.io/stable/installation/) (it's a one-liner too).

```bash
pipx install git+https://github.com/prawalpokharel/skyprint
```

Or try it once without installing, using [uv](https://docs.astral.sh/uv/):

```bash
uvx --from git+https://github.com/prawalpokharel/skyprint skyprint "2019-06-14 23:00" "Paris, France"
```

From a downloaded copy of this folder: `pipx install .`

## Use it

```
skyprint "DATE TIME" "PLACE" [options]
```

**Date and time** are the local time at that place. Any of these work: `"2019-06-14 21:30"`, `"14 June 2019 9:30pm"`, `"June 14, 2019"` (10 PM is assumed), `tonight`, `now`.

**Place** is a city (`"Paris, France"`, `"Austin, TX"`, `"Victoria, BC"`, `"New York"`) or coordinates (`"27.7172,85.3240"`). About 34,000 cities with more than 15,000 people are built in, with their older and alternative names (`Calcutta`, `Bombay`, `St Petersburg`). A country gives its capital and a region its largest city (`Nepal`, `Tuscany`). skyprint always prints the place it settled on, with its region, country and coordinates. Whenever another place has the same name (London, Ontario as well as London, England) it lists the others and how to pick one. It never swaps your name for a different one that merely looks similar. For a village, a beach or your backyard, right-click the spot in any maps app, copy the coordinates and paste them in. Southern and western coordinates with a minus sign work as they are: `"-33.8688,151.2093"`.

```bash
# Cream paper, black ink, A3
skyprint "1 January 2000 00:00" "New York" --title "A new millennium" --theme ink --size a3

# A birth poster, with the place written your way
skyprint "2023-03-02 04:12" "51.5072,-0.1276" --title "Welcome, Mia" --place-label "St Thomas' Hospital, London"

# Phone wallpaper
skyprint "2021-09-04 20:45" "Austin, TX" --title "Emma & Jack" --theme dusk --size phone

# Your own language, and emoji
skyprint "2022-12-08 22:00" "Kathmandu" --title "हाम्रो रात" --place-label "काठमाडौं"
skyprint "2019-06-14 23:00" "Paris" --title "Emma ❤ Jack"

# A PDF for a print shop, with 3 mm of bleed
skyprint tonight "Kathmandu" --theme blueprint --star-names --format pdf --bleed 3mm

# A title on two lines
skyprint "2019-06-14 23:00" "Paris" --title "Emma & Jack\nThe night we met"
```

### Any language

The title and place label can be in Latin, Greek, Cyrillic, Devanagari (Hindi, Nepali, Marathi), Arabic, Hebrew, Thai, Bengali or Tamil, with letters joined and ordered properly, plus simple emoji drawn in the poster's ink colour. Those fonts are built in. Chinese, Japanese, Korean and other scripts are not built in, because their fonts are many megabytes each. They are drawn with a font from your computer when one is installed, and skyprint tells you which. That font's letter shapes become part of the poster under its own licence, which is fine for a print on your wall and worth checking before you share the file widely. If nothing can print a character, skyprint tells you which one and saves nothing, so you never get a poster with empty boxes on it.

### Themes

| `--theme` | Look |
|---|---|
| `midnight` (default) | deep navy sky, white stars, warm gold planets |
| `ink` | black ink on warm cream paper |
| `classic` | white paper with a midnight-blue sky disc |
| `blueprint` | engineer's blueprint with a measuring grid |
| `noir` | pure black and white |
| `dusk` | plum twilight with rose-gold details |
| `forest` | dark evergreen with pale mint stars |

<p align="center">
  <img src="examples/classic.png" width="32%" alt="Classic theme: Sydney on 25 December 1995">
  <img src="examples/nepali-forest.png" width="32%" alt="Forest theme with a Nepali title: Kathmandu on 8 December 2022">
  <img src="examples/phone-wallpaper-dusk.png" width="20%" alt="Dusk theme as a phone wallpaper">
</p>

A title that is too wide is wrapped onto a second or third line. Type `\n` where you want a line to end. Past 120 characters, or when a line still cannot fit at a readable size, skyprint asks you to shorten it.

### Sizes

`--size` takes `18x24` (default), `24x36`, `12x16`, `8x10`, `a2`, `a3`, `a4`, `letter`, `square`, `phone`, `desktop`, or your own: `16x20`, `50x70cm`, `1080x1920px`.

### Printing

What the files contain, so you can match them to what your printer asks for:

- **PNG**: the exact pixel size for your paper at `--dpi` (300 by default), with an sRGB profile embedded.
- **PDF**: stars, lines and lettering are vector shapes. Text is stored as outlines, and the few labels set as text use embedded TrueType fonts. The soft sky background and Milky Way glow are one image, stored at full print resolution. The file has a TrimBox and BleedBox, and an sRGB output intent of the PDF/A kind (`GTS_PDFA1`), which is the usual way to say that the colours are sRGB.
- **SVG**: the same, for editing in Inkscape or Illustrator.
- **`--bleed 3mm`** (or `0.125in`) extends the paper colour past the trim edge on every side. The page content does not move. All text and the chart sit well inside the edge: nothing comes closer to it than 8% of the page width.
- PDF and SVG files come out byte-for-byte identical every time you run the same command.

Colours are sRGB. skyprint does not convert to CMYK, and the files do not claim to be PDF/X or PDF/A. A print shop converts sRGB as a matter of course, but if yours insists on CMYK or PDF/X, convert the PDF in their preferred tool.

### All options

| Option | What it does |
|---|---|
| `-t, --title "..."` | headline under the chart |
| `--place-label "..."` | text to print in place of the city name |
| `--theme NAME` | colour theme (`skyprint --themes` lists them) |
| `--size NAME` | paper size (`skyprint --sizes` lists them) |
| `--dpi N` | print resolution, default 300 |
| `-o, --output FILE` | file or folder to save to; the ending picks the format. A file already there is replaced, and skyprint says so |
| `--format png,svg,pdf` | one or several formats |
| `--bleed 3mm` | extra background past the trim edge, for a print shop |
| `--tz NAME` | timezone of the time you typed, e.g. `Europe/Paris`, or an offset from UTC such as `+02:00` |
| `--later` | when the clocks went back and your time happened twice, use the second one |
| `--24h` | print the time as 21:30 |
| `--no-time` | leave the time of day off the caption |
| `--star-names` | label the brightest stars |
| `--no-lines`, `--no-names` | hide constellation lines or names |
| `--no-milky-way`, `--no-planets`, `--no-moon`, `--no-sun` | hide those |
| `--mag-limit N` | faintest stars to draw (default 6.0, the naked-eye limit) |
| `--no-credit` | leave the "Credit: ESA" line off the poster (see below) |

## How to read the chart

The circle is the whole sky as you would see it lying on your back. The edge is the horizon and the middle is straight overhead. North is at the top. East is on the **left**, because you are looking up at the sky and not down at a map.

## Is it accurate?

Positions are calculated by [Skyfield](https://rhodesmill.org/skyfield/) from the Hipparcos star catalogue and NASA JPL's DE421 ephemeris, including each star's own motion across the years and the bending of light by the air near the horizon.

How that is checked:

- **Against astropy**, a separate astronomy library with its own code: Vega, Sirius and Arcturus as seen from Paris in 2019 and in 1900 agree to better than 0.01° (in our runs, to 0.0002°). Those reference numbers are stored in the tests.
- **Against known events**: the full Moon of the July 2019 lunar eclipse, the new Moon of the August 2017 solar eclipse, and the crescent on the night of Apollo 11.
- **Against Skyfield called directly**, to better than 0.02°. This one only shows that skyprint hands Skyfield the right inputs. It is not an independent check of the astronomy.

Things to know:

- Dates from 1900 to 2052 are supported.
- **Before 1970, check the clock time.** Time zones were less orderly then, and records are patchier. skyprint carries its own full copy of the time zone database, including each place's history before 1970 (wartime time in Oslo or Copenhagen, Amsterdam's old 20-minute offset), so every computer gives the same answer. It still prints a caution for those dates and shows the offset it used. If you know better, pass it yourself: `--tz "+01:00"`.
- Refraction near the horizon uses ordinary sea-level air (10 °C, 1010 mbar). It lifts things on the horizon by about half a degree and changes almost nothing higher up.
- Planets are sized by brightness on the same scale as the stars, so Venus is drawn larger than Jupiter, and both larger than Sirius.
- If you pick a time when the Sun was still up, skyprint tells you and draws the Sun. The stars shown are the ones that were hidden behind the daylight. `--no-sun` hides it.
- The Milky Way is a smooth model of the galaxy's band placed with real galactic coordinates. It shows where the band was. It is an illustration, with no claim to match a photograph cloud for cloud.
- For coordinates, the timezone is taken from the nearest built-in city. If you are far from any city, add `--tz`.
- If your time falls in a daylight-saving change (an hour that was skipped or happened twice), skyprint says what it used.
- The very first run on a computer takes a little longer while fonts are set up.

## Data sources and licences

Everything below is bundled inside the package, so nothing is downloaded when you run it. Each publisher's terms were read on its own website on 9 December 2026. The exact wording, links and what was changed in each file are in [NOTICES.md](src/skyprint/data/NOTICES.md).

| Data | Source | Terms |
|---|---|---|
| Stars (8,870 to magnitude 6.5) | [Hipparcos Catalogue](https://www.cosmos.esa.int/web/hipparcos/catalogues), ESA 1997. **Credit: ESA** | **[CC BY-NC 3.0 IGO](https://creativecommons.org/licenses/by-nc/3.0/igo/): non-commercial use only.** Commercial use needs ESA's authorisation |
| Sun, Moon and planet positions | JPL DE421 ephemeris, an unmodified SPICE kernel from [NASA's NAIF](https://naif.jpl.nasa.gov/naif/rules.html) | NAIF's rules: unmodified kernels may be redistributed, commercial use is allowed, no fee or licence needed, acknowledgement encouraged |
| Constellation lines and Latin names | [d3-celestial](https://github.com/ofrohn/d3-celestial) by Olaf Frohn, who took the figures from the IAU's constellation charts, made by the IAU and Sky & Telescope | BSD 3-Clause for d3-celestial ([text](src/skyprint/data/LICENSE-d3-celestial.txt)); CC BY 4.0 for the IAU charts. Credit: IAU and Sky & Telescope |
| Cities, regions and countries | [GeoNames](https://www.geonames.org/) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Time zones | [IANA Time Zone Database](https://www.iana.org/time-zones) 2026f, with its `backzone` history | Public domain |
| Colour profile | [Compact ICC Profiles](https://github.com/saucecontrol/Compact-ICC-Profiles) sRGB v2 micro | CC0 |
| Fonts | [Cormorant Garamond](https://github.com/CatharsisFonts/Cormorant), [Jost](https://github.com/indestructible-type/Jost), and from the [Noto project](https://github.com/notofonts): Noto Sans, Noto Sans Devanagari, Arabic, Hebrew, Thai, Bengali, Tamil, and Noto Emoji | SIL Open Font License 1.1, with each family's own copyright notice in [fonts/](src/skyprint/data/fonts) |

**The credit line.** ESA's terms for the catalogue "require users to acknowledge ESA using “Credit: ESA”". So every poster carries a small line at the foot: "Star data: Hipparcos Catalogue · Credit: ESA". `--no-credit` removes it, which is fine for a print that stays on your own wall. Keep it on anything you share or post.

**Why the non-commercial limit.** We looked twice for a star catalogue to magnitude 6 or fainter whose publisher clearly allows commercial use, and did not find one. The Yale Bright Star Catalogue, SKY2000, the SAO catalogue, FK5 and FK6 carry no licence at all, and NASA's archive says of the Yale catalogue that it is provided "solely for the purposes of scientific research" and that NASA "does not own the copyright and, therefore, does not control the licensing for commercial usage". Tycho-2 and Gaia are under the same ESA terms as Hipparcos. The HYG database is CC BY-SA but is compiled from those same sources. So skyprint keeps Hipparcos and says plainly what ESA asks. To sell posters, write to ESA at the address in [NOTICES.md](src/skyprint/data/NOTICES.md). This is our reading of the publishers' pages and not legal advice.

The Milky Way is drawn from a small model written for skyprint, with no outside data. `tools/build_data.py` and `tools/build_tz.py` rebuild the bundled data from the original downloads.

Built with [Skyfield](https://rhodesmill.org/skyfield/) (MIT), [Matplotlib](https://matplotlib.org/), [NumPy](https://numpy.org/), [Pillow](https://python-pillow.org/) and [HarfBuzz](https://harfbuzz.github.io/) (through uharfbuzz) for text shaping.

## Development

```bash
git clone https://github.com/prawalpokharel/skyprint && cd skyprint
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

`tools/make_demo_gif.py` rebuilds the demo GIF above (it needs ffmpeg). `tools/build_data.py` and `tools/build_tz.py` rebuild the bundled data.

## Licence

MIT for the code. See [LICENSE](LICENSE). The bundled data and fonts keep their own terms, listed above and in [NOTICES.md](src/skyprint/data/NOTICES.md). The star catalogue is for non-commercial use only, so the package as a whole is not plain MIT. Its metadata says so: `MIT AND LicenseRef-CC-BY-NC-3.0-IGO AND CC-BY-4.0 AND BSD-3-Clause AND OFL-1.1 AND CC0-1.0`.
