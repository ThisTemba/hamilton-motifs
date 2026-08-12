#!/usr/bin/env python
"""Repair and normalise data/lyrics/, then resync the text copied into alignments.

    python scripts/clean_lyrics.py --check    # report only, change nothing
    python scripts/clean_lyrics.py            # write the fixes

ROLE: active, but idempotent and rarely needed. Run it after any change to the
lyrics files; a clean tree reports nothing and writes nothing.

Two jobs.

**Stray speaker headers.** The lyrics were extracted from saved Genius pages,
where a speaker is a bracketed header line. When a header wrapped across two
lines in the source HTML the extractor failed to recognise it and passed it
through as lyrics, so the song carries lines nobody sings — and, worse, the
lines beneath them stay attributed to the previous speaker. A run of lines whose
concatenation is `[...]` is that failure, and nothing else looks like it. The
repair splits the block: the header becomes the speaker of everything that
followed it, and the phantom lines go.

**Text normalisation.** The album was captured over more than one sitting and
the files disagree with each other: curly apostrophes in some, straight in
others, a couple of stray markdown asterisks. None of it is audible, all of it
breaks string matching, so it is flattened to one convention.

Line numbers renumber contiguously afterwards, which is why alignments are
rewritten in the same pass: they carry their own copy of `n`, `speaker` and
`text`, and a stale copy is worse than no copy. Timings are never touched — a
song whose *lines* changed needs `scripts/align.py <slug>` re-run, and this
script says so rather than pretending it can fix the timings itself.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
LYRICS = DATA / "lyrics"
ALIGNMENTS = DATA / "alignments"

# Everything here is a rendering difference, never a difference in what is sung.
# Apostrophes go straight because that is what most of the corpus already uses
# and what every matcher downstream expects. Em dashes stay: a trailing "I am
# the—" is a real cut-off, not a typo.
SUBSTITUTIONS = [
    ("’", "'"), ("‘", "'"),        # curly apostrophes
    ("“", '"'), ("”", '"'),        # curly quotes
    ("…", "..."),                       # ellipsis
    ("–", "—"),                    # en dash -> em dash
    (" ", " "),                         # non-breaking space
]

HEADER = re.compile(r"^\[.*\]$", re.S)


def normalise(text):
    for old, new in SUBSTITUTIONS:
        text = text.replace(old, new)
    text = text.replace("*", "")             # stray markdown emphasis
    return re.sub(r"\s+", " ", text).strip()


def find_header_run(lines):
    """Index range of a run of lines that together form one `[SPEAKER]` header.

    Returns (i, j, speaker) for lines[i:j], or None. Single-line headers are
    caught by the same test, so a header that never wrapped is repaired too.
    """
    for i in range(len(lines)):
        if not lines[i]["text"].lstrip().startswith("["):
            continue
        joined = ""
        for j in range(i, min(i + 4, len(lines))):
            joined += lines[j]["text"].strip()
            if HEADER.match(joined):
                return i, j + 1, joined[1:-1].strip()
    return None


def repair_blocks(blocks):
    """Split any block whose lines contain a stray speaker header.

    The header applies to what comes *after* it, so the tail becomes a new block
    under that speaker and the header lines themselves are dropped.
    """
    out, notes = [], []
    queue = list(blocks)
    while queue:
        block = queue.pop(0)
        found = find_header_run(block["lines"])
        if found is None:
            out.append(block)
            continue
        i, j, speaker = found
        head, tail = block["lines"][:i], block["lines"][j:]
        dropped = [l["text"] for l in block["lines"][i:j]]
        notes.append((speaker, dropped))
        if head:
            out.append({"speaker": block["speaker"], "lines": head})
        if tail:
            # Re-queued rather than appended: one block can hold two headers.
            queue.insert(0, {"speaker": speaker, "lines": tail})
    return out, notes


def clean_song(path):
    """-> (doc, changed, report). `doc` is the repaired document."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    report = []

    blocks, notes = repair_blocks(doc["blocks"])
    for speaker, dropped in notes:
        report.append(f"stray header -> new speaker {speaker!r}; "
                      f"dropped {len(dropped)} phantom line(s): "
                      + " / ".join(repr(d) for d in dropped))

    retexted = 0
    for block in blocks:
        block["speaker"] = normalise(block["speaker"])
        for line in block["lines"]:
            cleaned = normalise(line["text"])
            if cleaned != line["text"]:
                retexted += 1
                line["text"] = cleaned
    if retexted:
        report.append(f"normalised text on {retexted} line(s)")

    n = 0
    renumbered = False
    for block in blocks:
        for line in block["lines"]:
            n += 1
            if line["n"] != n:
                renumbered = True
            line["n"] = n
    if renumbered:
        report.append(f"renumbered lines (now 1..{n})")

    doc["blocks"] = blocks
    doc["lineCount"] = n
    # Line numbers moved, so the timings keyed to them are no longer trustworthy.
    needs_realign = bool(notes)
    return doc, report, needs_realign


def resync_alignment(path, doc):
    """Copy the repaired speakers and text back onto the alignment's own copy.

    Timings are left exactly as they were. Where the repair removed lines the
    alignment is trimmed to match, but the numbers it keeps are the numbers the
    aligner produced for *different* text, which is why the caller is told to
    re-run alignment for that song.
    """
    if not path.exists():
        return None
    align = json.loads(path.read_text(encoding="utf-8"))
    src = {l["n"]: (b["speaker"], l["text"])
           for b in doc["blocks"] for l in b["lines"]}

    lines, changed = [], 0
    for line in align["lines"]:
        if line["n"] not in src:
            changed += 1
            continue                      # a phantom line; it has no timing to keep
        speaker, text = src[line["n"]]
        if line["speaker"] != speaker or line["text"] != text:
            changed += 1
        line["speaker"], line["text"] = speaker, text
        lines.append(line)

    if not changed:
        return None
    align["lines"] = lines
    align["lineCount"] = doc["lineCount"]
    align["alignedCount"] = len(lines)
    return align, changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="report what would change, write nothing")
    args = ap.parse_args()

    realign, touched = [], 0
    for path in sorted(LYRICS.glob("*.json")):
        doc, report, needs_realign = clean_song(path)
        align_path = ALIGNMENTS / path.name
        synced = resync_alignment(align_path, doc)

        if not report and not synced:
            continue
        touched += 1
        print(f"{path.name}")
        for line in report:
            print(f"  - {line}")
        if synced:
            print(f"  - alignment: resynced {synced[1]} line(s)")
        if needs_realign:
            realign.append(doc["slug"])

        if not args.check:
            path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                            encoding="utf-8")
            if synced:
                align_path.write_text(
                    json.dumps(synced[0], indent=1, ensure_ascii=False) + "\n",
                    encoding="utf-8")

    if not touched:
        print("lyrics are clean; nothing to do")
        return

    print(f"\n{touched} song(s) {'would change' if args.check else 'changed'}")
    if realign:
        print("\nLine numbers moved in these songs, so their timings no longer "
              "line up. Re-run alignment before trusting them:")
        for slug in realign:
            print(f"    python scripts/align.py {slug}")
        if args.check:
            return
        sys.exit(2)


if __name__ == "__main__":
    main()
