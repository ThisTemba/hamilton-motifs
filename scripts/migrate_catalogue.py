#!/usr/bin/env python
"""One-shot: rewrite the motif catalogue to address occurrences by lyric line.

    python scripts/migrate_catalogue.py --check    # report only
    python scripts/migrate_catalogue.py            # rewrite catalogue.json

The old catalogue located an occurrence with a start and end in seconds. That
made every one of them un-reviewable by eye (`0.03`-`10.018` says nothing), and
it made the join to the lyrics fuzzy at both edges: a window overlapping a line
by a hundredth of a second pulled the whole line in, so occurrences routinely
displayed a trailing fragment of the line before them.

The new catalogue names the lines instead:

    { "song": "my-shot", "from": 1, "to": 5, "primary": true }

and everything else is derived at build time — playback start is the alignment's
start for line `from`, playback end is its end for line `to`, and the words come
from the lyrics file. Nothing is stored twice, the edges cannot be fractional,
and a human can check `my-shot:1-5` against the song.

An occurrence with no words to point at — a wordless ensemble figure, an
instrumental restatement — keeps an explicit `{"start": …, "end": …}` instead.
That is the exception, and the schema marks it as one rather than making every
occurrence pay for it.

This script converts the old file by resolving each window against the
alignments. A line joins an occurrence when at least HALF of it sounds inside
the window, which is what removes the edge fragments; where nothing clears that
bar the single best-overlapping line is used, so no occurrence is lost. Every
line it drops or adds is reported, because a few of those are judgement calls
that want a human eye.
"""

import argparse
import difflib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CATALOGUE = DATA / "motifs" / "catalogue.json"

# A line belongs to the window when at least this much of it sounds inside.
# Half is deliberately blunt: the cases it decides are the ones where a window
# clips a line's opening or closing syllable, and there is no principled
# fraction there — only "most of it" versus "a sliver of it".
COVERAGE = 0.5

STOPWORDS = {
    "a", "the", "of", "and", "to", "in", "i", "you", "it", "is", "my", "me",
    "we", "that", "on", "for", "be", "with", "so", "but", "not", "he", "his",
    "her", "she", "they", "as", "at", "all", "was", "are", "do", "no", "if",
    "or", "this", "your", "our", "am", "an", "there", "then", "when",
}


def load_alignments(songs):
    out = {}
    for s in songs:
        path = DATA / "alignments" / f"{s['track']:02d}-{s['slug']}.json"
        out[s["slug"]] = json.loads(path.read_text(encoding="utf-8"))["lines"]
    return out


def resolve(lines, start, end):
    """Window in seconds -> (from, to, dropped, kept). Line numbers are inclusive.

    `dropped` are lines the old fuzzy join would have shown and this one will
    not; they are the edge fragments the move is meant to remove.
    """
    touching, chosen = [], []
    for line in lines:
        overlap = min(line["end"], end) - max(line["start"], start)
        if overlap <= 0:
            continue
        span = line["end"] - line["start"]
        share = overlap / span if span > 0 else 1.0
        touching.append((line, share))
        if share >= COVERAGE:
            chosen.append(line)

    if not touching:
        return None
    if not chosen:
        # A window shorter than the line it sits inside. Keep the best single
        # line rather than dropping the occurrence.
        chosen = [max(touching, key=lambda t: t[1])[0]]

    lo, hi = chosen[0]["n"], chosen[-1]["n"]
    dropped = [l for l, _ in touching if not lo <= l["n"] <= hi]
    # Lines between lo and hi that fell under the bar are kept anyway: an
    # occurrence has to be a contiguous run to be expressible as from/to.
    kept = [l for l in lines if lo <= l["n"] <= hi]
    return lo, hi, dropped, kept


def words(text):
    return [w.lower().strip(".,!?—\"'()") for w in text.split()]


def classify(occurrence_texts):
    """'lyric' | 'melody' | 'both' — a first guess, for a human to correct.

    A motif whose statements share a real phrase is carrying words as well as a
    tune. One whose statements share nothing but grammar is a tune that came
    back under different words, and the page should not try to diff it.
    """
    if len(occurrence_texts) < 2:
        return "melody"
    first = words(" ".join(occurrence_texts[0]))
    for other in occurrence_texts[1:]:
        stream = words(" ".join(other))
        matcher = difflib.SequenceMatcher(None, first, stream, autojunk=False)
        for _, b, n in matcher.get_matching_blocks():
            run = stream[b:b + n]
            if len(run) >= 2 and any(w not in STOPWORDS for w in run):
                return "both"
    return "melody"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    align = load_alignments(songs)
    old = json.loads(CATALOGUE.read_text(encoding="utf-8"))

    motifs, notes = [], []
    dropped_total = 0

    for m in old["motifs"]:
        occurrences, texts = [], []
        for a in m["appearances"]:
            lines = align[a["slug"]]
            windows = [(a["primary"], True)] + [(e, False) for e in a["extras"]]
            for win, is_primary in windows:
                got = resolve(lines, win["start"], win["end"])
                if got is None:
                    notes.append(f"{m['name']} @ {a['slug']}: window "
                                 f"{win['start']}-{win['end']} covers no line — dropped")
                    continue
                lo, hi, dropped, kept = got
                occ = {"song": a["slug"], "from": lo, "to": hi}
                if is_primary:
                    occ["primary"] = True
                    texts.append([l["text"] for l in kept])
                occurrences.append(occ)
                for d in dropped:
                    dropped_total += 1
                    notes.append(f"{m['name']} @ {a['slug']}: dropped edge line "
                                 f"{d['n']} {d['text'][:48]!r}")

        if not occurrences:
            notes.append(f"{m['name']}: no usable occurrences — motif dropped")
            continue

        occurrences.sort(key=lambda o: (
            next(s["track"] for s in songs if s["slug"] == o["song"]), o["from"]))
        motifs.append({
            "name": m["name"],
            "kind": classify(texts),
            "source": m.get("source"),
            "note": None,
            "occurrences": occurrences,
        })

    motifs.sort(key=lambda m: m["name"])
    doc = {
        "title": "Hamilton motif catalogue",
        "note": (
            "The maintained motif set. An occurrence is a run of lyric lines in "
            "one song, `from`..`to` inclusive, numbered as in data/lyrics/. "
            "Playback times and the words themselves are derived from those "
            "numbers at build time and are deliberately not stored here. One "
            "occurrence per motif per song carries \"primary\": true — the "
            "statement every view draws and plays. `kind` is \"lyric\", "
            "\"melody\" or \"both\": a \"melody\" motif recurs as a tune under "
            "different words, so the page must not try to diff its text. A "
            "wordless occurrence may carry \"start\"/\"end\" in seconds instead "
            "of from/to."
        ),
        "motifs": motifs,
    }

    print(f"{len(motifs)} motifs, "
          f"{sum(len(m['occurrences']) for m in motifs)} occurrences")
    kinds = {}
    for m in motifs:
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    print(f"kind: {kinds}")
    print(f"edge lines removed by the {int(COVERAGE * 100)}% rule: {dropped_total}")
    for note in notes:
        print(f"  - {note}")

    if args.check:
        print("\n--check: nothing written")
        return
    CATALOGUE.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    print(f"\nwrote {CATALOGUE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
