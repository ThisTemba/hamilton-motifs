#!/usr/bin/env python
"""Force-align lyrics to audio, producing per-line timestamps.

Uses torchaudio's MMS_FA wav2vec2 CTC model. Unlike free transcription, forced
alignment is constrained to the lyrics we already have, so it only has to decide
*when* each known word occurs -- much more robust on a dense mix than ASR.

    python scripts/align.py            # align every song with lyrics
    python scripts/align.py burn        # align one song by slug

Writes data/alignments/NN-slug.json.

ROLE: active. The alignments this writes are what turn a motif window into
the words actually sung inside it, so scripts/build_viz_data.py depends on
them. See scripts/README.md.
"""
import argparse, json, os, re, sys, unicodedata
from pathlib import Path

import soundfile as sf
import torch
import torchaudio
import torchaudio.functional as AF

sys.path.insert(0, str(Path(__file__).resolve().parent))
from voices import alignment_text          # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "alignments"
SR = 16000
CHUNK_S = 60          # emission chunk length
OVERLAP_S = 5         # context overlap, trimmed after inference

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "  twenty thirty forty fifty sixty seventy eighty ninety".split(" ")


def num_to_words(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        t, r = divmod(n, 10)
        return TENS[t] + (" " + ONES[r] if r else "")
    if n < 1000:
        h, r = divmod(n, 100)
        return ONES[h] + " hundred" + (" " + num_to_words(r) if r else "")
    if n < 10000:
        # years read as pairs: 1800 -> eighteen hundred, 1776 -> seventeen seventy six
        hi, lo = divmod(n, 100)
        if lo == 0:
            return num_to_words(hi) + " hundred"
        return num_to_words(hi) + " " + (("oh " + ONES[lo]) if lo < 10 else num_to_words(lo))
    return " ".join(ONES[int(c)] for c in str(n))


def normalize(text: str, vocab: set) -> list:
    """Lyric line -> list of alignment tokens (words), or [] if nothing usable."""
    t = unicodedata.normalize("NFKD", text)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("&", " and ").replace("’", "'").replace("‘", "'")
    t = re.sub(r"#(\d+)", r" number \1 ", t)
    t = re.sub(r"\$(\d+)", r" \1 dollars ", t)
    t = t.lower()
    t = re.sub(r"(\d+)", lambda m: " " + num_to_words(int(m.group(1))) + " ", t)
    t = re.sub(r"[^a-z' ]+", " ", t)
    words = []
    for w in t.split():
        w = w.strip("'")
        w = "".join(c for c in w if c in vocab)
        if w:
            words.append(w)
    return words


def load_audio(path: Path) -> torch.Tensor:
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    wav = torch.from_numpy(data).mean(dim=1, keepdim=True).T  # mono, (1, N)
    if sr != SR:
        wav = AF.resample(wav, sr, SR)
    return wav


@torch.inference_mode()
def emissions(model, wav: torch.Tensor, device) -> torch.Tensor:
    """Frame-wise log-probs for the whole song, computed in overlapping chunks."""
    n = wav.size(1)
    step, ov = CHUNK_S * SR, OVERLAP_S * SR
    parts, ratio = [], None
    pos = 0
    while pos < n:
        start = max(0, pos - ov)
        end = min(n, pos + step + ov)
        chunk = wav[:, start:end].to(device)
        emit, _ = model(chunk)
        if ratio is None:
            ratio = chunk.size(1) / emit.size(1)
        # trim the context frames back off
        lead = int((pos - start) / ratio)
        keep_to = emit.size(1) - int((end - min(n, pos + step)) / ratio)
        parts.append(emit[:, lead:keep_to].cpu())
        pos += step
    return torch.cat(parts, dim=1), ratio


def align_song(song, model, bundle, device, vocab):
    lyr = json.loads((DATA / song["lyricsFile"]).read_text(encoding="utf-8"))

    # flatten to lines, remembering which speaker each came from
    lines = []
    for b in lyr["blocks"]:
        for l in b["lines"]:
            lines.append({"n": l["n"], "text": l["text"], "speaker": b["speaker"]})

    # build the token stream, tracking which line each word belongs to
    words, word_line = [], []
    for li, l in enumerate(lines):
        for w in normalize(alignment_text(l["text"]), vocab):
            words.append(w)
            word_line.append(li)
    if not words:
        return None, "no alignable words"

    wav = load_audio(DATA / song["audioFile"])
    duration = wav.size(1) / SR
    emit, ratio = emissions(model, wav, device)

    # star token absorbs audio with no matching transcript (intros, vamps,
    # ensemble ad-libs) so those regions don't drag real words out of place
    star = torch.full((1, emit.size(1), 1), -20.0)
    emit_s = torch.cat([emit, star], dim=2)
    star_id = emit.size(2)

    dic = bundle.get_dict()
    targets, tgt_line = [], []
    for w, li in zip(words, word_line):
        targets.append(star_id)
        tgt_line.append(-1)
        for c in w:
            targets.append(dic[c])
            tgt_line.append(li)
    targets.append(star_id)
    tgt_line.append(-1)

    tgt = torch.tensor([targets], dtype=torch.int32)
    try:
        path, scores = AF.forced_align(emit_s, tgt, blank=0)
    except Exception as e:
        return None, f"forced_align failed: {e}"
    path, scores = path[0], scores[0].exp()

    # frame -> seconds, collecting spans per line
    sec = ratio / SR
    spans = {}
    # recover which target token each frame consumed, via the standard CTC merge
    tok_idx, prev = [], -1
    ti = -1
    for frame, tok in enumerate(path.tolist()):
        if tok == 0:
            tok_idx.append(-1)
            prev = 0
            continue
        if tok != prev:
            ti += 1
        tok_idx.append(ti)
        prev = tok
    for frame, ti_ in enumerate(tok_idx):
        if ti_ < 0 or ti_ >= len(tgt_line):
            continue
        li = tgt_line[ti_]
        if li < 0:
            continue
        s = spans.setdefault(li, {"first": frame, "last": frame, "score": [], "n": 0})
        s["first"] = min(s["first"], frame)
        s["last"] = max(s["last"], frame)
        s["score"].append(scores[frame].item())

    out_lines, prev_end = [], 0.0
    for li, l in enumerate(lines):
        sp = spans.get(li)
        if not sp:
            out_lines.append({**l, "start": None, "end": None, "score": None})
            continue
        start = round(sp["first"] * sec, 3)
        end = round((sp["last"] + 1) * sec, 3)
        out_lines.append({
            "n": l["n"], "speaker": l["speaker"], "text": l["text"],
            "start": start, "end": end,
            "score": round(sum(sp["score"]) / len(sp["score"]), 4),
        })
        prev_end = end

    aligned = [l for l in out_lines if l["start"] is not None]
    return {
        "slug": song["slug"], "title": song["title"], "track": song["track"],
        "audioFile": song["audioFile"],
        "durationSeconds": round(duration, 2),
        "model": "torchaudio MMS_FA (CTC forced alignment)",
        "lineCount": len(out_lines),
        "alignedCount": len(aligned),
        "meanScore": round(sum(l["score"] for l in aligned) / max(1, len(aligned)), 4),
        "lines": out_lines,
    }, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slugs", nargs="*", help="song slugs (default: all with lyrics)")
    ap.add_argument("--cpu", action="store_true")
    args = ap.parse_args()

    device = torch.device("cpu" if args.cpu or not torch.cuda.is_available() else "cuda")
    bundle = torchaudio.pipelines.MMS_FA
    model = bundle.get_model(with_star=False).to(device).eval()
    vocab = set(bundle.get_dict().keys())

    songs = json.loads((DATA / "songs.json").read_text(encoding="utf-8"))["songs"]
    todo = [s for s in songs if s.get("hasLyrics")]
    if args.slugs:
        todo = [s for s in todo if s["slug"] in args.slugs]
    OUT.mkdir(exist_ok=True)

    print(f"device={device}  songs={len(todo)}", flush=True)
    for s in todo:
        res, err = align_song(s, model, bundle, device, vocab)
        if err:
            print(f"  !! {s['slug']}: {err}", flush=True)
            continue
        p = OUT / f"{s['track']:02d}-{s['slug']}.json"
        p.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  {s['track']:>2} {s['slug']:<42} "
              f"{res['alignedCount']}/{res['lineCount']} lines  "
              f"score={res['meanScore']:.3f}", flush=True)


if __name__ == "__main__":
    main()
