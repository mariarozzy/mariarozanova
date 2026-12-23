#!/usr/bin/env python3
"""
The Marketing / Design portfolio — everything about turning raw design files
into the projects.html page lives here.

  process  Convert raw originals (PNGs, PDFs, videos) into small web-ready
           files under projects/web/, and record every piece in
           projects/manifest.json. Originals are only ever read, never
           published: projects/ is gitignored except for web/ and the manifest.
  render   Rebuild the page content in projects.html from the manifest
           (only pieces marked "keep" are shown).

Usage:
    python3 -I design_projects.py process --src projects/_source/<folder>
    python3 design_projects.py render

`process` parses files from a downloaded archive, so run it with -I (isolated
mode). `render`, and the curation tools in the photo picker, only touch the
manifest and never read the originals.

You normally don't edit the manifest by hand — open the photo picker, scroll
to "Marketing / design", and toggle Keep / Star, rename pieces, and edit each
section's role, dates, and summary there. The page updates as you go.
"""

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECTS = ROOT / "projects"
WEB_DIR = PROJECTS / "web"
MANIFEST = PROJECTS / "manifest.json"
PAGE = ROOT / "projects.html"

PDF_LONG_EDGE = 1500       # px — page renders; plenty for a viewer, small on disk
IMG_LONG_EDGE = 1800       # px — cap for standalone images
THUMB_LONG_EDGE = 720      # px — grid thumbnails
JPEG_QUALITY = 80
VIDEO_PRESET = "Preset960x540"   # macOS avconvert: 540x960 for vertical reels
SMALL_VIDEO_BYTES = 8 * 1024 * 1024

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v"}

_LOCK = threading.Lock()

# ---------------------------------------------------------------------------
# How the page is organized
#
# Entry-level marketing portfolios work best when extracurricular work is
# framed like client work: grouped by the organization it was made for, each
# with a one-line scope, strongest group first, coursework last and labeled
# honestly. Each piece keeps a small format label (reel, carousel, poster, ...)
# so a reviewer can tell at a glance what kind of work it is.
# ---------------------------------------------------------------------------

SECTIONS = [
    {
        "id": "spanish-chamber",
        "title": "Spanish Chamber of Commerce in Hong Kong",
        "role": "",
        "date": "",
        "summary": "Content and collateral for the Spanish Chamber of Commerce in Hong Kong's 35th-anniversary "
                   "year: short-form reels, event-recap and educational carousels, event promos, gala dinner "
                   "design concepts, and newsletters.",
    },
    {
        "id": "ama",
        "title": "American Marketing Association",
        "role": "",
        "date": "",
        "summary": "Capstone and workshop work from the American Marketing Association: a full campaign concept "
                   "for UNIQLO's RE.UNIQLO Studio at USC (market research, SWOT, buyer personas, timeline, KPIs), "
                   "short-form TikTok concepts for Nature Valley, and a Valentine's Day ad for Poppi.",
    },
    {
        "id": "clara",
        "title": "Clara \u2014 Sustainable Fashion",
        "role": "",
        "date": "",
        "summary": "An educational carousel series for Clara, a sustainable-fashion startup project, "
                   "covering topics from microplastics to breaking up with fast fashion.",
    },
    {
        "id": "innod",
        "title": "InnoD Creative Challenge",
        "role": "",
        "date": "",
        "summary": "TEADROPS, a tea-tasting pop-up poster for the InnoD Creative Challenge, shown from "
                   "handwritten process notes to first draft to final design.",
    },
    {
        "id": "archsc",
        "title": "Arch SC Club",
        "role": "",
        "date": "",
        "summary": "Event posters and social graphics for the Arch SC club.",
    },
    {
        "id": "design-theory",
        "title": "Design Theory 323",
        "role": "",
        "date": "",
        "summary": "Coursework for DES 323: a magazine-style design manifesto on nostalgia and slowing down, "
                   "and an Eames-inspired zine.",
    },
    {
        "id": "school",
        "title": "School & other design work",
        "role": "",
        "date": "",
        "summary": "Earlier school and personal design projects, including a book-cover assignment and a "
                   "poster for SunTag.",
    },
]

KINDS = {
    "reel": "Reels & video",
    "carousel": "Social carousels",
    "poster": "Posters & flyers",
    "print": "Print & publications",
    "deck": "Decks & case studies",
}

