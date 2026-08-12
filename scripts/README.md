# Scripts

Every script declares its role in its own docstring. The split is what it sounds
like: **active** means the web page depends on it, **reference** means it made
something we keep for provenance and then stopped mattering.

| Script | Role | What it does |
|---|---|---|
| `build_viz_data.py` | active | The only path from `data/` to the page. Resolves each catalogue occurrence's line range against the alignments and lyrics, writes `app/src/data/motifs.json`. Refuses to write if an occurrence names an unknown song, a line the song doesn't have, or a range that runs backwards. `--clips` chains `build_clips.py` after a successful write. |
| `align.py` | active | Forced alignment: gives every lyric line a start/end in its mp3. Produces `data/alignments/`, which is where every playback time ultimately comes from. |
| `check_alignment.py` | active | Finds stretches the alignment got wrong, by looking for audio asked to carry more words than can be articulated in it. `build_viz_data.py` imports it to refuse occurrences that would play the wrong audio. |
| `realign_counterpoint.py` | active | Repairs those stretches where several characters sing at once, by aligning each character's stream over the same audio independently. Run after `align.py`. |
| `tighten_onsets.py` | active | Pulls a line's start off audio it never sang — the laughter, shrieks and vamps a line can reach backwards over when the aligner spends a leading letter on them instead of the star token. Five lines album-wide. Run after `realign_counterpoint.py`. |
| `lines.py` | active | Prints lyric lines with numbers and timings, or searches the album for a phrase. How you find the line numbers to put in the catalogue. |
| `clean_lyrics.py` | active | Repairs and normalises `data/lyrics/`, resyncing the alignments' copy of the text. Idempotent; a clean tree reports nothing. Run after any hand edit to the lyrics. |
| `clip.py` | active | Spot-check utility — writes a wav for any line so you can check a timestamp by ear. |
| `migrate_catalogue.py` | reference | One-shot. Rewrote the catalogue from start/end seconds to line ranges. Kept for the record of how those numbers were derived. |
| `seed_catalogue.py` | reference | Created `data/motifs/catalogue.json` once, from the reference Pudding data. Superseded — it writes the old timestamped shape. |
| `fetch_annotations.py` | inert | Fetched `data/annotations/` (Genius community annotations). Nothing reads them yet; they are a standing source of human-asserted motif links for validating the catalogue later. |
| `reference/*.py` | reference | Produced the frozen files in `data/motifs/reference/`. See `reference/README.md`. |

## The usual loop

Edit `data/motifs/catalogue.json` by hand, then:

    python scripts/build_viz_data.py --clips
    cd app && npm run dev

`--clips` re-cuts `app/public/clips/` to match the bundle it just wrote, which is
the whole loop after a catalogue edit. It is a flag rather than the default
because this script is the one path from `data/` to the page and must not need
`data/audio/`, which a fresh clone does not have. Nothing chains past a refused
build: a bad catalogue edit exits before the clip step, so the clips stay
matching the last bundle that was actually written. Run `build_clips.py` on its
own when the bundle has not changed — `--force` to re-cut everything, or after
dropping the audio into a clone that was missing it.

The catalogue is the file to edit. Adding a motif, adding an occurrence, or
changing which statement represents a song are all edits to that one file —
`build_viz_data.py` derives every timestamp and every word from the line numbers
and validates as it goes.

To find the line numbers for an occurrence, read `data/lyrics/NN-slug.json`; to
check one by ear:

    python scripts/clip.py <slug> <line> [<end-line>]

## If you edit the lyrics

Line numbers are now addresses — the catalogue points at them. Changing the lines
of a song moves those addresses and invalidates its timings, so:

    python scripts/clean_lyrics.py            # repairs, normalises, says what needs realigning
    python scripts/align.py <slug>            # for each song it named
    python scripts/realign_counterpoint.py    # repair any counterpoint stretches
    python scripts/tighten_onsets.py          # pull line starts off audio they never sang
    python scripts/build_viz_data.py --clips

`align.py` alone cannot time the stretches where characters sing over each other —
see *Counterpoint* in `../data/README.md`. Always follow it with
`realign_counterpoint.py`, and take `check_alignment.py`'s warnings seriously:
an occurrence sitting on a bad stretch plays the wrong audio and looks fine.

`tighten_onsets.py` fixes a smaller and quieter fault, described under *Leading
slack* in `../data/README.md`. Both repair passes are safe to re-run: each one
skips what it has already marked.
