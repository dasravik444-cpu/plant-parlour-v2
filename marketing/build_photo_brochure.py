"""Brochure part 2: real photos of the plants Plant Parlour supplies (four A4 pages, same look as the price brochure).

    python marketing/build_photo_brochure.py --photos marketing/own/photos --phone "+91 98xxx xxxxx" [--png]
    -> marketing/own/Plant-Parlour-our-plants.pdf

The photos are the owner's own, unedited (only resized), and stay out of git like the phone number: the folder is
passed on the command line. Which photo goes where, and its label, is in PAGES below (file names 01.jpg ...).
"""
from __future__ import annotations

import argparse
import base64
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_brochure as B  # noqa: E402  (fonts, colours, icons, the print script)

# (photo, label) per section. Labels are plain names a buyer knows; no claims the photo does not show.
HERO = [("01", "Our nursery: watered every day, sheltered from the hard sun"), ("17", "Money plants, ready to hang"),
        ("02", "Anthurium")]
FLOWERING = [("19", "Bougainvillea"), ("25", "Bougainvillea in grow bags"), ("23", "Pomegranate in flower"),
             ("20", "Hibiscus"), ("21", "Coleus & snake plant"), ("04", "Coleus")]
FOLIAGE = [("10", "Peace lily"), ("11", "Aglaonema"), ("18", "Philodendron & money plant"), ("03", "Variegated aralia"),
           ("09", "Crotons & dracaena"), ("22", "Wandering Jew (Tradescantia)"), ("24", "Earth star (bromeliad)"),
           ("06", "Striped foliage & rubber plant"), ("14", "Jade plant")]
MORE = [("08", "Adenium (desert rose)"), ("15", "Star fruit"), ("05", "Young plants in grow bags"),
        ("07", "Mondo grass"), ("13", "Shrubs ready to plant")]
GRAFT = ("26", "A graft joint on a rubber plant")
# Small enough to attach to every outreach e-mail (about 2 MB), still sharp on a phone or a printout.
SCALE, QUALITY = 0.62, 74

CSS = B.CSS + f"""
.ph {{ border-radius: 12px; overflow: hidden; background: {B.PANEL}; }}
.ph img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
.cap {{ font-family: BSerif; font-weight: 600; font-size: 10.4pt; color: {B.NAVY}; margin-top: 6px; line-height: 1.25; }}
.hero {{ display: grid; grid-template-columns: 1.55fr 1fr; grid-template-rows: 62mm 62mm; gap: 12px; margin-top: 7mm; }}
.hero .big {{ grid-row: 1 / 3; }}
.hero .cell {{ display: flex; flex-direction: column; min-height: 0; }}
.hero .cell .ph {{ flex: 1; }}
.band {{ margin-top: 7mm; background: {B.NAVY}; color: #fff; border-radius: 16px; padding: 16px 22px; font-size: 12.2pt;
         line-height: 1.45; }}
.band b {{ color: {B.GOLD_L}; }}
.raw {{ display: inline-block; background: {B.GOLD_XL}; color: {B.NAVY}; border-radius: 20px; padding: 4px 12px;
        font-size: 8.2pt; font-weight: 700; letter-spacing: 1.6px; text-transform: uppercase; margin-top: 6mm; align-self: flex-start; }}
.g3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px 12px; }}
.g3 .ph {{ height: 65mm; }}
.g3.tall .ph {{ height: 84mm; }}
.lead {{ color: {B.GREY}; font-size: 10.6pt; margin: -4px 0 12px; }}
.graft {{ display: grid; grid-template-columns: 62mm 1fr; gap: 18px; background: {B.IVORY}; border: 1px solid {B.LINE};
          border-radius: 16px; padding: 14px; align-items: center; }}
.graft .ph {{ height: 62mm; }}
.graft h3 {{ font-family: BSerif; font-weight: 600; font-size: 19pt; color: {B.NAVY}; line-height: 1.15; }}
.graft h3 em {{ color: {B.GOLD}; }}
.graft p {{ font-size: 10.4pt; color: {B.INK}; margin-top: 8px; line-height: 1.5; }}
.graft .terms {{ display: flex; gap: 10px; margin-top: 10px; flex-wrap: wrap; }}
.graft .terms span {{ background: #E3F0E6; color: {B.LEAF_D}; border-radius: 16px; padding: 4px 11px; font-size: 9pt; font-weight: 700; }}
.g5 {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; }}
.g5 .ph {{ height: 34mm; }}
.g5 .cap {{ font-size: 9pt; }}
.care {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }}
.care div {{ display: flex; gap: 9px; align-items: center; border: 1px solid {B.LINE}; border-radius: 12px; padding: 10px;
             font-size: 9.4pt; font-weight: 600; color: {B.NAVY}; line-height: 1.3; }}
.care .i {{ width: 32px; height: 32px; border-radius: 50%; background: #E3F0E6; display: flex; align-items: center;
            justify-content: center; flex: none; }}
"""

EXTRA_ICONS = {
    "drop": '<path d="M12 3c-3 4.5-6 8-6 11a6 6 0 0 0 12 0c0-3-3-6.5-6-11z"/>',
    "shade": '<path d="M3 11h18l-9-7z"/><path d="M6 11v9M18 11v9M9 15h6"/>',
    "feed": '<path d="M6 8h12l-1 13H7z"/><path d="M9 8c0-3 1.5-5 3-5s3 2 3 5"/><path d="M10 13c1 2 3 2 4 0"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
}


