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

Monotonicity cuts the other way too: a hole in the timeline on *either* side of a
crammed run is audio the run could have spread into and did not, which is
independent evidence it is displaced. Runs sitting against a hole are judged
against a lower ceiling — see GAP_S and TRAIL_GAP_S.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from voices import alignment_text          # noqa: E402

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

# A hole this long in a song's timeline is the aligner admitting it found no
# words for a stretch of audio. Usually it is right — "Yorktown" really does go
# twelve seconds without a lyric. But alignment is monotonic, so a hole is also
# exactly where displaced lines would have come from: anything crammed in after
# one had the whole hole available and did not use it.
GAP_S = 10.0

# So a run that immediately follows a hole is judged against a much lower
# ceiling. On its own a rate this side of MAX_RATE means little; sitting against
# unused audio it means the run belongs inside that audio. The end of "Helpless"
# packs seven lines into 4.6s at 26 chars/sec — unremarkable anywhere else, and
# damning next to a sixteen-second hole it could have spread into.
GAP_RATE = 20.0

# The same argument runs backwards. Alignment is monotonic, so a crammed run can
# be displaced *out of* the audio behind it or *short of* the audio ahead of it,
# and idle audio on either side is the same evidence: the run had room it did not
# take. "Ten Duel Commandments" counts "one two three four five six seven eight
# nine" in 1.9s and then leaves 2.6s silent before "Number ten paces" — the count
# plainly belongs in the seconds the aligner declined to use.
#
# The threshold is far below GAP_S because the two positions are not equally
# ambiguous. A hole *before* a run is ordinary: intros, vamps and the space
# between verses leave long lyric-free stretches everywhere, so only a big one
# says anything. A hole *after* an already-oversubscribed run is not ordinary,
# and the conjunction is what earns the lower bar — across the album, a run over
# GAP_RATE with a hole this size behind it happens in exactly two places, one of
# them "Helpless", which the leading-gap rule already catches and repairs. At 5s
# it happens nowhere. This is measured specificity, not a margin of safety.
TRAIL_GAP_S = 2.5

# A core this long is real counterpoint: several voices at once, which the
# aligner cannot represent and gets badly wrong. Shorter cores are nearly always
# a burst of rapid antiphony — "Angelica / Eliza / And Peggy" traded in
# quarter-second lines — which reads as oversubscribed and is timed correctly.
# The first is a hard failure; the second is worth a look and no more.
SEVERE_CORE = 8

# --- spread thin ------------------------------------------------------------
#
# Everything above hunts audio asked to carry too many words. The opposite fault
# exists and is invisible to it: a run of lines each spread over far more audio
# than its words occupy. Nothing is displaced — the run starts and ends where it
# should — so the boundaries *inside* it are the lie, and the region's overall
# rate looks unremarkable if you measure it against the ceiling.
#
# The finale of "Alexander Hamilton" is the case that found this. Lines 46-54 are
# nine COMPANY lines over 36s: the company sings the title in overlapping waves
# and Genius flattens that to a sequential list, so the transcript cannot
# represent what the audio holds. The aligner crams "We are waiting in the wings
# for you" into 0.98s and then gives "You could never back down" 7.12s. Grown as
# a run those cancel — by the time the oversubscription test reaches line 48 the
# elapsed time has jumped 7s and the rate has collapsed to a lawful 7.4 — so the
# cramming hides behind the stretch and nothing flags.
#
# Measured as articulation rate the run is 5.3 characters per second, against an
# album median of 14. That is the signal: not too fast, far too slow, sustained.
SLOW_RATE = 6.0
SLOW_LINES = 5

# Low confidence is not evidence on its own — 30% of this album scores near zero
# from the band alone — but paired with an impossible rate it separates a stretch
# the model could not follow from a passage that is genuinely sparse and sung.
SLOW_SCORE = 0.05

