#!/usr/bin/env python
"""Extract the Hamilton motif dataset from The Pudding's "How musicals use
motifs to tell stories" (pudding.cool/2025/12/motifs/).

The story is a SvelteKit app; the motif data is not published as a standalone
file, but ships inline as JSON.parse(`...`) literals inside a page chunk. This
locates that chunk, pulls the blob whose track names match our songs.json, and
maps The Pudding's track names onto our slugs.

Their data is region-based: each motif has timestamped [start, end) spans in
specific tracks, with the singing character(s). That is a *musical* motif
labelling -- it marks where a tune recurs, which is not the same thing as
lyric repetition, and is the part we could not have derived from lyrics alone.

    python scripts/reference/fetch_pudding_motifs.py
    python scripts/reference/fetch_pudding_motifs.py --keep-raw   # also save the raw blob

Writes data/motifs/reference/pudding-hamilton.json.

Source: The Pudding, Dec 2025. Credit them if any of this is published.

ROLE: reference. This script produced one of the frozen inputs in
data/motifs/reference/ -- background reading that shaped the motif
catalogue but is not read by the web page. Nothing downstream depends on
re-running it, and data/motifs/catalogue.json is the file that is actually
maintained. See scripts/reference/README.md.
"""
import argparse, json, re, sys, unicodedata, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = DATA / "motifs" / "reference"
STORY = "https://pudding.cool/2025/12/motifs/"
UA = {"User-Agent": "hamilton-motifs/0.1 (personal research project)"}


def get(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def blobs(js: str) -> list:
    """Every JSON.parse(`...`) payload in a chunk."""
    out = []
    for m in re.finditer(r"JSON\.parse\(`", js):
        i = m.end()
        while True:
            j = js.find("`", i)
            if j < 0:
                break
            if js[j - 1] != "\\":
                break
            i = j + 1
        else:
            continue
        try:
            out.append(json.loads(js[m.end():j]))
        except Exception:
            pass
    return out


# The Pudding also ship this data at github.com/the-pudding/motifs-data (MIT),
# but that repo is a Sept-2025 snapshot: 163 regions to the live bundle's 165,
# no regions the bundle lacks, and an older naming scheme. Diffed by region id,
# the live bundle is a strict superset, so we scrape it and keep the repo's
# names only as aliases.
REPO_ALIASES = {
    "history has its eyes": "history has its eyes on you",
    "flashback": "hamilton angelica dialogue",
    "duel rules": "rules of the duel",
    "aim no higher": "duel",
    "doesn't discriminate": "death doesn't discriminate",
    "summer in the city": "death doesn't discriminate",
    "say goodbye": "teach me how to say goodbye",
    "my sister": "i know my sister",
    "asking me to lead": "they are asking me to lead",
}


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t).replace("’", "'").replace("‘", "'")
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep-raw", action="store_true")
    args = ap.parse_args()

    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    by_disc = {s["discTrack"]: s for s in songs}
    by_title = {norm(s["title"]): s for s in songs}

    page = get(STORY)
    chunks = sorted(set(re.findall(r"\./_app/immutable/\S+?\.js", page)))
    if not chunks:
        sys.exit("no JS chunks found -- the story's build layout changed")

    found = None
    for c in chunks:
        js = get(STORY + c.lstrip("./"))
        for b in blobs(js):
            if not (isinstance(b, list) and b and isinstance(b[0], dict)
                    and "regions" in b[0]):
                continue
            tracks = {r.get("track-name", "") for m in b for r in m["regions"]}
            # Match on track *title*, not the "1-01" disc prefix -- every show
            # in the story numbers its tracks that way, so the prefix alone
            # happily matches the Les Mis blob too.
            hits = sum(1 for t in tracks if norm(t[5:]) in by_title)
            if hits >= len(tracks) * 0.5:
                found = b
                break
        if found:
            break
    if not found:
        sys.exit("could not locate the Hamilton motif blob")

    OUT.mkdir(parents=True, exist_ok=True)
    if args.keep_raw:
        (OUT / "pudding-raw.json").write_text(
            json.dumps(found, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    unmapped = set()
    motifs = []
    for m in sorted(found, key=lambda x: x["name"]):
        occs = []
        for r in m["regions"]:
            tn = r.get("track-name", "")
            song = by_disc.get(tn[:4]) or by_title.get(norm(tn[5:]))
            if not song:
                unmapped.add(tn)
                continue
            occs.append({
                "slug": song["slug"],
                "track": song["track"],
                "puddingTrack": tn,
                "start": round(r["start"], 3),
                "end": round(r["end"], 3),
                "characters": r.get("character") or [],
            })
        occs.sort(key=lambda o: (o["track"], o["start"]))
        motifs.append({
            "name": m["name"],
            "alias": REPO_ALIASES.get(m["name"]),
            "emoji": m.get("emoji"),
            "occurrenceCount": len(occs),
            "songCount": len({o["slug"] for o in occs}),
            "occurrences": occs,
        })

    if unmapped:
        print(f"!! unmapped tracks: {sorted(unmapped)}", flush=True)

    n_occ = sum(m["occurrenceCount"] for m in motifs)
    (OUT / "pudding-hamilton.json").write_text(json.dumps({
        "source": "The Pudding -- How musicals use motifs to tell stories",
        "sourceUrl": STORY,
        "retrieved": "2026-08-11",
        "license": "MIT (github.com/the-pudding/motifs-data)",
        "note": "Musical motif regions, hand-labelled by The Pudding. Their "
                "track durations match ours to within 0.06s on all 46 tracks "
                "(same source audio, re-encoded), so timestamps need no offset. "
                "Region id 'region-9me5rf0kbrs' is reused across three distinct "
                "occurrences in their data; all three are kept here.",
        "motifCount": len(motifs),
        "occurrenceCount": n_occ,
        "motifs": motifs,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"{len(motifs)} motifs, {n_occ} occurrences -> "
          f"{(OUT / 'pudding-hamilton.json').relative_to(ROOT)}", flush=True)
    multi = [m for m in motifs if m["songCount"] > 1]
    print(f"{len(multi)} motifs span more than one song "
          f"(these are your cross-song connections)", flush=True)


if __name__ == "__main__":
    main()