def photo_uri(folder: Path, name: str, long_side: int = 1400) -> str:
    long_side = int(long_side * SCALE)
    """The photo, only resized (no filters), as an embedded JPEG."""
    from PIL import Image, ImageOps

    with Image.open(folder / f"{name}.jpg") as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((long_side, long_side))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=QUALITY, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def fig(folder: Path, item: tuple[str, str], cls: str = "", size: int = 1400) -> str:
    name, label = item
    return (f'<div class="{cls}"><div class="ph"><img src="{photo_uri(folder, name, size)}" alt="{B.esc(label)}"></div>'
            f'<div class="cap">{B.esc(label)}</div></div>')


def icon(name: str, color: str = B.LEAF_D) -> str:
    return (f'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
            f'stroke-linecap="round" stroke-linejoin="round">{EXTRA_ICONS[name]}</svg>')


def top(d: dict) -> str:
    return (f'<div class="top"><span class="mark">PLANT PARLOUR <i>&#10047;</i></span>'
            f'<span class="tag">Our plants · real photos</span></div>')


def foot(d: dict, n: int) -> str:
    return f'<div class="foot"><span>Plant Parlour · Plants & plant care · Kolkata</span><span>{n} / 4</span></div>'


def build_html(folder: Path, phone: str) -> str:
    d = {"phone": phone}
    hero = (f'<div class="hero">{fig(folder, HERO[0], "cell big", 1800)}{fig(folder, HERO[1], "cell")}'
            f'{fig(folder, HERO[2], "cell")}</div>')
    p1 = f"""<section class="page">{top(d)}
<span class="raw">Real photos · not edited</span>
<h1 style="margin-top:4mm">Real plants, <em>straight from our nursery.</em></h1>
<p class="sub">This is how our plants look today - grown, watered and kept healthy by us, ready to supply and set up at
your place. What you see is what you get.</p>
{hero}
<div class="band">We supply <b>flowering plants, ornamental plants, indoor and outdoor foliage, succulents, fruit plants
and seasonal plants</b> - every variety your space needs, at wholesale prices.</div>
<div class="strip"><span class="ask">Want these at your place? Just ask</span>{B.whatsapp(d)}</div>
{foot(d, 1)}</section>"""
    p2 = f"""<section class="page">{top(d)}
<div class="label" style="margin-top:9mm">Flowering plants</div>
<p class="lead">Colour for entrances, balconies, lobbies and events - in pots or grow bags.</p>
<div class="g3 tall">{"".join(fig(folder, x, size=1000) for x in FLOWERING)}</div>
<div class="band" style="margin-top:auto">Need a colour or a plant you don't see here? <b>Tell us - we source every
possible variety</b>, in the size and number you need.</div>
{foot(d, 2)}</section>"""
    p3 = f"""<section class="page">{top(d)}
<div class="label" style="margin-top:9mm">Indoor & ornamental foliage</div>
<p class="lead">Easy-care plants for offices, cafes, hotel rooms and AC spaces.</p>
<div class="g3">{"".join(fig(folder, x, size=1000) for x in FOLIAGE)}</div>
<div style="margin-top:auto"></div>{foot(d, 3)}</section>"""
    care = "".join(f'<div><span class="i">{icon(ic)}</span>{B.esc(t)}</div>' for ic, t in (
        ("drop", "Watered every day"), ("shade", "Kept in the right sun or shade"),
        ("feed", "Fed with fertiliser"), ("check", "Checked before delivery")))
    p4 = f"""<section class="page">{top(d)}
<div class="label" style="margin-top:9mm">Grafting: our own new plants</div>
<div class="graft">{fig(folder, GRAFT, size=1100)}<div>
<h3><b>We also graft plants</b> - <em>new colours and stronger plants.</em></h3>
<p>In <b>grafting</b>, the top of one plant (the <b>scion</b>) is joined to the stem and roots of another (the
<b>rootstock</b>). The two grow together into one plant: the strong roots of one, the flowers or leaves of the other.
This is how we grow sturdier plants, more colourful varieties and plants with several colours on one stem.</p>
<div class="terms"><span>Scion = the top</span><span>Rootstock = the roots</span><span>Grafting = joining them</span></div>
</div></div>
<div class="label">Succulents, fruit plants & young plants</div>
<div class="g5">{"".join(fig(folder, x, size=800) for x in MORE)}</div>
<div class="label">How we keep them healthy</div>
<div class="care">{care}</div>
<div class="cta" style="margin-top:7mm"><div><h2>Plants, and their care.</h2>
<p>We supply the plants and can look after them for you too - maintenance from ₹500 an hour, on the days you choose.</p></div>
<div class="wa"><small>WhatsApp us</small><div>{B.wa_badge(26)}{B.esc(phone)}</div></div></div>
{foot(d, 4)}</section>"""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Plant Parlour - our plants</title>'
            f"<style>{B.fonts_css()}\n{CSS}</style></head><body>{p1}{p2}{p3}{p4}</body></html>")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--photos", required=True, help="folder with 01.jpg, 02.jpg, ...")
    ap.add_argument("--phone", required=True)
    ap.add_argument("--out", default=str(B.HERE / "own" / "Plant-Parlour-our-plants.pdf"))
    ap.add_argument("--png", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "photos.html"
        src.write_text(build_html(Path(a.photos), a.phone.strip()), encoding="utf-8")
        js = Path(tmp) / "print.js"
        js.write_text(B.NODE, encoding="utf-8")
        png = str(out.with_name(out.stem + "-page%d.png")) if a.png else ""
        env = {**os.environ, "NODE_PATH": os.environ.get("NODE_PATH", "") or subprocess.run(
            ["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()}
        r = subprocess.run(["node", str(js), str(src), str(out), png], env=env)
        if r.returncode != 0:
            print("Too much for the pages: shorten a text or use fewer photos." if r.returncode == 3 else "Could not print the PDF.")
            return 1
    print(f"wrote {out} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
