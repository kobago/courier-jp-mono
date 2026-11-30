# SPDX-License-Identifier: MIT
# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools>=4.50"]
# ///
"""Courier Prime に日本語グリフを合成して、ターミナル向けのフォントを作る。

日本語グリフは縮小したうえで下にずらし、字形の中心を
Courier Prime の英字の中心 + OFFSET em の高さに合わせる。

    uv run build.py                       # 全バリアント・全スタイルをビルド
    uv run build.py --variant BIZ --scale 0.88 --offset 0.04
    uv run build.py --install             # ~/.local/share/fonts に入れて fc-cache
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent
SOURCES = ROOT / "sources"
DIST = ROOT / "dist"
INSTALL_DIR = Path.home() / ".local/share/fonts/courier-jp-mono"

GF = "https://github.com/google/fonts/raw/main/"

FAMILY = "Courier JP Mono"

LATIN = {
    "Regular": "ofl/courierprime/CourierPrime-Regular.ttf",
    "Bold": "ofl/courierprime/CourierPrime-Bold.ttf",
    "Italic": "ofl/courierprime/CourierPrime-Italic.ttf",
    "BoldItalic": "ofl/courierprime/CourierPrime-BoldItalic.ttf",
}

# バリアント名 -> 太さごとの (ファイル, 可変フォントの wght)
JP = {
    "BIZ": {
        "Regular": ("ofl/bizudgothic/BIZUDGothic-Regular.ttf", None),
        "Bold": ("ofl/bizudgothic/BIZUDGothic-Bold.ttf", None),
    },
    "MPlus": {
        "Regular": ("ofl/mplus1code/MPLUS1Code[wght].ttf", 400),
        "Bold": ("ofl/mplus1code/MPLUS1Code[wght].ttf", 700),
    },
}

OWN_COPYRIGHT = "Copyright 2026 kobago (https://github.com/kobago/courier-jp-mono)"
LATIN_COPYRIGHT = ("Copyright 2015 The Courier Prime Project Authors "
                   "(https://github.com/quoteunquoteapps/CourierPrime)")
JP_COPYRIGHT = {
    "BIZ": ("Copyright 2022 The BIZ UDGothic Project Authors "
            "(https://github.com/googlefonts/morisawa-biz-ud-gothic)"),
    "MPlus": "Copyright 2021 The M+ FONTS Project Authors (https://github.com/coz-m/MPLUS_FONTS)",
}
LICENSE_DESC = ("This Font Software is licensed under the SIL Open Font License, Version 1.1. "
                "This license is available with a FAQ at: https://openfontlicense.org")
LICENSE_URL = "https://openfontlicense.org"

# スタイル -> (表示名, 使う日本語の太さ)
STYLES = {
    "Regular": ("Regular", "Regular"),
    "Bold": ("Bold", "Bold"),
    "Italic": ("Italic", "Regular"),
    "BoldItalic": ("Bold Italic", "Bold"),
}

# 字形の中心を測るときの代表文字
CJK_REF = "日本語漢字東京あいうアイウ"

DROP_TABLES = ("hdmx", "LTSH", "VDMX", "DSIG", "kern")


def fetch(path: str) -> Path:
    dest = SOURCES / Path(path).name
    if not dest.exists():
        SOURCES.mkdir(exist_ok=True)
        url = GF + urllib.parse.quote(path)
        print(f"  download {url}")
        with urllib.request.urlopen(url) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
    return dest


def bounds(glyphset, name):
    pen = BoundsPen(glyphset)
    glyphset[name].draw(pen)
    return pen.bounds


def latin_center(font: TTFont) -> float:
    """大文字の中心と小文字の中心の平均 (em 単位)。"""
    gs, cmap, upm = font.getGlyphSet(), font.getBestCmap(), font["head"].unitsPerEm
    h = bounds(gs, cmap[ord("H")])
    x = bounds(gs, cmap[ord("x")])
    return ((h[1] + h[3]) / 2 + (x[1] + x[3]) / 2) / 2 / upm


def cjk_center(font: TTFont) -> float:
    """代表文字のインクの上下中心の平均 (フォント単位)。"""
    gs, cmap = font.getGlyphSet(), font.getBestCmap()
    bs = [bounds(gs, cmap[ord(c)]) for c in CJK_REF if ord(c) in cmap]
    return sum((b[1] + b[3]) / 2 for b in bs) / len(bs)


def load_jp(path: Path, wght: int | None) -> TTFont:
    font = TTFont(path)
    if wght is not None and "fvar" in font:
        font = instantiateVariableFont(font, {"wght": wght})
    return font


def wanted(cp: int) -> str | None:
    """ターミナルで全角 (W/F) または半角カナ (H) として扱われる文字だけ取り込む。"""
    eaw = unicodedata.east_asian_width(chr(cp))
    if eaw in ("W", "F"):
        return "wide"
    if eaw == "H":
        return "half"
    return None


def set_names(font: TTFont, family: str, style_name: str, copyright_: str):
    name = font["name"]
    for nid in (0, 1, 2, 3, 4, 6, 13, 14, 16, 17, 21, 22, 25):
        name.removeNames(nameID=nid)
    ps_family = family.replace(" ", "")
    ps_style = style_name.replace(" ", "")
    full = f"{family} {style_name}"
    vendor_ver = font["head"].fontRevision
    values = {
        0: copyright_,
        1: family,
        2: style_name,
        3: f"{vendor_ver:.3f};{ps_family}-{ps_style}",
        4: full,
        6: f"{ps_family}-{ps_style}",
        13: LICENSE_DESC,
        14: LICENSE_URL,
    }
    for nid, v in values.items():
        name.setName(v, nid, 3, 1, 0x409)
        name.setName(v, nid, 1, 0, 0)


def build_cmap(mapping: dict[int, str]):
    cmap = newTable("cmap")
    cmap.tableVersion = 0
    cmap.tables = []
    for pid, eid, fmt in ((0, 3, 4), (3, 1, 4), (0, 4, 12), (3, 10, 12)):
        st = CmapSubtable.newSubtable(fmt)
        st.platformID, st.platEncID, st.language = pid, eid, 0
        st.cmap = {k: v for k, v in mapping.items() if fmt == 12 or k <= 0xFFFF}
        cmap.tables.append(st)
    return cmap


def build(variant: str, style: str, scale: float, offset: float) -> Path:
    style_name, jp_weight = STYLES[style]
    jp_path, wght = JP[variant][jp_weight]

    latin = TTFont(fetch(LATIN[style]))
    jp = load_jp(fetch(jp_path), wght)

    upm = latin["head"].unitsPerEm
    cell = latin["hmtx"][latin.getBestCmap()[ord("M")]][0]
    jp_upm = jp["head"].unitsPerEm

    # Italic の英字は中心がずれないよう Regular/Bold 側で測った値を使う
    ref_latin = TTFont(fetch(LATIN["Bold" if "Bold" in style else "Regular"]))
    target_c = (latin_center(ref_latin) + offset) * upm
    src_c = cjk_center(jp)

    k = scale * upm / jp_upm
    dy = target_c - k * src_c

    jp_gs = jp.getGlyphSet()
    jp_cmap = jp.getBestCmap()
    jp_hmtx = jp["hmtx"]

    mapping = dict(latin.getBestCmap())
    order = list(latin.getGlyphOrder())
    glyf = latin["glyf"]
    hmtx = latin["hmtx"]
    done: dict[tuple[str, str], str] = {}

    for cp, src in sorted(jp_cmap.items()):
        if cp in mapping:
            continue
        kind = wanted(cp)
        if kind is None:
            continue
        key = (src, kind)
        if key not in done:
            adv = cell * (2 if kind == "wide" else 1)
            src_adv = jp_hmtx[src][0]
            dx = (adv - k * src_adv) / 2

            rec = DecomposingRecordingPen(jp_gs)
            jp_gs[src].draw(rec)
            pen = TTGlyphPen(None)
            rec.replay(TransformPen(pen, (k, 0, 0, k, dx, dy)))
            g = pen.glyph()

            new = f"jp.{src}.{kind}"
            order.append(new)
            glyf.glyphs[new] = g
            g.recalcBounds(glyf)
            hmtx[new] = (adv, getattr(g, "xMin", 0))
            done[key] = new
        mapping[cp] = done[key]

    latin.setGlyphOrder(order)
    glyf.glyphOrder = order
    latin["cmap"] = build_cmap(mapping)
    for t in DROP_TABLES:
        if t in latin:
            del latin[t]

    os2 = latin["OS/2"]
    os2.ulCodePageRange1 |= 1 << 17  # JIS/Japan
    os2.recalcUnicodeRanges(latin)

    family = f"{FAMILY} {variant}"
    copyright_ = "\n".join([OWN_COPYRIGHT, LATIN_COPYRIGHT, JP_COPYRIGHT[variant]])
    set_names(latin, family, style_name, copyright_)

    DIST.mkdir(exist_ok=True)
    out = DIST / f"{family.replace(' ', '')}-{style}.ttf"
    latin.save(out)
    print(f"  {out.relative_to(ROOT)}  (+{len(done)} glyphs, scale={scale}, "
          f"center {src_c / jp_upm:.3f}em -> {target_c / upm:.3f}em)")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=JP, action="append", help="省略時は全部")
    ap.add_argument("--style", choices=STYLES, action="append", help="省略時は全部")
    ap.add_argument("--scale", type=float, default=0.9, help="日本語の縮小率 (既定 0.9)")
    ap.add_argument("--offset", type=float, default=0.05,
                    help="日本語の中心を英字の中心より何 em 上に置くか (既定 0.05)")
    ap.add_argument("--install", action="store_true", help=f"{INSTALL_DIR} に入れて fc-cache")
    a = ap.parse_args()

    outs = []
    for v in a.variant or JP:
        print(f"[{v}]")
        for s in a.style or STYLES:
            outs.append(build(v, s, a.scale, a.offset))

    if a.install:
        INSTALL_DIR.mkdir(parents=True, exist_ok=True)
        for o in outs:
            shutil.copy2(o, INSTALL_DIR / o.name)
        subprocess.run(["fc-cache", "-f", str(INSTALL_DIR)], check=True)
        print(f"installed to {INSTALL_DIR}")


if __name__ == "__main__":
    main()
