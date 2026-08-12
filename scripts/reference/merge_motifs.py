#!/usr/bin/env python
"""Merge the song-level motif sources into one catalogue with provenance.

Both inputs come from Hamilton Visualized, but from different halves of it:

  manual.json         the by-theme slide *diagrams*, read by eye
  visualhamilton.json the same slides' *captions*, plus the by-song page

Where they overlap the diagrams win on completeness -- they carry 21 song links
the captions never mention, because a caption describes a diagram in prose and
routinely omits vertices. But the captions are not redundant: they hold a
couple of links the eye missed, they explain *why* a motif recurs, and the
by-song page is 41 entries the diagrams don't cover at all.

So nothing is dropped and no link is arbitrated. Every motif-song link records
which sources asserted it; a link both sources agree on is stronger evidence
than one only a single reading found.

The by-song entries are kept separately, as `songNotes`. Their captions open by
naming the song under discussion, so 27 of 41 have a song title sitting in the
motif field -- they are commentary keyed to a song, not motif definitions, and
folding them in would invent motifs named after songs.

    python scripts/reference/merge_motifs.py

Writes data/motifs/reference/merged.json.

ROLE: reference. This script produced one of the frozen inputs in
data/motifs/reference/ -- background reading that shaped the motif
catalogue but is not read by the web page. Nothing downstream depends on
re-running it, and data/motifs/catalogue.json is the file that is actually
maintained. See scripts/reference/README.md.
"""
import difflib, json, re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = DATA / "motifs" / "reference"

# Caption / Pudding phrasings that mean the same motif as a manual name. Fuzzy
# matching gets most of these, but the long ones quote enough extra lyric to
# fall below any sane threshold, so they are stated outright.
ALIASES = {
    "how does a": ["how does a…", "how does a bastard, orphan…"],
    "never be the same": ["the world will never be the same"],
    "talk less smile more": ["talk less, smile more", "talk less"],
    "history has its eyes": ["history has its eyes on you"],
    "running out of time": ["why do you write like you're running out of time?",
                            "why do you write like you’re running out of time?"],
    "counting": ["123"],
    "room where it happens": ["the room where it happens"],
    "i imagine death": ["i imagine death so much it feels more like a memory"],
    "raise a glass": ["raise a glass to freedom"],
}

STOP = {"the", "a", "an", "of", "to", "is", "it"}


def key(name):
    t = [w for w in re.findall(r"[a-z0-9']+", (name or "").lower().replace("’", "'"))
         if w not in STOP]
    return " ".join(t)


def best_match(k, candidates, floor=0.62):
    """Closest candidate key, favouring containment over raw ratio."""
    best, score = None, 0.0
    for c in candidates:
        r = difflib.SequenceMatcher(None, k, c).ratio()
        if k and c and (k in c or c in k):
            r = max(r, 0.9)
        if r > score:
            best, score = c, r
    return (best, score) if best and score >= floor else (None, 0.0)


def load(p):
    return json.loads((DATA / p).read_text(encoding="utf-8"))


