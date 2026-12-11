#!/usr/bin/env python3
"""Photo witness as a second slide: OPTION samples for one page (journal-handwritten-web #451;
docs/decisions.md, Left open 23).

The author settled one image per page (#253) and left open "whether a photo witness becomes a
second slide where one exists". This tool renders the choices side by side so he can rule; it
chooses nothing, posts nothing and changes nothing in tools/facsimile_post.py's output.

    python3 tools/witness_slide_options.py --page diary1 --photo PATH [--photo PATH ...] \
        [--witness WIT_ID ...] --out DIR [--date YYYY-MM-DD] [--register FILE]

Options (the order is not a ranking):
    00                        the post as decided today: facsimile_post.post_slide(), one slide, unchanged
    pN-after-whole            slide 1 the page, slide 2 photo N fitted whole
    pN-before-whole           slide 1 photo N fitted whole, slide 2 the page
    pN-after-region           as pN-after-whole, photo N cropped to the page's region
    pN-before-region          as pN-before-whole, photo N cropped to the page's region
The two region options exist only where source/witnesses.json gives a region for that photo: pass
`--witness WIT_ID` once per `--photo`, in the same order, naming a `kind: photo` record linked to a
piece on the page that carries `region: {x, y, w, h}` (fractions of the photo, after its Exif
orientation). Today's register schema has no `region` field, so with the committed register no
region option is made; the sheet and manifest say so.

A photo slide has the same look as slide 1: facsimile_post.post_slide() itself (flat mid grey
POST_GREY, the SHADOW_* soft shadow, POST_W x POST_H, POST_MARGIN), so it is never shown above its
true size. Each slide is a fresh baseline JPEG from pixels (facsimile_post.save_jpeg): no Exif, XMP,
GPS, ICC or IPTC segment of the photo is carried (Left open 8 is still open), and the tool checks
that with facsimile_gate.check_metadata.

For each option: the alt-text lines it would need, from today's metadata template
(facsimile_post.post_alt_lines; a photo slide's line is that template with "Photo of" for "Scan
of"), each at most 100 characters, and facsimile_gate.check_limits on its slides, with today's
caption and tags for the page.

DIR must be outside the repository (never under site/, studio/, studio-cf/, playground/ or
release/posts/): the photos are never committed. It receives:
    index.html             the contact sheet: each option's slides and parameters only, the pixel
                           size of each photo as shown and as captured. No recommendation, nothing
                           preselected, no interpretive text.
    <key>/slide-N.jpg      1080 x 1350
    manifest.json          per option: parameters, slides (sha256, geometry), alt lines, limits,
                           "chosen": false; "chosen": null and "recommended": null at the top. No
                           photo path or file name.

Exit codes: 0 written, 64 refused (usage, --out, a photo or witness that cannot be used).
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import sys
from datetime import date as _date
from pathlib import Path

import PIL
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_gate as fg  # noqa: E402
import facsimile_post as fp  # noqa: E402

TOOL_VERSION = "witness-slide-options/1"
REGISTER = ROOT / "source" / "witnesses.json"
FORBIDDEN_OUT = tuple(ROOT / p for p in ("site", "studio", "studio-cf", "playground", "release/posts"))
USAGE = ("usage: python3 tools/witness_slide_options.py --page PAGE --photo PATH [--photo PATH ...] "
         "[--witness WIT_ID ...] --out DIR [--date YYYY-MM-DD] [--register FILE]")
ORDERS = ("after", "before")      # the photo after the page (slide 2) or before it (slide 1)
FITS = ("whole", "region")


class Refused(Exception):
    code = 64


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _inside(p: Path, parent: Path) -> bool:
    try:
        Path(p).resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def check_out(out: Path) -> None:
    for bad in FORBIDDEN_OUT:
        if _inside(out, bad):
            raise Refused(f"--out under {bad.relative_to(ROOT)}/ is never allowed")
    if _inside(out, ROOT):
        raise Refused("--out is inside the repository: use a folder outside it (the photos are never committed)")


# ------------------------------------------------------------------ inputs

def load_photo(path: Path) -> tuple[Image.Image, list[int]]:
    """-> (the photo as RGB pixels, upright by its Exif orientation; its captured size [w, h] as stored)."""
    path = Path(path)
    if _inside(path, ROOT):
        raise Refused("a --photo inside the repository is refused: keep the photo outside it")
    try:
        with Image.open(path) as im:
            captured = [im.width, im.height]
            upright = ImageOps.exif_transpose(im)
            img = upright.convert("RGB")
    except (OSError, ValueError) as e:
        raise Refused(f"a photo could not be read: {type(e).__name__}") from None
    # A new image from the pixels alone: nothing from the file's info (Exif, XMP, ICC, GPS) travels.
    return Image.frombytes("RGB", img.size, img.tobytes()), captured


def load_register(path: Path) -> list[dict]:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"the witness register could not be read: {type(e).__name__}") from None
    recs = doc.get("witnesses") if isinstance(doc, dict) else None
    if not isinstance(recs, list):
        raise Refused("the witness register has no `witnesses` list")
    return [r for r in recs if isinstance(r, dict)]


def region_of(rec: dict) -> tuple[float, float, float, float] | None:
    """The record's region {x, y, w, h} as fractions of the photo, or None when it gives none."""
    r = rec.get("region")
    if r is None:
        return None
    try:
        x, y, w, h = (float(r[k]) for k in ("x", "y", "w", "h"))
    except (TypeError, KeyError, ValueError):
        raise Refused(f"{rec.get('id')}: region must be {{x, y, w, h}}, fractions of the photo") from None
    if not (0 <= x < 1 and 0 <= y < 1 and 0 < w <= 1 - x + 1e-9 and 0 < h <= 1 - y + 1e-9):
        raise Refused(f"{rec.get('id')}: region lies outside the photo")
    return x, y, w, h


