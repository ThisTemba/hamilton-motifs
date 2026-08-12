#!/usr/bin/env python
"""Find stretches where the alignment cannot be trusted, and say why.

    python scripts/check_alignment.py             # every song
    python scripts/check_alignment.py non-stop    # one song
    python scripts/check_alignment.py --json      # machine-readable

ROLE: active. `build_viz_data.py` uses this to refuse to ship a motif occurrence
whose playback would be wrong.

Forced alignment assumes the transcript is one sequential stream of words. Where
the score writes counterpoint — two or more characters singing *different* lyrics
at the same time — that assumption is false, and the failure is not a wobble. The
aligner has to fit every simultaneous line end-to-end into audio that only ever
held one of them, so it compresses them all and pushes everything downstream. In
the last thirty seconds of "Non-Stop" that displaced Hamilton's lines by eight to
twelve seconds: asking for "I am Alexander Hamilton" played the word "shot" from
two lines later.

The detector does not look for low confidence — 30% of this album's lines score
near zero simply because they are sung over a loud band, and almost all of them
are timed correctly. It looks for **oversubscription**: a stretch of audio that
has been asked to carry more words than anyone could physically articulate inside
it. That only happens where lines overlap, which is exactly the failure case.

Because forced alignment is monotonic, an oversubscribed stretch also displaces
everything after it until the aligner catches up on a line it is confident about.
So a flagged region runs from the start of the oversubscription to the next
trustworthy anchor.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# Sustained articulation ceiling, in alphanumeric characters per second. The
# album's median line runs at 14 and its 90th percentile at 21; "Guns and Ships"
# — the fastest rapping in the show — peaks around 25 over a sustained run.
# Above 30 nobody is articulating anything, so the only way a stretch reads that
# fast is that it is holding words that were never sequential.
MAX_RATE = 30.0

# How confident a line must be to count as solid ground for the aligner to
# recover on. Deliberately high: the point is to end the region somewhere the
# timing is definitely right, not as early as possible.
ANCHOR_SCORE = 0.5

# An oversubscribed stretch has to be long enough to be structural rather than
# one clipped interjection.
MIN_LINES = 3

# How far past an oversubscribed run the displacement is assumed to reach. The
# anchor score alone is not enough of a stop: songs like "The Schuyler Sisters"
# score under 0.5 almost everywhere despite being timed correctly, so waiting
# for a confident line there swallowed the rest of the track.
MAX_DRIFT_LINES = 8

# A core this long is real counterpoint: several voices at once, which the
# aligner cannot represent and gets badly wrong. Shorter cores are nearly always
# a burst of rapid antiphony — "Angelica / Eliza / And Peggy" traded in
# quarter-second lines — which reads as oversubscribed and is timed correctly.
# The first is a hard failure; the second is worth a look and no more.
SEVERE_CORE = 8


def chars(text):
    return len("".join(c for c in text if c.isalnum()))


def suspect_regions(lines):
    """-> [(first_n, last_n, reason)] over a song's aligned lines."""
    # Lines already re-timed by realign_counterpoint.py are *meant* to overlap —
    # that is what simultaneous singing looks like once it is timed honestly.
    # Measuring articulation rate across them would flag the repair as the fault.
    if any(l.get("counterpoint") for l in lines):
        lines = [l for l in lines if not l.get("counterpoint")]
        if len(lines) < MIN_LINES:
            return []

    flagged = set()
    for i in range(len(lines)):
        total, j = 0, i
        while j < len(lines):
            total += chars(lines[j]["text"])
            elapsed = lines[j]["end"] - lines[i]["start"]
            if j - i + 1 >= MIN_LINES and elapsed > 0 and total / elapsed > MAX_RATE:
                flagged.update(range(i, j + 1))
            if elapsed > 20:            # long enough to judge; stop growing
                break
            j += 1

    if not flagged:
        return []

    # Grow each run forward to the next line the aligner was sure about: until
    # then its timings are still carrying the displacement.
    spans, i = [], 0
    order = sorted(flagged)
    while i < len(order):
        start = end = order[i]
        while i < len(order) and order[i] <= end + 1:
            end = max(end, order[i])
            i += 1
        settle, limit = end, min(end + MAX_DRIFT_LINES, len(lines) - 1)
        while settle < limit and lines[settle + 1]["score"] < ANCHOR_SCORE:
            settle += 1
        spans.append([start, end, settle])

    # Settling can push one region into the next; they are the same failure.
    merged = []
    for start, core_end, settle in spans:
        if merged and start <= merged[-1][2] + 1:
            merged[-1][1] = max(merged[-1][1], core_end)
            merged[-1][2] = max(merged[-1][2], settle)
        else:
            merged.append([start, core_end, settle])

    return [(lines[a]["n"], lines[c]["n"],
             "oversubscribed + drift" if c > b else "oversubscribed",
             b - a + 1)
            for a, b, c in merged]


def songs():
    return json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]


def scan(song):
    path = DATA / "alignments" / f"{song['track']:02d}-{song['slug']}.json"
    lines = json.loads(path.read_text(encoding="utf-8"))["lines"]
    return suspect_regions(lines), lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug", nargs="?")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    targets = [s for s in songs() if not args.slug or s["slug"] == args.slug]
    if args.slug and not targets:
        sys.exit(f"no song with slug '{args.slug}'")

    out, total = {}, 0
    for song in targets:
        regions, lines = scan(song)
        if not regions:
            continue
        out[song["slug"]] = [{"from": a, "to": b, "reason": r, "coreLines": c}
                             for a, b, r, c in regions]
        total += sum(r["to"] - r["from"] + 1 for r in out[song["slug"]])

    if args.json:
        print(json.dumps(out, indent=1))
        return

    if not out:
        print("no suspect regions")
        return
    print(f"{total} lines in suspect regions across {len(out)} song(s)\n")
    for slug, regions in out.items():
        print(f"  {slug}")
        for r in regions:
            print(f"    lines {r['from']}-{r['to']}  ({r['reason']}, "
                  f"{r['coreLines']} core)")
    print("\nOccurrences addressing these lines will play the wrong audio.")


if __name__ == "__main__":
    main()