# Where each known source file goes. Keyed by lowercase filename; listing
# order is the display order within a section. Anything not listed here is
# still picked up (section from its folder name or filename prefix, title
# from its filename) and appended after the listed pieces.
KNOWN = {
    # Spanish Chamber of Commerce in Hong Kong
    "sihk - events summary carousel.pdf": ("spanish-chamber", "carousel", "Events Summary Carousel"),
    "pickleball reel 1.mp4": ("spanish-chamber", "reel", "Pickleball Reel"),
    "webinar reel 1 3 benefits of learning spanish.mp4": ("spanish-chamber", "reel", "Reel: 3 Benefits of Learning Spanish"),
    "quieromasluncheon.mp4": ("spanish-chamber", "reel", "Quiero Más Luncheon Reel"),
    "did you know spain in hk.pdf": ("spanish-chamber", "carousel", "Did You Know: Spain in HK"),
    "spain in hong kong 2026 (1).pdf": ("spanish-chamber", "deck", "Spain in Hong Kong 2026"),
    "worldcupwatchpartyad.png": ("spanish-chamber", "poster", "World Cup Watch Party Ad"),
    "spain in hk flyer.png": ("spanish-chamber", "poster", "Spain in HK Flyer"),
    "sccgaladesigns.pdf": ("spanish-chamber", "print", "Gala Dinner 2026 \u2014 Design Concepts"),
    "scc -gala 26 menu y flyer .pdf": ("spanish-chamber", "print", "Gala Dinner 2026 \u2014 Menu & Sponsor Board"),
    "scc -newsletterdesign1.pdf": ("spanish-chamber", "print", "Newsletter Design 1"),
    "scc -newsletterdesign2.pdf": ("spanish-chamber", "print", "Newsletter Design 2"),
    # Clara
    "intentional fashion.pdf": ("clara", "carousel", "Intentional Fashion"),
    "therapist advice for breaking up with fast fashion.pdf": ("clara", "carousel", "Therapist Advice for Breaking Up With Fast Fashion"),
    "microplastics and fashion.pdf": ("clara", "carousel", "Microplastics and Fashion"),
    "green in the concrete jungle.pdf": ("clara", "carousel", "Green in the Concrete Jungle"),
    "christmas waste.pdf": ("clara", "carousel", "Christmas Waste"),
    "honoring jane goodall.pdf": ("clara", "carousel", "Honoring Jane Goodall"),
    "alana hadid and sustainable fashion.pdf": ("clara", "carousel", "Alana Hadid and Sustainable Fashion"),
    # AMA
    "mr ama capstone project.pdf": ("ama", "deck", "RE.UNIQLO Studio at USC \u2014 Marketing Campaign"),
    "amanaturevalleytiktok2.mp4": ("ama", "reel", "Nature Valley TikTok 2"),
    "amanaturevalleytiktok1.mov": ("ama", "reel", "Nature Valley TikTok 1"),
    "poppi valentines day ad - ama.png": ("ama", "poster", "Poppi Valentine's Day Ad"),
    # InnoD Creative Challenge (story order: process -> draft -> final)
    "teadropsprocess.pdf": ("innod", "deck", "TEADROPS — Process"),
    "teadrops draft 1.pdf": ("innod", "poster", "TEADROPS — Draft 1"),
    "teadrops final.pdf": ("innod", "poster", "TEADROPS — Final"),
    # Arch SC
    "archsc - la feria de salud y medio ambiente.png": ("archsc", "poster", "La Feria de Salud y Medio Ambiente"),
    "archsc -happy earth month.pdf": ("archsc", "carousel", "Happy Earth Month"),
    # Design Theory 323
    "des323 manifesto.png": ("design-theory", "poster", "Design Manifesto"),
    "des323 - eames zine.png": ("design-theory", "print", "Eames Zine"),
    # School & other
    "tasis - deca poster.png": ("school", "poster", "DECA Poster"),
    "tasis - econ book cover assignment_.png": ("school", "print", "The Theory of Moral Sentiments \u2014 Book Cover"),
    "suntag poster.png": ("school", "poster", "SunTag Poster"),
}
KNOWN_ORDER = {name: i for i, name in enumerate(KNOWN)}

# Starred pieces lead the page in "Selected work": a deliberate mix of formats
# (social carousel, short-form video, strategy deck, content series) so a
# reviewer sees range in the first scroll. First suggestions: star/unstar in
# the picker.
STAR_DEFAULTS = {
    "spanish-chamber-events-summary-carousel",
    "spanish-chamber-pickleball-reel",
    "ama-re-uniqlo-studio-at-usc-marketing-campaign",
    "clara-intentional-fashion",
}