def witness_for(records: list[dict], wid: str, pieces: set[str], page: str) -> dict:
    match = [r for r in records if r.get("id") == wid]
    if not match:
        raise Refused(f"{wid}: not in the witness register")
    rec = match[0]
    if rec.get("kind") != "photo":
        raise Refused(f"{wid}: kind {rec.get('kind')!r}, not a photo")
    piece = (rec.get("link") or {}).get("pieceId")
    if piece not in pieces:
        raise Refused(f"{wid}: linked to {piece!r}, not a piece on page {page}")
    return rec


def crop_box(size: tuple[int, int], region) -> tuple[int, int, int, int]:
    x, y, w, h = region
    W, H = size
    x0, y0 = int(round(x * W)), int(round(y * H))
    x1, y1 = min(W, int(round((x + w) * W))), min(H, int(round((y + h) * H)))
    if x1 <= x0 or y1 <= y0:
        raise Refused("the region is empty at this photo's size")
    return x0, y0, x1, y1


# ------------------------------------------------------------------ slides and text

def photo_slide(photo: Image.Image, box=None) -> tuple[Image.Image, dict]:
    """The photo (or its region) on the look of slide 1, and its geometry for facsimile_gate.check_scale
    (scan = the photo's true size, source = the part drawn, drawn = its size on the slide)."""
    part = photo.crop(box) if box is not None else photo
    geo: list[dict] = []
    img = fp.post_slide(part, geo)
    g = dict(geo[0], scan=[photo.width, photo.height])
    return img, g


def photo_alt(card: dict) -> str:
    """A photo slide's alt text: today's template (facsimile_post.post_alt_lines) with "Photo of" for
    "Scan of", shortened the same way (the medium left out) when it would pass ALT_MAX."""
    t, o = dict(card["text"]), dict(card["object"])
    counts = f"{fp.counted(t['lines'], 'line')} in {fp.counted(t['stanzas'], 'block')}"
    text = f"Photo of a handwritten page, {o['medium']}, {counts}. {o['id']}."
    if len(text) > fp.ALT_MAX:
        text = f"Photo of a handwritten page, {counts}. {o['id']}."
    return text


def save(img: Image.Image, path: Path) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    fp.save_jpeg(img, path)
    return path.read_bytes()


def page_inputs(page: str, when: str, root: Path = ROOT):
    inp = fp.Inputs(root)
    if page not in inp.pages:
        raise Refused(f"unknown page {page}")
    scan = inp.scan_path(page)
    if not scan.exists():
        raise Refused(f"no page scan for {page}")
    scan_bytes = scan.read_bytes()
    with Image.open(scan) as im:
        img = im.convert("RGB")
    card = fp.build_card(inp, page, when, scan_bytes, img)
    texts = fp.package_texts(card, fp.tags_for(inp.set, card), inp.set, inp.visuals)
    pieces = {it.get("id") for it in inp.items_on(page)}
    return inp, img, card, texts, pieces


