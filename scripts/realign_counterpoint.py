#!/usr/bin/env python
"""Re-time the stretches where characters sing over each other.

    python scripts/realign_counterpoint.py            # every suspect region
    python scripts/realign_counterpoint.py non-stop   # one song
    python scripts/realign_counterpoint.py --check    # report, write nothing

ROLE: active. Run after `align.py`, which cannot get these stretches right on
its own. `check_alignment.py` decides which stretches those are.

`align.py` aligns a song as one sequential stream of words, which is what forced
alignment is. Where the score writes counterpoint that assumption breaks badly:
the aligner has to fit lines that are sung *simultaneously* into audio that only
ever held one of them, so it squeezes every one of them and pushes the rest of
the song late. The tail of "Non-Stop" came out eight to twelve seconds adrift.

The fix is to stop asking one pass to hold every voice. Inside a flagged region
the lines are split into streams — consecutive lines led by the same character —
and each stream is aligned over the *same* audio independently. Nothing forces
two streams apart any more, so simultaneous lines are free to land on the same
seconds, which is what they actually do.

Lines re-timed this way carry `"counterpoint": true`. Their timings no longer
increase monotonically across the region, and that is the point: within one
stream they still do, and across streams they should not.
"""

import argparse
import json
import sys
from pathlib import Path

import torch
import torchaudio
import torchaudio.functional as AF

sys.path.insert(0, str(Path(__file__).resolve().parent))
from align import SR, load_audio, normalize          # noqa: E402
from build_viz_data import parse_speaker             # noqa: E402
from check_alignment import suspect_regions          # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# Audio either side of a region, so a stream has room to sit where it belongs
# rather than being pinned to the region's own (wrong) boundaries.
PAD_S = 6.0

# Forced alignment must consume the whole window it is given, so a stream with
# too few words to pin down gets smeared across it — "Why do you fight like"
# came out spanning ten seconds. Two guards: a stream needs enough words to
# constrain its own placement, and any line that lands slower than a human ever
# articulates is a smear rather than a timing, and is left as it was.
MIN_STREAM_WORDS = 8
MIN_RATE = 2.0

# Only sustained failures are repaired. A short oversubscribed run is usually a
# burst of rapid antiphony that is timed correctly — "The Schuyler Sisters"
# trading "Angelica / Eliza / And Peggy" in quarter-second lines reads as
# oversubscribed and is perfectly placed. Re-timing those made them worse. A run
# this long is a different animal: it is the score writing several voices at
# once, and the aligner has no way to represent it.
MIN_CORE_LINES = 8


def lead_name(speaker):
    """The character a line is led by — the stream it belongs to."""
    names = parse_speaker(speaker)
    return names[0] if names else "?"


def streams(lines):
    """Consecutive lines under the same lead -> one stream each."""
    out = []
    for line in lines:
        lead = lead_name(line["speaker"])
        if out and out[-1][0] == lead:
            out[-1][1].append(line)
        else:
            out.append((lead, [line]))
    return out


def align_stream(emit, ratio, offset, lines, dic, vocab, device):
    """Place `lines` inside one emission. -> [(n, start, end, score)]."""
    spec, tokens = [], []
    for line in lines:
        words = normalize(line["text"], vocab)
        spec.append((line["n"], len(words)))
        tokens += words
    if len(tokens) < MIN_STREAM_WORDS:
        return []

    flat = [c for w in tokens for c in w]
    tgt = torch.tensor([[dic[c] for c in flat]], device=device)
    if tgt.size(1) >= emit.size(1):
        return []                       # more letters than frames; cannot align

    path, scores = AF.forced_align(emit, tgt, blank=0)
    spans = torchaudio.functional.merge_tokens(path[0], scores[0].exp())

    bounds, acc = [], 0
    for w in tokens:
        bounds.append((acc, acc + len(w)))
        acc += len(w)

    out, wi = [], 0
    for n, count in spec:
        if count == 0:
            continue
        first, last = bounds[wi][0], bounds[wi + count - 1][1] - 1
        start = spans[first].start * ratio / SR + offset
        end = spans[last].end * ratio / SR + offset
        score = sum(s.score for s in spans[first:last + 1]) / max(1, last - first + 1)
        wi += count
        span = end - start
        if span <= 0 or (last - first + 1) / span < MIN_RATE:
            continue                    # smeared across the window, not timed
        out.append((n, round(start, 3), round(end, 3), round(float(score), 4)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug", nargs="?")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    targets = [s for s in songs if not args.slug or s["slug"] == args.slug]
    if args.slug and not targets:
        sys.exit(f"no song with slug '{args.slug}'")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    bundle = torchaudio.pipelines.MMS_FA
    model = bundle.get_model(with_star=False).to(device).eval()
    dic = bundle.get_dict()
    vocab = set(dic.keys())
    print(f"device={device}")

    changed = 0
    for song in targets:
        path = DATA / "alignments" / f"{song['track']:02d}-{song['slug']}.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        lines = doc["lines"]
        regions = suspect_regions(lines)
        if not regions:
            continue

        by_n = {l["n"]: l for l in lines}
        wav = load_audio(DATA / song["audioFile"])
        updates = {}

        for first, last, _, core in regions:
            if core < MIN_CORE_LINES:
                print(f"  {song['slug']} {first}-{last}: "
                      f"{core} core lines — too short to be counterpoint, left alone")
                continue
            block = [by_n[n] for n in range(first, last + 1) if n in by_n]
            t0 = max(0.0, block[0]["start"] - PAD_S)
            t1 = min(song["durationSeconds"], block[-1]["end"] + PAD_S)
            clip = wav[:, int(t0 * SR):int(t1 * SR)]
            with torch.inference_mode():
                emit, _ = model(clip.to(device))
            ratio = clip.size(1) / emit.size(1)

            # Only genuine multi-character counterpoint is repaired here. A
            # region that resolves to one stream is oversubscribed for a
            # different reason — Genius writes a second voice into the line
            # itself, as "Helpless (I do, I do, I do, I do)" — and re-timing one
            # stream against a padded window does not fix that. It only gives
            # short repeated lines room to wander, which is how "say no to this"
            # moved thirteen seconds. Left alone, and left flagged.
            placed = {}
            for lead, group in streams(block):
                got = align_stream(emit, ratio, t0, group, dic, vocab, device)
                if got:
                    placed[lead] = got
            if len(placed) < 2:
                print(f"  {song['slug']} {first}-{last}: "
                      f"one voice only — left alone")
                continue
            for got in placed.values():
                for n, start, end, score in got:
                    updates[n] = (start, end, score)

            print(f"  {song['slug']} {first}-{last}: "
                  f"{len(placed)} stream(s) over {t1 - t0:.1f}s")
            for n, (start, end, score) in sorted(updates.items()):
                if first <= n <= last:
                    old = by_n[n]
                    shift = start - old["start"]
                    if abs(shift) >= 0.5:
                        print(f"      line {n:>4} {old['start']:7.2f} -> {start:7.2f} "
                              f"({shift:+.2f}s)  {old['text'][:40]}")

        if not updates:
            continue
        changed += 1
        if args.check:
            continue
        for line in lines:
            if line["n"] in updates:
                start, end, score = updates[line["n"]]
                line["start"], line["end"], line["score"] = start, end, score
                line["counterpoint"] = True
        doc["meanScore"] = round(sum(l["score"] for l in lines) / len(lines), 4)
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")

    print(f"\n{changed} song(s) {'would change' if args.check else 'changed'}")


if __name__ == "__main__":
    main()