# Hidden until the person decides (privacy, not taste).
HIDE_DEFAULTS = {"school-deca-poster"}

# Heads-up shown next to a piece in the picker.
NOTES = {
    "school-deca-poster": "Shows email addresses, including another student's. Hidden until you decide.",
    "spanish-chamber-newsletter-design-1": "Still has placeholder template text (\"Title\", \"Summary here\"). Consider hiding unless this is the sent version.",
    "spanish-chamber-newsletter-design-2": "Still has placeholder template text. Consider hiding unless this is the sent version.",
    "spanish-chamber-gala-dinner-2026-menu-sponsor-board": "Menu lines still read \"xxx\". Fine as a design comp, but you may prefer to hide it.",
}

FOLDER_SECTIONS = [
    (r"^marketing-content-post designs/spanish chamber", "spanish-chamber"),
    (r"^marketing-content-post designs/clara", "clara"),
    (r"^ama capstone", "ama"),
    (r"^graphic design/innod", "innod"),
]
PREFIX_SECTIONS = [
    (r"^scc", "spanish-chamber"),
    (r"^archsc", "archsc"),
    (r"^ama", "ama"),
    (r"^des ?323", "design-theory"),
    (r"^tasis", "school"),
    (r"^suntag", "school"),
]

# Manifest fields a person is allowed to change from the picker.
ITEM_FIELDS = {"title", "kind", "keep", "star"}
SECTION_FIELDS = {"title", "role", "date", "summary", "show"}


# ---------------------------------------------------------------------------
# Manifest I/O
# ---------------------------------------------------------------------------

GRAPHIC = {
    "id": "graphic", "title": "Graphic Design", "role": "", "date": "", "summary": "",
    "page": "graphic.html",
}
PAGE_NAMES = ("projects.html", "graphic.html")


def default_manifest():
    return {
        "version": 1,
        "sections": [dict(s, show=True) for s in SECTIONS],
        "items": [],
    }


def load_manifest():
    if not MANIFEST.exists():
        return default_manifest()
    try:
        return json.loads(MANIFEST.read_text())
    except (json.JSONDecodeError, OSError):
        return default_manifest()


def save_manifest(data):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    tmp = MANIFEST.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    tmp.replace(MANIFEST)


def update_item(item_id, fields):
    """Apply a picker edit to one piece, then rebuild the page."""
    with _LOCK:
        data = load_manifest()
        for item in data["items"]:
            if item["id"] == item_id:
                for key, value in fields.items():
                    if key not in ITEM_FIELDS:
                        continue
                    if key in ("keep", "star"):
                        value = bool(value)
                    elif key == "kind":
                        if value not in KINDS:
                            continue
                    else:
                        value = str(value).strip()[:140]
                        if not value:
                            continue
                    item[key] = value
                save_manifest(data)
                render_page(data)
                return item
    return None


def set_section_keep(section_id, keep):
    """Show or hide every piece in a section at once. Returns how many changed."""
    with _LOCK:
        data = load_manifest()
        if not any(s["id"] == section_id for s in data["sections"]):
            return None
        count = 0
        for item in data["items"]:
            if item["section"] == section_id and item.get("keep", True) != keep:
                item["keep"] = keep
                count += 1
        save_manifest(data)
        render_page(data)
        return count


def update_section(section_id, fields):
    with _LOCK:
        data = load_manifest()
        for section in data["sections"]:
            if section["id"] == section_id:
                for key, value in fields.items():
                    if key not in SECTION_FIELDS:
                        continue
                    if key == "show":
                        value = bool(value)
                    else:
                        value = str(value).strip()[:600]
                        if key == "title" and not value:
                            continue
                    section[key] = value
                save_manifest(data)
                render_page(data)
                return section
    return None


# ---------------------------------------------------------------------------
# Rendering projects.html
# ---------------------------------------------------------------------------

def _e(text):
    return html.escape(str(text), quote=True)


