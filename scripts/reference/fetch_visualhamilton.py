#!/usr/bin/env python
"""Extract the motif catalogue from visualhamiltonmusical.wordpress.com.

"Hamilton, Visualized" (2015) maps leitmotifs across the show. The site's
visualisations are flat PNG slides with no underlying data, but each slide
carries a <figcaption> of prose analysis that names the songs a motif appears
in -- and that text *is* machine-readable.

So we take the captions, not the images: pull each caption, recover the motif
name from its leading quoted phrase, and resolve every song it mentions to a
slug. The result is a motif -> songs mapping with the author's reasoning
attached as evidence.

Unlike The Pudding's data this has no timestamps -- it is song-level only, and
it is one person's ear rather than a systematic pass. Treat it as a second
independent opinion to corroborate or extend the Pudding set, not as ground
truth.

    python scripts/reference/fetch_visualhamilton.py

Writes data/motifs/reference/visualhamilton.json.

Source: visualhamiltonmusical.wordpress.com (2015). No stated licence -- this
is a local research copy; check before republishing the caption prose.

ROLE: reference. This script produced one of the frozen inputs in
data/motifs/reference/ -- background reading that shaped the motif
catalogue but is not read by the web page. Nothing downstream depends on
re-running it, and data/motifs/catalogue.json is the file that is actually
maintained. See scripts/reference/README.md.
"""
import argparse, html, json, re, sys, unicodedata, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = DATA / "motifs" / "reference"
BASE = "https://visualhamiltonmusical.wordpress.com/"
PAGES = {"by-theme": "by-theme/", "by-song": "by-song/"}
UA = {"User-Agent": "hamilton-motifs/0.1 (personal research project)"}

# Titles as the captions actually write them, mapped to our slugs. The site
# predates the cast album's canonical naming in places and abbreviates freely.
ALIASES = {
    "what'd i miss": "whatd-i-miss",
    "room where it happens": "the-room-where-it-happens",
    "the room where it happens": "the-room-where-it-happens",
    "yorktown": "yorktown",
    "the world turned upside down": "yorktown",
    "history has its eyes on you": "history-has-its-eyes-on-you",
    "history has its eyes": "history-has-its-eyes-on-you",
    "ten duel commandments": "ten-duel-commandments",
    "10 duel commandments": "ten-duel-commandments",
    "the ten duel commandments": "ten-duel-commandments",
    "adams administration": "the-adams-administration",
    "the adams administration": "the-adams-administration",
    "best of wives": "best-of-wives-and-best-of-women",
    "best of wives and best of women": "best-of-wives-and-best-of-women",
    "the world was wide enough": "the-world-was-wide-enough",
    "who lives, who dies, who tells your story": "who-lives-who-dies-who-tells-your-story",
    "who tells your story": "who-lives-who-dies-who-tells-your-story",
    "the story of tonight (reprise)": "the-story-of-tonight-reprise",
    "story of tonight (reprise)": "the-story-of-tonight-reprise",
    "stay alive (reprise)": "stay-alive-reprise",
    "cabinet battle #1": "cabinet-battle-1",
    "cabinet battle #2": "cabinet-battle-2",
    "a winter's ball": "a-winters-ball",
    "you'll be back": "youll-be-back",
    "it's quiet uptown": "its-quiet-uptown",
    "blow us all away": "blow-us-all-away",
    "the election of 1800": "the-election-of-1800",
    "your obedient servant": "your-obedient-servant",
    "the reynolds pamphlet": "the-reynolds-pamphlet",
    "washington on your side": "washington-on-your-side",
    "that would be enough": "that-would-be-enough",
    "the schuyler sisters": "the-schuyler-sisters",
    "schuyler defeated": "schuyler-defeated",
    "dear theodosia": "dear-theodosia",
    "right hand man": "right-hand-man",
    "right-hand man": "right-hand-man",
    "guns and ships": "guns-and-ships",
    "one last time": "one-last-time",
    "meet me inside": "meet-me-inside",
    "aaron burr, sir": "aaron-burr-sir",
    "aaron burr sir": "aaron-burr-sir",
    "farmer refuted": "farmer-refuted",
    "say no to this": "say-no-to-this",
    "take a break": "take-a-break",
    "what comes next": "what-comes-next",
    "i know him": "i-know-him",
    "we know": "we-know",
}