def build(page: str, photos: list[Path], out: Path, witnesses: list[str] | None = None,
          when: str | None = None, register: Path = REGISTER, root: Path = ROOT) -> dict:
    if not photos:
        raise Refused(USAGE)
    out = Path(out)
    check_out(out)
    for path in photos:
        if _inside(path, out):
            raise Refused("a --photo inside --out is refused: keep source photos outside the output folder")
    witnesses = list(witnesses or [])
    if witnesses and len(witnesses) != len(photos):
        raise Refused("give --witness once per --photo, in the same order, or not at all")
    when = when or _date.today().isoformat()
    inp, scan_img, card, texts, pieces = page_inputs(page, when, root)
    page_alt = texts["alt.txt"].splitlines()[0]
    caption, tags = texts["caption.txt"], texts["tags.txt"].split()
    records = load_register(register) if witnesses else []

    loaded = []
    for i, path in enumerate(photos, 1):
        img, captured = load_photo(path)
        rec = witness_for(records, witnesses[i - 1], pieces, page) if witnesses else None
        region = region_of(rec) if rec else None
        loaded.append({"n": i, "img": img, "captured": captured, "witness": rec.get("id") if rec else None,
                       "region": region})

    out.mkdir(parents=True, exist_ok=True)
    page_geo: list[dict] = []
    page_img = fp.post_slide(scan_img, page_geo)
    options = []
    written_files: dict[str, str] = {}

    def write_option(key: str, params: dict, slides: list[tuple[Image.Image, dict, str]]) -> None:
        recs, paths, geometry, alt = [], [], [], []
        for n, (img, geo, alt_text) in enumerate(slides, 1):
            name = f"{key}/slide-{n}.jpg"
            body = save(img, out / name)
            written_files[name] = sha256(body)
            paths.append(out / name)
            geometry.append({"slide": f"slide-{n}.jpg", **geo})
            alt.append(f"Slide {n}: {alt_text}")
            recs.append({"file": name, "sha256": written_files[name], "geometry": geo})
        res = fg.check_limits(paths, caption, tags, alt, geometry)
        options.append({"key": key, "chosen": False, "parameters": params, "slides": recs, "alt": alt,
                        "limits": {n: {"ok": res[n][0], "detail": res[n][1]} for n in fg.LIMIT_NAMES}})

    page_alt_text = page_alt.split(": ", 1)[1]
    write_option("00", {"slides": 1, "photo": None, "order": None, "fit": None},
                 [(page_img, page_geo[0], page_alt_text)])
    unavailable = []
    for ph in loaded:
        for fit in FITS:
            if fit == "region" and ph["region"] is None:
                unavailable.append({"photo": ph["n"], "fit": "region",
                                    "why": ("no --witness given for this photo" if ph["witness"] is None
                                            else f"{ph['witness']} gives no region in the register")})
                continue
            box = crop_box(ph["img"].size, ph["region"]) if fit == "region" else None
            p_img, p_geo = photo_slide(ph["img"], box)
            p_alt = photo_alt(card)
            for order in ORDERS:
                key = f"p{ph['n']}-{order}-{fit}"
                params = {"slides": 2, "photo": ph["n"], "order": order, "fit": fit,
                          "photo_slide": 2 if order == "after" else 1, "witness": ph["witness"],
                          "photo_captured_px": ph["captured"], "photo_upright_px": [ph["img"].width, ph["img"].height],
                          "photo_source_px": p_geo["source"], "photo_shown_px": p_geo["drawn"],
                          "region": (dict(zip("xywh", ph["region"])) if fit == "region" else None)}
                pair = [(page_img, page_geo[0], page_alt_text), (p_img, p_geo, p_alt)]
                write_option(key, params, pair if order == "after" else pair[::-1])

    manifest = {"tool": TOOL_VERSION, "pillow": PIL.__version__, "page": page, "id": inp.vf(page),
                "date": when, "chosen": None, "recommended": None, "options": options,
                "unavailable": unavailable, "photos": len(loaded),
                "post_look": {"size": [fp.POST_W, fp.POST_H], "margin": fp.POST_MARGIN, "grey": list(fp.POST_GREY),
                              "shadow_offset": list(fp.SHADOW_OFFSET), "shadow_blur": fp.SHADOW_BLUR,
                              "shadow_opacity": fp.SHADOW_OPACITY}}
    sheet_bytes = sheet(manifest).encode("utf-8")
    (out / "index.html").write_bytes(sheet_bytes)
    written_files["index.html"] = sha256(sheet_bytes)
    manifest["files"] = dict(sorted(written_files.items()))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