def _kind_label(item):
    kind = item["kind"]
    if kind == "carousel" and len(item.get("pages", [])) > 1:
        return f"Carousel · {len(item['pages'])} slides"
    if kind == "deck" and len(item.get("pages", [])) > 1:
        return f"Deck · {len(item['pages'])} pages"
    if kind == "print" and len(item.get("pages", [])) > 1:
        return f"Print · {len(item['pages'])} pages"
    return {
        "reel": "Reel", "carousel": "Carousel", "poster": "Poster / flyer",
        "print": "Print", "deck": "Deck",
    }.get(kind, kind.title())


def _tile(item):
    badge = {"reel": "Reel", "carousel": "Carousel", "poster": "Poster",
             "print": "Print", "deck": "Deck"}.get(item["kind"], "")
    play = '<span class="design-play" aria-hidden="true">&#9654;</span>' if item.get("video") else ""
    pages = len(item.get("pages", []))
    badge_text = f"{badge} · {pages}" if pages > 1 else badge
    return (
        f'      <figure class="design-tile" data-kind="{_e(item["kind"])}">\n'
        f'        <button class="design-thumb" type="button" data-open="{_e(item["id"])}" '
        f'aria-label="Open {_e(item["title"])}">\n'
        f'          <img src="{_e(item["thumb"])}" alt="{_e(item["title"])}" loading="lazy" decoding="async">\n'
        f'          <span class="design-badge">{_e(badge_text)}</span>{play}\n'
        f'        </button>\n'
        f'        <figcaption><span class="design-title">{_e(item["title"])}</span>'
        f'<span class="design-meta">{_e(_kind_label(item))}</span></figcaption>\n'
        f'      </figure>'
    )


def render_block(data, page="projects.html"):
    kept = [i for i in data["items"] if i.get("keep", True)]
    sections = [s for s in data["sections"]
                if s.get("show", True) and s.get("page", "projects.html") == page]
    solo = page == "graphic.html"   # one section: the page heading is enough
    by_section = {s["id"]: [i for i in kept if i["section"] == s["id"]] for s in sections}
    sections = [s for s in sections if by_section[s["id"]]]
    selected = [i for i in kept if i.get("star") and not solo
                and any(s["id"] == i["section"] for s in sections)]

    out = []

    if not solo:
        # jump chips
        out.append('  <div class="design-controls">')
        out.append('    <nav class="design-jump" aria-label="Jump to a project">')
        if selected:
            out.append('      <a href="#selected">Selected work</a>')
        for s in sections:
            out.append(f'      <a href="#{_e(s["id"])}">{_e(s["title"])}</a>')
        out.append('    </nav>')
        out.append('  </div>')

    if selected:
        out.append('  <section class="design-section design-selected" id="selected">')
        out.append('    <header class="design-section-head"><h2>Selected work</h2></header>')
        out.append('    <div class="design-grid design-grid--selected">')
        out.extend(_tile(i) for i in selected)
        out.append('    </div>')
        out.append('  </section>')

    for s in sections:
        cls = "design-section design-section--solo" if solo else "design-section"
        out.append(f'  <section class="{cls}" id="{_e(s["id"])}">')
        if not solo:
            out.append('    <header class="design-section-head">')
            out.append(f'      <h2>{_e(s["title"])}</h2>')
            if s.get("date"):
                out.append(f'      <span class="project-date">{_e(s["date"])}</span>')
            out.append('    </header>')
        if s.get("role"):
            out.append(f'    <p class="design-role">{_e(s["role"])}</p>')
        if s.get("summary"):
            out.append(f'    <p class="project-desc">{_e(s["summary"])}</p>')
        out.append('    <div class="design-grid">')
        out.extend(_tile(i) for i in by_section[s["id"]])
        out.append('    </div>')
        out.append('  </section>')

    if not sections:
        out.append('  <p class="project-desc">Nothing selected yet.</p>')

    viewer = {
        i["id"]: {
            "title": i["title"],
            "kind": i["kind"],
            "pages": i.get("pages", []),
            "video": i.get("video"),
            "poster": i.get("poster"),
        }
        for i in kept
        if any(s["id"] == i["section"] for s in sections)
    }
    payload = json.dumps(viewer, ensure_ascii=False).replace("</", "<\\/")
    out.append(f'  <script type="application/json" id="designData">{payload}</script>')
    return "\n".join(out)