def main():
    songs = load("songs.json")["songs"]
    track = {s["slug"]: s["track"] for s in songs}
    title = {s["slug"]: s["title"] for s in songs}

    manual = load("motifs/reference/manual.json")
    visual = load("motifs/reference/visualhamilton.json")
    pudding = load("motifs/reference/pudding-hamilton.json")

    # Keep entries whose name extraction came up empty -- the positional join
    # does not need the name, and dropping them would shift every slide after.
    theme = [e for e in visual["entries"] if e["page"] == "by-theme"]
    bysong = [e for e in visual["entries"] if e["page"] == "by-song"]

    # alias key -> canonical manual name
    alias_key = {}
    for canon, alts in ALIASES.items():
        for a in alts:
            alias_key[key(a)] = canon

    # --- seed the catalogue from the manual diagrams ------------------------
    motifs = {}
    for m in manual["motifs"]:
        motifs[m["name"]] = {
            "name": m["name"],
            "aliases": [],
            "songs": {s["slug"]: ["manual"] for s in m["songs"]},
            "evidence": [],
            "note": m.get("note"),
            "puddingName": None,
        }

    # --- fold in the by-theme captions --------------------------------------
    #
    # Pair on slide *position*, not name. Both readings cover the same 21
    # by-theme slides in page order, and 7 of the captions open by quoting a
    # song title rather than the motif -- so name matching silently invents
    # motifs ("blow us all away") while leaving real ones ("look around")
    # with no evidence. Position is exact; the name is not.
    by_index = {m["slideIndex"]: m["name"] for m in manual["motifs"]
                if m.get("slideIndex") is not None}
    theme_sorted = sorted(theme, key=lambda e: e["index"])
    if len(by_index) != len(theme_sorted):
        raise SystemExit(f"by-theme slide count mismatch: {len(theme_sorted)} "
                         f"captions vs {len(by_index)} dictated motifs -- "
                         f"the positional join is no longer safe")

    unmatched_theme = []
    for pos, e in enumerate(theme_sorted):
        name = by_index.get(pos)
        if not name:
            raise SystemExit(f"no dictated motif at slide position {pos}")
        rec = motifs[name]
        if e["motif"] != name and e["motif"] not in rec["aliases"]:
            rec["aliases"].append(e["motif"])
        for slug in e["songs"]:
            rec["songs"].setdefault(slug, [])
            if "visual-caption" not in rec["songs"][slug]:
                rec["songs"][slug].append("visual-caption")
        if e["caption"]:
            rec["evidence"].append({"source": "visual-caption",
                                    "slide": e["slide"], "text": e["caption"]})

    # --- cross-reference The Pudding by name (timestamps join later) --------
    p_keys = {key(m["name"]): m["name"] for m in pudding["motifs"]}
    for name, rec in motifs.items():
        k = key(name)
        pk = k if k in p_keys else alias_key.get(k)
        if pk not in p_keys:
            cand, _ = best_match(k, list(p_keys))
            pk = cand
        if pk:
            rec["puddingName"] = p_keys[pk]

    # --- shape output --------------------------------------------------------
    out_motifs = []
    for rec in motifs.values():
        songs_out = sorted(
            ({"slug": s, "track": track[s], "title": title[s],
              "sources": sorted(src)} for s, src in rec["songs"].items() if s in track),
            key=lambda x: x["track"])
        out_motifs.append({
            "name": rec["name"],
            "aliases": rec["aliases"],
            "puddingName": rec["puddingName"],
            "songCount": len(songs_out),
            "agreedCount": sum(1 for s in songs_out if len(s["sources"]) > 1),
            "songs": songs_out,
            "note": rec["note"],
            "evidence": rec["evidence"],
        })
    out_motifs.sort(key=lambda m: m["name"])

    notes = []
    for e in bysong:
        notes.append({
            "slide": e["slide"],
            "heading": e["motif"] or None,
            "referencedSongs": [{"slug": s, "track": track[s], "title": title[s]}
                                for s in e["songs"] if s in track],
            "caption": e["caption"],
        })

    links = sum(m["songCount"] for m in out_motifs)
    agreed = sum(m["agreedCount"] for m in out_motifs)
    src_count = Counter(s for m in out_motifs for x in m["songs"] for s in x["sources"])

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "merged.json").write_text(json.dumps({
        "source": "merged song-level motif catalogue",
        "inputs": ["motifs/reference/manual.json", "motifs/reference/visualhamilton.json"],
        "crossReferenced": "motifs/reference/pudding-hamilton.json (by name only)",
        "note": "Song-level, no timestamps. Every motif-song link records which "
                "readings asserted it: 'manual' = the slide diagrams read by eye, "
                "'visual-caption' = the slide caption prose. Links carrying both "
                "are corroborated. by-song entries are kept as songNotes, not "
                "motifs -- their captions are song commentary.",
        "motifCount": len(out_motifs),
        "songLinkCount": links,
        "agreedLinkCount": agreed,
        "songNoteCount": len(notes),
        "motifs": out_motifs,
        "songNotes": notes,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"{len(out_motifs)} motifs, {links} song links "
          f"-> {(OUT / 'merged.json').relative_to(ROOT)}")
    print(f"  corroborated by both readings: {agreed}")
    print(f"  by source: {dict(src_count)}")
    print(f"  matched to a Pudding motif: "
          f"{sum(1 for m in out_motifs if m['puddingName'])}/{len(out_motifs)}")
    if unmatched_theme:
        print(f"  caption-only motifs added: {', '.join(unmatched_theme)}")
    covered = {s["slug"] for m in out_motifs for s in m["songs"]}
    print(f"  songs covered: {len(covered)}/46")
    print(f"  songNotes: {len(notes)}")


if __name__ == "__main__":
    main()