# ------------------------------------------------------------------ the contact sheet

def _px(v) -> str:
    return f"{v[0]} x {v[1]} px" if v else "-"


def sheet(manifest: dict) -> str:
    def dl(pairs):
        return "<dl>" + "".join(f"<dt>{html.escape(k)}</dt><dd>{html.escape(str(v))}</dd>" for k, v in pairs) + "</dl>"

    sections = []
    for o in manifest["options"]:
        p = o["parameters"]
        pairs = [("slides", p["slides"])]
        if p["photo"] is not None:
            pairs += [("photo", p["photo"]), ("photo slide", p["photo_slide"]), ("fit", p["fit"]),
                      ("photo as captured", _px(p["photo_captured_px"])),
                      ("photo upright", _px(p["photo_upright_px"])),
                      ("photo part drawn", _px(p["photo_source_px"])),
                      ("photo as shown", _px(p["photo_shown_px"]))]
            if p["region"]:
                r = p["region"]
                pairs.append(("region x y w h", f"{r['x']:.4f} {r['y']:.4f} {r['w']:.4f} {r['h']:.4f}"))
            if p["witness"]:
                pairs.append(("witness", p["witness"]))
        pairs += [("alt " + a.split(":", 1)[0].lower(), f"{len(a.split(': ', 1)[1])} characters") for a in o["alt"]]
        pairs.append(("limits", ", ".join(f"{n} {'pass' if o['limits'][n]['ok'] else 'FAIL'}" for n in fg.LIMIT_NAMES)))
        imgs = "".join(f'<img src="{html.escape(s["file"])}" width="360" height="450" alt="">' for s in o["slides"])
        alt = "".join(f"<li>{html.escape(a)}</li>" for a in o["alt"])
        sections.append(f'<section><h2>{html.escape(o["key"])}</h2><div class="imgs">{imgs}</div>'
                        f'{dl(pairs)}<ul>{alt}</ul></section>')
    missing = "".join(f"<li>photo {u['photo']}, fit {html.escape(u['fit'])}: {html.escape(u['why'])}</li>"
                      for u in manifest["unavailable"])
    look = manifest["post_look"]
    return ("<!doctype html><html lang=en><meta charset=utf-8><meta name=robots content=noindex>"
            "<meta name=viewport content='width=device-width,initial-scale=1'><title>witness slide options</title>"
            "<style>body{font:14px/1.4 ui-monospace,monospace;background:#777;color:#fff;margin:16px}"
            "section{margin:0 0 32px}.imgs{display:flex;gap:16px;flex-wrap:wrap}img{max-width:100%;height:auto}"
            "dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 12px}dt{opacity:.7}dd{margin:0}</style>"
            f"<p>{html.escape(manifest['page'])} {html.escape(manifest['id'])}. Options only: none is chosen "
            f"(docs/decisions.md, Left open 23). Slides {look['size'][0]} x {look['size'][1]} JPEG, grey "
            f"rgb{tuple(look['grey'])}, margin {look['margin']} px, shadow offset {tuple(look['shadow_offset'])} "
            f"blur {look['shadow_blur']} opacity {look['shadow_opacity']}.</p>"
            + "".join(sections)
            + (f"<h2>not made</h2><ul>{missing}</ul>" if missing else "")
            + "</html>\n")


# ------------------------------------------------------------------ command line

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], add_help=True)
    ap.add_argument("--page")
    ap.add_argument("--photo", action="append", type=Path, default=[])
    ap.add_argument("--witness", action="append", default=[])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--date")
    ap.add_argument("--register", type=Path, default=REGISTER)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    if not args.page or not args.photo or args.out is None:
        print(USAGE, file=sys.stderr)
        return 64
    if args.date is not None and fp._iso_day(args.date) is None:
        print(f"refused: {args.date!r} is not a date written YYYY-MM-DD", file=sys.stderr)
        return 64
    try:
        m = build(args.page, args.photo, args.out, args.witness, args.date, args.register)
    except (Refused, fp.Refused) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    for o in m["options"]:
        lim = "pass" if all(v["ok"] for v in o["limits"].values()) else "FAIL"
        print(f"{o['key']:<18} slides {len(o['slides'])}  limits {lim}")
    for u in m["unavailable"]:
        print(f"not made: photo {u['photo']} fit {u['fit']}: {u['why']}")
    print(f"{m['page']} {m['id']}: {len(m['options'])} options; none chosen; {Path(args.out) / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