def render_page(data=None):
    data = data or load_manifest()
    pattern = re.compile(r"(<!-- DESIGN:START[^>]*-->\n).*?(\n[ \t]*<!-- DESIGN:END -->)", re.DOTALL)
    ok = True
    for name in PAGE_NAMES:
        page = ROOT / name
        if not page.exists():
            continue
        text = page.read_text()
        new_text, count = pattern.subn(lambda m: m.group(1) + render_block(data, name) + m.group(2), text)
        if count == 0:
            print(f"  ! Couldn't find DESIGN:START/END markers in {name} — skipped")
            ok = False
        elif new_text != text:
            page.write_text(new_text)
    return ok


# ---------------------------------------------------------------------------
# Processing raw originals -> web assets
# ---------------------------------------------------------------------------

def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"['\u2019]", "", text)
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "item"


def clean_title(stem):
    title = re.sub(r"[_]+", " ", stem)
    title = re.sub(r"\s*\(\d+\)\s*$", "", title)
    return re.sub(r"\s+", " ", title).strip(" -_")


def file_sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def classify(rel_path, ext):
    """(section, kind, title) for a source file, from KNOWN or by folder/prefix."""
    name = Path(rel_path).name.lower()
    if name in KNOWN:
        return KNOWN[name]
    lower = rel_path.lower()
    section = "school"
    for pattern, sec in FOLDER_SECTIONS:
        if re.search(pattern, lower):
            section = sec
            break
    else:
        for pattern, sec in PREFIX_SECTIONS:
            if re.search(pattern, name):
                section = sec
                break
    kind = "reel" if ext in VIDEO_EXTS else "poster"   # PDFs refined after rendering
    return section, kind, clean_title(Path(rel_path).stem)


def _pil():
    """Pillow lives in the user site-packages, which isolated mode (-I) hides;
    add just that one trusted directory back (never the current directory)."""
    if sys.flags.isolated:
        import site
        usp = site.getusersitepackages()
        if os.path.isdir(usp) and usp not in sys.path:
            sys.path.append(usp)
    from PIL import Image
    return Image


def _save_jpeg(img, dest, long_edge, quality=JPEG_QUALITY):
    Image = _pil()
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")
    w, h = img.size
    scale = min(1.0, long_edge / max(w, h))
    if scale < 1.0:
        img = img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, "JPEG", quality=quality, optimize=True, progressive=True)
    return img.size


def _rel(path):
    return path.relative_to(ROOT).as_posix()


def process_image(src, out_dir):
    Image = _pil()
    with Image.open(src) as img:
        img.load()
        size = _save_jpeg(img, out_dir / "p1.jpg", IMG_LONG_EDGE)
        _save_jpeg(img, out_dir / "thumb.jpg", THUMB_LONG_EDGE, quality=78)
    return {"pages": [_rel(out_dir / "p1.jpg")], "thumb": _rel(out_dir / "thumb.jpg"),
            "w": size[0], "h": size[1]}


def process_pdf(src, out_dir, skip=()):
    import pymupdf
    Image = _pil()
    pages = []
    doc = pymupdf.open(src)
    try:
        for n, page in enumerate(doc, start=1):
            if n in skip:
                continue
            rect = page.rect
            zoom = PDF_LONG_EDGE / max(rect.width, rect.height)
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            dest = out_dir / f"p{n}.jpg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(pix.tobytes("jpeg", jpg_quality=JPEG_QUALITY))
            pages.append(_rel(dest))
            if len(pages) == 1:
                size = (pix.width, pix.height)
                with Image.open(dest) as first:
                    _save_jpeg(first, out_dir / "thumb.jpg", THUMB_LONG_EDGE, quality=78)
    finally:
        doc.close()
    return {"pages": pages, "thumb": _rel(out_dir / "thumb.jpg"), "w": size[0], "h": size[1]}


def process_video(src, out_dir):
    Image = _pil()
    out_dir.mkdir(parents=True, exist_ok=True)
    video = out_dir / "video.mp4"
    if src.suffix.lower() == ".mp4" and src.stat().st_size <= SMALL_VIDEO_BYTES:
        shutil.copyfile(src, video)
    else:
        # avconvert's default metadata filter also strips location/device
        # metadata from the output, which is what we want for a public site.
        result = subprocess.run(
            ["avconvert", "--source", str(src), "--preset", VIDEO_PRESET,
             "--output", str(video), "--replace"],
            capture_output=True, text=True, timeout=1800)
        if result.returncode != 0 or not video.exists():
            raise RuntimeError(f"avconvert failed: {result.stderr.strip() or result.stdout.strip()}")

    poster = out_dir / "poster.jpg"
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["qlmanage", "-t", "-s", "900", "-o", tmp, str(src)],
                       capture_output=True, timeout=120)
        made = sorted(Path(tmp).glob("*.png"))
        if not made:
            raise RuntimeError("couldn't grab a poster frame")
        with Image.open(made[0]) as frame:
            frame.load()
            size = _save_jpeg(frame, poster, THUMB_LONG_EDGE, quality=80)
    return {"pages": [], "video": _rel(video), "poster": _rel(poster),
            "thumb": _rel(poster), "w": size[0], "h": size[1]}


