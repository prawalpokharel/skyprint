import io
import struct

import pytest

from skyprint.cli import main, run


def png_size(path):
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_example_command_writes_a_poster(tmp_path):
    out = tmp_path / "poster.png"
    log = io.StringIO()
    paths = run(["2019-06-14 23:00", "Paris, France", "--title", "The night we met",
                 "--size", "8x10", "--dpi", "72", "-o", str(out)], out=log)
    assert paths == [out]
    assert png_size(out) == (576, 720)
    text = log.getvalue()
    assert "Paris, Île-de-France, France" in text and "Waxing Gibbous" in text and "Jupiter" in text


def test_default_size_is_18x24_at_300_dpi(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    paths = run(["2019-06-14 23:00", "Paris, France", "--title", "The night we met", "-q"])
    assert paths[0].name == "the-night-we-met-2019-06-14.png"
    assert png_size(tmp_path / paths[0]) == (5400, 7200)


def test_svg_and_pdf(tmp_path):
    stem = tmp_path / "sky"
    paths = run(["2000-01-01 00:00", "40.7,-74", "--theme", "ink", "--size", "8x10", "--dpi", "72",
                 "--format", "png,svg,pdf", "-o", str(stem), "-q"])
    assert [p.suffix for p in paths] == [".png", ".svg", ".pdf"]
    assert "<svg" in paths[1].read_text(encoding="utf-8")[:400]
    assert paths[2].read_bytes()[:5] == b"%PDF-"


@pytest.mark.parametrize("theme", ["midnight", "ink", "classic", "blueprint", "noir", "dusk", "forest"])
def test_every_theme_renders(tmp_path, theme):
    out = tmp_path / f"{theme}.png"
    run(["2021-09-04 20:45", "Austin, TX", "--theme", theme, "--size", "8x10", "--dpi", "72",
         "--star-names", "-o", str(out), "-q"])
    assert out.stat().st_size > 20_000


@pytest.mark.parametrize("argv, expect", [
    (["2019-06-14 21:30", "Xyzzyville"], "couldn't find a place"),
    (["not a date", "Paris"], "couldn't read"),
    (["2019-06-14 21:30", "Paris", "--theme", "neon"], "no theme called"),
    (["2019-06-14 21:30", "Paris", "--size", "big"], "don't understand the size"),
    (["2019-06-14 21:30", "Paris", "-o", "poster.gif"], "can't write"),
    (["2019-06-14 21:30", "Paris", "--tz", "Mars/Olympus"], "don't know the timezone"),
    (["1700-01-01 21:30", "Paris"], "outside the range"),
    (["2019-06-14 21:30"], "need a date and a place"),
])
def test_mistakes_get_plain_english(argv, expect, capsys):
    assert main(argv) == 2
    err = capsys.readouterr().err
    assert expect in err
    assert "Traceback" not in err


def test_lists(capsys):
    assert main(["--themes"]) == 0
    assert "blueprint" in capsys.readouterr().out
    assert main(["--sizes"]) == 0
    assert "phone" in capsys.readouterr().out
