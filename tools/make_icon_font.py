"""Build inputbot/ui/assets/inputbot-icons.ttf for Linux (and macOS) from Tabler Icons.

The UI uses Segoe Fluent Icons code points (e.g. U+E80F "Home"). That font only exists on
Windows, so this script builds a small icon font that puts a matching Tabler icon (MIT license)
at each of those same code points. On non-Windows systems the app loads it instead, without
any changes to UI code.

    python -m pip install fonttools
    # download @tabler/icons-webfont (dist/fonts/tabler-icons.ttf and dist/tabler-icons.css)
    python tools/make_icon_font.py path/to/tabler-icons.ttf path/to/tabler-icons.css
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "inputbot" / "ui" / "assets" / "inputbot-icons.ttf"
FAMILY = "InputBot Icons"

# Segoe Fluent Icons code point -> Tabler icon name
MAP = {
    0xE80F: "home", 0xE765: "keyboard", 0xE962: "mouse", 0xE8FD: "list-check",
    0xE7C8: "player-record", 0xE9D9: "activity", 0xE713: "settings", 0xE71A: "player-stop",
    0xE768: "player-play", 0xE8CB: "arrows-vertical", 0xE945: "bolt", 0xE8C8: "copy",
    0xE74D: "trash", 0xE74E: "device-floppy", 0xE7F8: "device-laptop", 0xEA18: "shield-lock",
    0xE8B7: "folder", 0xE946: "info-circle", 0xE81D: "current-location", 0xEDE1: "file-import",
    0xE8B5: "file-export", 0xE710: "plus", 0xE70F: "pencil", 0xE74A: "arrow-up",
    0xE74B: "arrow-down", 0xE77B: "user", 0xE7B3: "eye", 0xE7C2: "drag-drop",
    0xE7C9: "pointer", 0xE916: "clock", 0xE790: "color-picker", 0xE7C4: "app-window",
    0xE92E: "command",
}


def css_codepoints(css: str) -> dict[str, int]:
    pat = re.compile(r'\.ti-([a-z0-9-]+):before\s*\{\s*content:\s*"\\([0-9a-fA-F]+)"')
    return {name: int(cp, 16) for name, cp in pat.findall(css)}


def main(ttf: str, css: str) -> None:
    names = css_codepoints(Path(css).read_text(encoding="utf-8"))
    missing = [n for n in MAP.values() if n not in names]
    if missing:
        raise SystemExit(f"icons not found in the Tabler CSS: {missing}")
    font = TTFont(ttf)
    best = font.getBestCmap()
    glyph_for = {seg: best[names[name]] for seg, name in MAP.items()}
    # Ligature/layout tables aren't needed (icons are addressed by code point), and the
    # upstream GSUB doesn't parse cleanly, so drop them before subsetting.
    for tag in ("GSUB", "GPOS", "GDEF", "morx"):
        if tag in font:
            del font[tag]

    opts = subset.Options()
    opts.layout_features = []
    opts.name_IDs = ["*"]
    opts.notdef_outline = True
    sub = subset.Subsetter(opts)
    sub.populate(glyphs=sorted(set(glyph_for.values())))
    sub.subset(font)

    for table in font["cmap"].tables:
        if table.isUnicode():
            table.cmap = dict(glyph_for)
    for rec in font["name"].names:
        if rec.nameID in (1, 4, 16):
            rec.string = FAMILY
        elif rec.nameID == 6:
            rec.string = FAMILY.replace(" ", "")
        elif rec.nameID in (2, 17):
            rec.string = "Regular"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    font.save(OUT)
    print(f"wrote {OUT} ({OUT.stat().st_size:,} bytes, {len(MAP)} icons)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
