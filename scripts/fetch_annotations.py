#!/usr/bin/env python
"""Fetch Genius annotations (referents) for each song via the Genius API.

The saved HTML pages carry the annotation *anchors* -- which lyric spans are
annotated -- but not the annotation bodies, which Genius lazy-loads on click.
This pulls the bodies from /referents, which the API does serve (it deliberately
does not serve lyrics, but we already have those).

Song IDs are recovered from the saved HTML rather than searched for, so this
never has to guess which Genius song a track corresponds to.

    python scripts/fetch_annotations.py             # all songs, skipping cached
    python scripts/fetch_annotations.py burn        # one song by slug
    python scripts/fetch_annotations.py --force     # refetch even if cached

Needs GENIUS_ACCESS_TOKEN in the environment or in .env.
Writes data/annotations/NN-slug.json.

ROLE: inert. Nothing reads data/annotations/ yet. It is kept as a standing
answer key -- annotators state cross-song links outright, which is the natural
way to validate the motif catalogue later. See scripts/README.md.
"""
import argparse, json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "annotations"
API = "https://api.genius.com/referents"
PER_PAGE = 50         # API maximum
DELAY_S = 0.4         # be polite; limits are undocumented
RETRIES = 3


def load_token() -> str:
    tok = os.environ.get("GENIUS_ACCESS_TOKEN")
    if tok:
        return tok.strip()
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("GENIUS_ACCESS_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    sys.exit("no GENIUS_ACCESS_TOKEN in environment or .env")


def norm_title(t: str) -> str:
    t = unicodedata.normalize("NFKD", t).replace("’", "'").replace("‘", "'")
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def song_ids() -> dict:
    """slug -> genius song id, via the saved HTML pages."""
    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    by_title = {norm_title(s["title"]): s for s in songs}
    out = {}
    for f in sorted(DATA.glob("*.html")):
        m = re.search(r"–\s*(.+?)\s+Lyrics\s*_\s*Genius", f.name)
        if not m:
            continue
        song = by_title.get(norm_title(m.group(1)))
        if not song:
            continue
        h = f.read_text(encoding="utf-8", errors="replace")
        ids = set(re.findall(r'\\"songId\\":(\d+)', h))
        if len(ids) == 1:
            out[song["slug"]] = int(ids.pop())
    return out


def get(url: str, token: str) -> dict:
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "User-Agent": "hamilton-motifs/0.1 (personal research project)",
    })
    for attempt in range(RETRIES):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 401:
                sys.exit("401 unauthorized -- check GENIUS_ACCESS_TOKEN")
            if e.code in (429, 500, 502, 503) and attempt < RETRIES - 1:
                time.sleep(2 ** attempt)
                continue
            raise
        except urllib.error.URLError:
            if attempt < RETRIES - 1:
                time.sleep(2 ** attempt)
                continue
            raise


def fetch_song(song_id: int, token: str) -> list:
    """All referents for a song, following pagination."""
    refs, page = [], 1
    while True:
        q = urllib.parse.urlencode({
            "song_id": song_id, "text_format": "plain",
            "per_page": PER_PAGE, "page": page,
        })
        batch = get(f"{API}?{q}", token).get("response", {}).get("referents", [])
        if not batch:
            break
        refs.extend(batch)
        if len(batch) < PER_PAGE:
            break
        page += 1
        time.sleep(DELAY_S)
    return refs


def shape(refs: list) -> list:
    """Keep the fields that matter for motif work; drop the API's bulk."""
    out = []
    for r in refs:
        anns = []
        for a in r.get("annotations") or []:
            body = ((a.get("body") or {}).get("plain") or "").strip()
            if not body:
                continue
            anns.append({
                "id": a.get("id"),
                "body": body,
                "votes": a.get("votes_total"),
                "state": a.get("state"),
                "verified": bool(a.get("verified")),
                "authors": [
                    (au.get("user") or {}).get("name")
                    for au in (a.get("authors") or [])
                    if (au.get("user") or {}).get("name")
                ],
            })
        if not anns:
            continue
        out.append({
            "referentId": r.get("id"),
            "fragment": (r.get("fragment") or "").strip(),
            "isDescription": bool(r.get("is_description")),
            "classification": r.get("classification"),
            "url": r.get("url"),
            "annotations": anns,
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slugs", nargs="*", help="song slugs (default: all)")
    ap.add_argument("--force", action="store_true", help="refetch cached songs")
    args = ap.parse_args()

    token = load_token()
    ids = song_ids()
    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    todo = [s for s in songs if s["slug"] in ids]
    if args.slugs:
        todo = [s for s in todo if s["slug"] in args.slugs]
    OUT.mkdir(exist_ok=True)

    missing = [s["slug"] for s in songs if s["slug"] not in ids]
    if missing:
        print(f"!! no song id for: {', '.join(missing)}", flush=True)

    print(f"songs={len(todo)}", flush=True)
    tot_ref = tot_ann = 0
    for s in todo:
        p = OUT / f"{s['track']:02d}-{s['slug']}.json"
        if p.exists() and not args.force:
            cached = json.loads(p.read_text(encoding="utf-8"))
            tot_ref += cached["referentCount"]
            tot_ann += cached["annotationCount"]
            print(f"  {s['track']:>2} {s['slug']:<42} cached", flush=True)
            continue

        try:
            refs = shape(fetch_song(ids[s["slug"]], token))
        except Exception as e:
            print(f"  !! {s['slug']}: {e}", flush=True)
            continue

        n_ann = sum(len(r["annotations"]) for r in refs)
        p.write_text(json.dumps({
            "slug": s["slug"], "title": s["title"], "track": s["track"],
            "geniusSongId": ids[s["slug"]],
            "source": "genius.com API /referents",
            "referentCount": len(refs),
            "annotationCount": n_ann,
            "referents": refs,
        }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        tot_ref += len(refs)
        tot_ann += n_ann
        print(f"  {s['track']:>2} {s['slug']:<42} "
              f"{len(refs)} referents  {n_ann} annotations", flush=True)
        time.sleep(DELAY_S)

    print(f"total: {tot_ref} referents, {tot_ann} annotations", flush=True)


if __name__ == "__main__":
    main()