def get(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def clean(x: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip()


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t).replace("’", "'").replace("‘", "'")
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def build_matchers(songs: list) -> list:
    """(normalised phrase, slug) longest-first, so 'stay alive (reprise)' wins."""
    pairs = {}
    for s in songs:
        pairs[norm(s["title"])] = s["slug"]
    for k, v in ALIASES.items():
        pairs[norm(k)] = v
    # drop phrases too short to match safely (e.g. "burn", "helpless" appear as
    # ordinary words); require them to be title-cased in the caption instead
    return sorted(pairs.items(), key=lambda kv: -len(kv[0]))


def songs_in(caption: str, matchers: list, short: dict) -> list:
    n = norm(caption)
    found, spans = [], []
    for phrase, slug in matchers:
        if len(phrase) < 9:
            continue
        for m in re.finditer(re.escape(phrase), n):
            if any(a <= m.start() < b for a, b in spans):
                continue
            spans.append((m.start(), m.end()))
            if slug not in found:
                found.append(slug)
    # short titles only count when quoted or Title Cased in the raw caption
    for title, slug in short.items():
        if slug in found:
            continue
        if re.search(r"[“\"']" + re.escape(title) + r"[”\"',.]", caption, re.I) \
           or re.search(r"\b" + re.escape(title) + r"\b", caption):
            found.append(slug)
    return found


def motif_name(caption: str) -> str:
    """Captions typically open with the motif as a quoted phrase."""
    m = re.match(r'\s*[“"\']([^”"\']{2,60})[”"\']', caption)
    if m:
        return m.group(1).strip().rstrip(".,;:").lower()
    m = re.search(r'[“"\']([^”"\']{2,60})[”"\']', caption)
    return m.group(1).strip().rstrip(".,;:").lower() if m else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump-captions", action="store_true",
                    help="also write the raw caption text alongside")
    ap.add_argument("--slides", action="store_true",
                    help="also download the slide images at full resolution")
    args = ap.parse_args()

    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    matchers = build_matchers(songs)
    short = {s["title"]: s["slug"] for s in songs if len(norm(s["title"])) < 9}

    entries, unnamed = [], 0
    for page, path in PAGES.items():
        h = get(BASE + path)
        body = re.search(r'<div class="entry-content"(.*?)<footer', h, re.S)
        b = body.group(1) if body else h
        # keep each figure so caption and slide stay associated
        figs = re.findall(r"<figure.*?</figure>", b, re.S) or []
        for i, fig in enumerate(figs):
            cap = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", fig, re.S)
            if not cap:
                continue
            text = clean(cap.group(1))
            if len(text) < 30:
                continue
            img = re.search(r'src="([^"?]+)', fig)
            name = motif_name(text)
            if not name:
                unnamed += 1
            entries.append({
                "page": page,
                "index": i,
                "motif": name,
                "slide": img.group(1).rsplit("/", 1)[-1] if img else None,
                "songs": songs_in(text, matchers, short),
                "caption": text,
            })

    if not entries:
        sys.exit("no captions found -- the site's markup changed")

    OUT.mkdir(parents=True, exist_ok=True)
    if not args.dump_captions:
        pass  # captions are the evidence; keep them
    by_theme = [e for e in entries if e["page"] == "by-theme"]
    cross = [e for e in entries if len(e["songs"]) >= 2]

    (OUT / "visualhamilton.json").write_text(json.dumps({
        "source": "Hamilton, Visualized (visualhamiltonmusical.wordpress.com)",
        "sourceUrl": BASE,
        "retrieved": "2026-08-11",
        "note": "Motif catalogue recovered from slide captions; the slides "
                "themselves are flat PNGs with no underlying data. Song-level "
                "only, no timestamps. One author's analysis, 2015.",
        "entryCount": len(entries),
        "themeEntries": len(by_theme),
        "crossSongEntries": len(cross),
        "entries": entries,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.slides:
        # WordPress serves ?w=640 thumbnails inline; the bare path is the original
        sd = OUT / "visualhamilton-slides"
        sd.mkdir(exist_ok=True)
        seen, got, failed = set(), 0, []
        for e in entries:
            if not e["slide"] or e["slide"] in seen:
                continue
            seen.add(e["slide"])
            dest = sd / f"{e['page']}-{e['slide']}"
            if dest.exists():
                got += 1
                continue
            try:
                req = urllib.request.Request(
                    f"{BASE}wp-content/uploads/2015/10/{e['slide']}", headers=UA)
                with urllib.request.urlopen(req, timeout=60) as r:
                    dest.write_bytes(r.read())
                got += 1
            except Exception as exc:
                failed.append((e["slide"], str(exc)[:60]))
        print(f"slides: {got} saved to "
              f"{sd.relative_to(ROOT)}/", flush=True)
        for f, err in failed:
            print(f"  !! {f}: {err}", flush=True)

    print(f"{len(entries)} captions ({len(by_theme)} by-theme, "
          f"{len(entries)-len(by_theme)} by-song)", flush=True)
    print(f"named motifs: {len(entries)-unnamed} | unnamed: {unnamed}", flush=True)
    print(f"entries linking 2+ songs: {len(cross)}", flush=True)
    total = sum(len(e["songs"]) for e in entries)
    print(f"song references resolved: {total}", flush=True)
    print(f"-> {(OUT / 'visualhamilton.json').relative_to(ROOT)}", flush=True)


if __name__ == "__main__":
    main()