def refine_kind(item):
    """Unlisted PDFs: guess carousel / deck / poster from page count and shape."""
    n, w, h = len(item["pages"]), item["w"], item["h"]
    if n >= 3:
        return "carousel" if h >= w else "deck"
    return "poster"


def sort_key(data, item):
    section_order = [s["id"] for s in data["sections"]]
    if item["section"] == GRAPHIC["id"]:     # keep the order they were added in
        return (section_order.index(item["section"]), item.get("order", 0), "")
    return (
        section_order.index(item["section"]) if item["section"] in section_order else 999,
        KNOWN_ORDER.get(Path(item.get("src", "")).name.lower(), 999),
        item["title"].lower(),
    )


def prune_orphans(items):
    """Delete web/<section>/<piece>/ folders nothing in the manifest points at
    any more (e.g. after a rename). Only ever touches projects/web/."""
    live = {Path(i["thumb"]).parent for i in items if i.get("thumb")}
    if not WEB_DIR.exists():
        return
    for section_dir in WEB_DIR.iterdir():
        if not section_dir.is_dir():
            continue
        for item_dir in section_dir.iterdir():
            if item_dir.is_dir() and item_dir.relative_to(ROOT) not in live:
                shutil.rmtree(item_dir)
        if not any(section_dir.iterdir()):
            section_dir.rmdir()


def process(src_dirs, force=False):
    data = load_manifest()
    existing = {i["id"]: i for i in data["items"]}
    existing_by_hash = {i["src_hash"]: i for i in data["items"]
                        if i.get("src_hash") and i["section"] != GRAPHIC["id"]}
    section_ids = {s["id"] for s in data["sections"]}
    seen_this_run = {}
    replaced = set()
    items = []
    problems = []

    files = []
    for src_dir in src_dirs:
        base = Path(src_dir).resolve()
        for f in sorted(base.rglob("*")):
            if not f.is_file() or f.name.startswith("."):
                continue
            ext = f.suffix.lower()
            if ext not in IMAGE_EXTS | VIDEO_EXTS | {".pdf"}:
                problems.append(f"skipped (unsupported type): {f.relative_to(base)}")
                continue
            files.append((f, f.relative_to(base).as_posix(), ext))

    for f, rel, ext in files:
        digest = file_sha1(f)
        if digest in seen_this_run:
            print(f"  = duplicate of {seen_this_run[digest]}: {rel}")
            continue
        seen_this_run[digest] = rel

        section, kind, title = classify(rel, ext)
        if section not in section_ids:
            section = "school"
        item_id = f"{section}-{slugify(title)}"
        twin = existing_by_hash.get(digest)
        renamed = bool(twin and twin["id"] != item_id and twin.get("src") == rel)
        if twin and twin["id"] != item_id and not renamed:
            print(f"  = already have this as \"{twin['title']}\": {rel}")
            continue
        prev = twin if renamed else existing.get(item_id)
        if renamed:
            replaced.add(twin["id"])
            print(f"  ~ renamed: \"{twin['title']}\" -> \"{title}\"")
        out_dir = WEB_DIR / section / slugify(title)

        outputs_ok = prev and all((ROOT / p).exists() for p in
                                  (prev.get("pages", []) + [prev.get("thumb"), prev.get("video")]) if p)
        if prev and prev.get("src_hash") == digest and outputs_ok and not force and not renamed:
            item = prev
            print(f"  . unchanged: {title}")
        else:
            print(f"  + processing: {title} ({ext[1:]})", flush=True)
            if out_dir.exists():
                shutil.rmtree(out_dir)
            try:
                if ext in IMAGE_EXTS:
                    result = process_image(f, out_dir)
                elif ext == ".pdf":
                    result = process_pdf(f, out_dir)
                else:
                    result = process_video(f, out_dir)
            except Exception as exc:
                problems.append(f"FAILED {rel}: {exc}")
                continue
            if ext == ".pdf" and rel.lower().split("/")[-1] not in KNOWN:
                kind = refine_kind(result)
            item = {
                "id": item_id, "section": section, "kind": kind, "title": title,
                "keep": item_id not in HIDE_DEFAULTS, "star": item_id in STAR_DEFAULTS,
                "src": rel, "src_hash": digest,
            }
            if item_id in NOTES:
                item["note"] = NOTES[item_id]
            item.update(result)
            if prev:  # keep anything the person already edited
                for key in ITEM_FIELDS:
                    if key in prev:
                        item[key] = prev[key]
        items.append(item)

    # Pieces from earlier runs that weren't in this folder stay in the manifest.
    touched = {i["id"] for i in items} | replaced
    items.extend(i for i in data["items"] if i["id"] not in touched)
    items.sort(key=lambda i: sort_key(data, i))
    data["items"] = items
    save_manifest(data)
    prune_orphans(items)
    render_page(data)

    total = sum(f.stat().st_size for f in WEB_DIR.rglob("*") if f.is_file()) if WEB_DIR.exists() else 0
    print(f"\n{len(items)} pieces in the manifest, web files total {total / 1024 / 1024:.1f} MB")
    for p in problems:
        print("  !", p)
    return 1 if any(p.startswith("FAILED") for p in problems) else 0