# Measured over the seconds the lines actually occupy, never the span from first
# start to last end. A run with an instrumental hole inside it — "Yorktown" goes
# twelve seconds without a lyric — would otherwise read as spread thin on the
# strength of audio nobody claimed to be singing over.
#
# Album-wide this flags eleven songs, and the ones spot-checked are real:
# "Yorktown" holds `Left, right, hold` for 17.1s, "Take a Break" gives `You and I
# can go` 7.9s. It is reported and never refused — the fault does not displace
# anything downstream, so an occurrence outside the run is unharmed, and a run
# this common cannot be a build error.


def chars(text):
    # Only the words the aligner was asked to place. A parenthetical is a second
    # voice singing at the same time, and align.py leaves it out of the target,
    # so counting it here measures words against seconds nobody was fitting them
    # into: "I (I wanna be in the room)" reads as 900 characters per second and
    # flags a region that is fine. See voices.alignment_text.
    return len("".join(c for c in alignment_text(text) if c.isalnum()))


def suspect_regions(lines):
    """-> [(first_n, last_n, reason)] over a song's aligned lines."""
    # Lines already re-timed by realign_counterpoint.py are *meant* to overlap —
    # that is what simultaneous singing looks like once it is timed honestly.
    # Measuring articulation rate across them would flag the repair as the fault.
    if any(l.get("counterpoint") for l in lines):
        lines = [l for l in lines if not l.get("counterpoint")]
        if len(lines) < MIN_LINES:
            return []

    flagged, beside_gap = set(), set()
    for i in range(len(lines)):
        # A run sitting against a hole is measured against GAP_RATE: the unused
        # audio is corroboration the run does not have to supply on its own.
        # The hole behind the run is a property of where it starts, so it is
        # known here; the hole ahead depends on where it ends, so it is tested
        # per candidate end below.
        lead_gap = i > 0 and lines[i]["start"] - lines[i - 1]["end"] >= GAP_S
        total, j = 0, i
        while j < len(lines):
            total += chars(lines[j]["text"])
            elapsed = lines[j]["end"] - lines[i]["start"]
            trail_gap = (j + 1 < len(lines)
                         and lines[j + 1]["start"] - lines[j]["end"] >= TRAIL_GAP_S)
            gapped = lead_gap or trail_gap
            ceiling = GAP_RATE if gapped else MAX_RATE
            if j - i + 1 >= MIN_LINES and elapsed > 0 and total / elapsed > ceiling:
                flagged.update(range(i, j + 1))
                if gapped:
                    beside_gap.update(range(i, j + 1))
            if elapsed > 20:            # long enough to judge; stop growing
                break
            j += 1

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

    out, covered = [], set()
    for a, b, c in merged:
        why = "oversubscribed + drift" if c > b else "oversubscribed"
        if any(i in beside_gap for i in range(a, b + 1)):
            why = "beside a gap, " + why
        out.append((lines[a]["n"], lines[c]["n"], why, b - a + 1))
        covered.update(range(a, c + 1))

    # The opposite fault, reported separately. Core is 0 by construction: these
    # runs hold no oversubscribed core, and core length is what decides whether a
    # region is severe enough to stop a build. Spread-thin never should be — see
    # SLOW_RATE — and reporting 0 says so without a second severity channel.
    for a, b in spread_thin(lines):
        if not covered.isdisjoint(range(a, b + 1)):
            continue                    # the oversubscription report owns it
        out.append((lines[a]["n"], lines[b]["n"], "spread thin", 0))

    return sorted(out, key=lambda r: r[0])


def spread_thin(lines):
    """-> [(first_i, last_i)] runs of lines each stretched over audio they don't fill."""
    runs = []
    for i in range(len(lines)):
        best = None
        for j in range(i + SLOW_LINES - 1, min(i + 12, len(lines))):
            window = range(i, j + 1)
            if max(lines[k]["score"] for k in window) >= SLOW_SCORE:
                break               # a confident line ends the run, not just this window
            occupied = sum(lines[k]["end"] - lines[k]["start"] for k in window)
            if occupied <= 0:
                continue
            if sum(chars(lines[k]["text"]) for k in window) / occupied <= SLOW_RATE:
                best = j
        if best is not None:
            runs.append([i, best])

    merged = []
    for a, b in runs:
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [tuple(r) for r in merged]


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
