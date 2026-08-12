#!/usr/bin/env python
"""Build data/motifs/reference/manual.json from hand-entered motif -> song mappings.

These were dictated directly rather than scraped, transcribed from the
by-theme slides of visualhamiltonmusical.wordpress.com -- the ones whose
vertex sets the captions only partially name. So this is the image half of
that source, read by eye instead of by computer vision.

Song-level only, no timestamps. Every slug is validated against songs.json,
so a typo fails loudly instead of silently dropping a link.

    python scripts/reference/build_manual_motifs.py

Writes data/motifs/reference/manual.json and reports what is new against the other
motif sources already collected.

ROLE: reference. This script produced one of the frozen inputs in
data/motifs/reference/ -- background reading that shaped the motif
catalogue but is not read by the web page. Nothing downstream depends on
re-running it, and data/motifs/catalogue.json is the file that is actually
maintained. See scripts/reference/README.md.
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = DATA / "motifs" / "reference"

# name -> songs. Order within each list is track order.
MOTIFS = {
    "how does a": [
        "alexander-hamilton", "a-winters-ball", "guns-and-ships",
        "whatd-i-miss", "the-adams-administration", "your-obedient-servant",
    ],
    "never be the same": [
        "alexander-hamilton", "satisfied", "guns-and-ships",
        "the-world-was-wide-enough",
    ],
    "just you wait": [
        "alexander-hamilton", "my-shot", "satisfied", "non-stop",
    ],
    "wait for it": [
        "aaron-burr-sir", "the-story-of-tonight-reprise", "wait-for-it",
        "non-stop", "the-room-where-it-happens", "hurricane",
        "the-world-was-wide-enough",
    ],
    "talk less smile more": [
        "aaron-burr-sir", "the-story-of-tonight", "the-room-where-it-happens",
        "one-last-time", "the-election-of-1800",
    ],
    "my shot": [
        "my-shot", "right-hand-man", "stay-alive", "yorktown", "non-stop",
        "the-world-was-wide-enough",
    ],
    "i imagine death": [
        "my-shot", "yorktown", "the-world-was-wide-enough",
    ],
    "rise up": [
        "my-shot", "right-hand-man", "the-world-was-wide-enough",
    ],
    "soldier's chorus": [
        "my-shot", "right-hand-man", "history-has-its-eyes-on-you",
        "whatd-i-miss", "the-world-was-wide-enough",
    ],
    "raise a glass": [
        "the-story-of-tonight", "the-story-of-tonight-reprise", "stay-alive",
        "the-world-was-wide-enough",
    ],
    "look around": [
        "the-schuyler-sisters", "that-would-be-enough", "take-a-break",
        "non-stop", "its-quiet-uptown",
    ],
    "right hand man": [
        "right-hand-man", "guns-and-ships", "non-stop",
    ],
    "helpless": [
        "helpless", "satisfied", "non-stop", "say-no-to-this",
    ],
    "satisfied": [
        "satisfied", "non-stop", "the-reynolds-pamphlet",
    ],
    "the other side": [
        "the-story-of-tonight-reprise", "yorktown",
        "the-world-was-wide-enough",
    ],
    "counting": [
        "ten-duel-commandments", "take-a-break", "blow-us-all-away",
        "stay-alive-reprise", "the-world-was-wide-enough",
    ],
    "narrative": [
        "that-would-be-enough", "burn",
        "who-lives-who-dies-who-tells-your-story",
    ],
    "that would be enough": [
        "that-would-be-enough", "non-stop", "its-quiet-uptown",
        "best-of-wives-and-best-of-women",
        "who-lives-who-dies-who-tells-your-story",
    ],
    "history has its eyes": [
        "history-has-its-eyes-on-you", "non-stop", "one-last-time",
        "hurricane",
    ],
    "running out of time": [
        "non-stop", "best-of-wives-and-best-of-women",
        "the-world-was-wide-enough",
        "who-lives-who-dies-who-tells-your-story",
    ],
    "room where it happens": [
        "the-room-where-it-happens", "we-know", "your-obedient-servant",
    ],
}

# Where the dictated form was shorthand or ambiguous, what it was read as.
NOTES = {
    "counting": "dictated as '123'; matches The Pudding's 'counting' motif",
    "running out of time": "dictated as 'non-stop and the last three songs' "
                           "-- read as tracks 44/45/46",
    "talk less smile more": "dictated as 'store of tonight' -- read as "
                            "The Story of Tonight (track 4), not the reprise",
    "soldier's chorus": "the wordless ensemble figure",
}

ALIASES = {  # link to the other sources' names for the same motif
    "how does a": "how does a…",
    "never be the same": "the world will never be the same",
    "talk less smile more": "talk less",
    "counting": "counting",
    "history has its eyes": "history has its eyes on you",
    "running out of time": "why do you write like you're running out of time?",
    "room where it happens": "the room where it happens",
}


def main():
    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    order = {s["slug"]: s["track"] for s in songs}

    bad = [(m, s) for m, ss in MOTIFS.items() for s in ss if s not in order]
    if bad:
        for m, s in bad:
            print(f"!! unknown slug '{s}' in motif '{m}'", file=sys.stderr)
        sys.exit(1)

    # MOTIFS is in dictation order, which was straight down the by-theme page.
    # That makes position the reliable join to the scraped captions -- the
    # caption *names* are not, since several open by quoting a song title
    # rather than the motif. Verified 21-for-21 against the slide order.
    motifs = []
    for i, (name, slugs) in enumerate(MOTIFS.items()):
        uniq = sorted(set(slugs), key=lambda s: order[s])
        if len(uniq) != len(slugs):
            print(f"!! duplicate song in '{name}'", file=sys.stderr)
        motifs.append({
            "name": name,
            "alias": ALIASES.get(name),
            "slideIndex": i,
            "songCount": len(uniq),
            "songs": [{"slug": s, "track": order[s]} for s in uniq],
            "note": NOTES.get(name),
        })
    motifs.sort(key=lambda m: m["name"])

    OUT.mkdir(parents=True, exist_ok=True)
    n_links = sum(m["songCount"] for m in motifs)
    (OUT / "manual.json").write_text(json.dumps({
        "source": "manual transcription (Hamilton Visualized by-theme slides)",
        "sourceUrl": "https://visualhamiltonmusical.wordpress.com/by-theme/",
        "method": "dictated by hand; read off the slide diagrams, which name "
                  "vertex sets the captions only partially list",
        "recorded": "2026-08-11",
        "note": "Song-level only, no timestamps. Slugs validated against "
                "songs.json.",
        "motifCount": len(motifs),
        "songLinkCount": n_links,
        "motifs": motifs,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"{len(motifs)} motifs, {n_links} motif-song links "
          f"-> {(OUT / 'manual.json').relative_to(ROOT)}")

    # coverage + what this adds over the scraped sources
    covered = {s for m in MOTIFS.values() for s in m}
    print(f"songs covered: {len(covered)}/46")
    gaps = [s["slug"] for s in songs if s["slug"] not in covered]
    print(f"songs with no motif: {len(gaps)}")
    if gaps:
        print("  " + ", ".join(gaps))

    pud = OUT / "pudding-hamilton.json"
    if pud.exists():
        p = json.loads(pud.read_text(encoding="utf-8"))
        pnames = {m["name"] for m in p["motifs"]} | {
            m["alias"] for m in p["motifs"] if m["alias"]}
        mine = set(MOTIFS) | {v for v in ALIASES.values()}
        print(f"\nvs The Pudding ({len(pnames)} names): "
              f"{len(mine & pnames)} shared")
        print("  only here: " + ", ".join(sorted(set(MOTIFS) - pnames)))


if __name__ == "__main__":
    main()