def add_to_graphic(path, title, kind, skip=None):
    """Add one image or PDF to the Graphic Design page (or re-render it if a
    piece with the same title is already there). The original is only read."""
    src = Path(path).resolve()
    ext = src.suffix.lower()
    if ext not in IMAGE_EXTS | {".pdf"} or kind not in KINDS:
        raise SystemExit(f"can't add {src.name}: images and PDFs only, kind one of {', '.join(KINDS)}")
    with _LOCK:
        data = load_manifest()
        if not any(s["id"] == GRAPHIC["id"] for s in data["sections"]):
            data["sections"].append(dict(GRAPHIC, show=True))
        item_id = f"{GRAPHIC['id']}-{slugify(title)}"
        prev = next((i for i in data["items"] if i["id"] == item_id), None)
        out_dir = WEB_DIR / GRAPHIC["id"] / slugify(title)
        if out_dir.exists():
            shutil.rmtree(out_dir)
        if skip is None:          # re-adding keeps the pages left out last time
            skip = prev.get("skip", []) if prev else []
        result = process_pdf(src, out_dir, set(skip)) if ext == ".pdf" else process_image(src, out_dir)
        orders = [i.get("order", 0) for i in data["items"] if i["section"] == GRAPHIC["id"]]
        item = {
            "id": item_id, "section": GRAPHIC["id"], "kind": kind, "title": title,
            "keep": True, "star": False, "src": src.name, "src_hash": file_sha1(src),
            "order": prev["order"] if prev else max(orders, default=0) + 1,
        }
        if prev:
            item.update(keep=prev.get("keep", True), star=prev.get("star", False))
        if skip:
            item["skip"] = sorted(skip)
        item.update(result)
        data["items"] = [i for i in data["items"] if i["id"] != item_id] + [item]
        data["items"].sort(key=lambda i: sort_key(data, i))
        save_manifest(data)
        render_page(data)
    return item


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_proc = sub.add_parser("process", help="convert raw originals into web-ready files + manifest")
    p_proc.add_argument("--src", action="append", required=True, help="folder of originals (repeatable)")
    p_proc.add_argument("--force", action="store_true", help="re-render everything, even unchanged files")
    p_add = sub.add_parser("add", help="add one image or PDF to the Graphic Design page")
    p_add.add_argument("file")
    p_add.add_argument("--title", required=True)
    p_add.add_argument("--kind", default="poster", choices=list(KINDS))
    p_add.add_argument("--skip", type=int, nargs="+", help="PDF page numbers to leave out")
    sub.add_parser("render", help="rebuild the design pages from the manifest")
    args = parser.parse_args()

    if args.cmd == "process":
        sys.exit(process(args.src, force=args.force))
    if args.cmd == "add":
        item = add_to_graphic(args.file, args.title, args.kind, args.skip)
        print(f"added \"{item['title']}\" — {len(item['pages'])} page(s)")
        return
    ok = render_page()
    print("design pages rebuilt" if ok else "a design page was not updated")


if __name__ == "__main__":
    main()
