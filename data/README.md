# Data

Source data for the Hamilton motifs project.

## Active or reference

One file here is maintained, and it is the one the site reads:

    data/motifs/catalogue.json      ACTIVE — hand-edited, feeds the web page

Everything under `data/motifs/reference/` is frozen background reading: the two
external catalogues and the readings derived from them. They shaped the
catalogue, they are kept for provenance, and they are not updated. Copying from
reference to catalogue is by hand, and it is the only direction anything moves.
The scripts split the same way — see `../scripts/README.md`.

`lyrics/`, `alignments/` and `songs.json` are active too: `build_viz_data.py`
needs all three to turn a motif window into the words sung inside it.
`annotations/` is inert — collected, not yet used.

## Files

- `songs.json` — all 46 tracks of *Hamilton: An American Musical* in Original Broadway Cast Recording order. Per song: `track` (1–46, continuous), `act`, `discTrack` (disc-relative, from the mp3 ID3 tags), `title`, `slug`, `durationSeconds`, `audioFile`, `hasLyrics`, `lyricsFile` (only when lyrics exist), `characters`, and `repriseOf` on reprises. `bonusTracks` lists stage material absent from the standard recording.
- `audio/` — 46 mp3s, ~334 MB. Commercially licensed; keep out of version control and off any deployed site.
- `lyrics/NN-slug.json` — one file per song that has lyrics, named by continuous track number.
- `alignments/NN-slug.json` — per-line audio timestamps. See *Alignments*.
- `annotations/NN-slug.json` — Genius community annotations. See *Annotations*.
- `motifs/catalogue.json` — **the** motif set. Occurrences are named by lyric line. See *Motifs*.
- `motifs/reference/` — frozen external catalogues (The Pudding, Hamilton Visualized) and the readings derived from them. See *Motifs* and `motifs/reference/README.md`.

## Lyrics format

Each file is:

```json
{
  "slug": "burn",
  "title": "Burn",
  "track": 38,
  "act": 2,
  "source": "genius.com (saved HTML)",
  "lineCount": 47,
  "blocks": [
    { "speaker": "ELIZA", "lines": [ { "n": 1, "text": "..." } ] }
  ]
}
```

`blocks` follow the song in order; each corresponds to one `[SPEAKER]` header in the source. `n` numbers lines continuously across the whole song (speaker headers are not counted), giving every line a stable `slug:n` address to anchor motif occurrences against.

Speaker strings are Genius's uppercase forms (`BURR`, `FULL COMPANY`, `ENSEMBLE WOMAN`) and are **not** yet normalised against the `characters` arrays in `songs.json`. Worth reconciling before motif work leans on speaker identity. 212 distinct headers, 53 of them used once.

Line text is normalised by `scripts/clean_lyrics.py`: straight apostrophes and quotes throughout, `...` for ellipses, em dashes kept because a cut-off `I am the—` is real. Run it after any hand edit; a clean tree reports nothing.

Genius writes simultaneous voices into a single line — `Helpless (I do, I do, I do, I do)` is two people at once. 253 lines do this. It is **deliberately not modelled**: the parenthetical stays in the text and the page styles it back. Revisit only if the counterpoint-heavy songs read badly.

## Alignments

`alignments/NN-slug.json` gives every lyric line a start/end timestamp in its mp3, so a
line can be played back directly:

```json
{
  "slug": "burn", "durationSeconds": 225.4,
  "model": "torchaudio MMS_FA (CTC forced alignment)",
  "lineCount": 47, "alignedCount": 47, "meanScore": 0.81,
  "lines": [ { "n": 1, "speaker": "ELIZA", "text": "...",
               "start": 12.44, "end": 15.02, "score": 0.93 } ]
}
```

`n` matches the line numbering in `lyrics/`, so `slug:n` addresses both the text and its
audio.

`score` is the mean CTC posterior for that line (0–1). It measures *acoustic* confidence,
not alignment correctness, and it runs low across this album (0.49 mean) because the model
is scoring sung and rapped vocals over a loud instrumental bed — conditions it was not
trained on. A low score does **not** imply bad timing: "The Schuyler Sisters" scores 0.13
yet aligns monotonically across 97% of the track. Use it to rank lines *relative* to each
other when spot-checking, not as an absolute quality gate.

Structural checks are the better health signal, and the current run passes them cleanly:
all 46 songs aligned, 3,436/3,436 lines placed, zero non-monotonic lines and zero
timestamps past end-of-track. Roughly 4% of lines come out under 0.25s, which is mostly
genuine — the score is full of one-word interjections.

The catalogue now addresses occurrences *by line number*, so alignments and lyrics have to
agree on `n` exactly. Anything that changes the lyric lines of a song invalidates that
song's timings — `clean_lyrics.py` says which songs to re-align when it moves a number.

Produced by `scripts/align.py`, which runs a wav2vec2 CTC model in *forced* mode — it is
constrained to the lyrics we already have and only decides when each known word occurs,
which is far more robust on a dense mix than free transcription. A star token absorbs
audio with no matching transcript (instrumental intros, vamps, ensemble ad-libs) so those
stretches don't drag real words out of position.

### Counterpoint

Forced alignment assumes one sequential stream of words. Where the score writes genuine
counterpoint — two characters singing *different* lyrics simultaneously — the audio holds
parallel streams the transcript cannot represent, and the failure is not a wobble. The
aligner has to fit every simultaneous line end-to-end into audio that only ever carried one
of them, so it compresses them all and pushes the rest of the song late.

In the last thirty seconds of "Non-Stop" that displaced Hamilton's lines by **eight to
twelve seconds**: the catalogue asked for "I am Alexander Hamilton" and playback produced
the word "shot" from two lines later. Nothing about the catalogue entry looked wrong.

Do **not** use `score` to find these. 30% of this album's lines score near zero simply
because they are sung over a loud band, and almost all of them are timed correctly.
`scripts/check_alignment.py` looks for *oversubscription* instead — a stretch of audio asked
to carry more words than anyone could physically articulate inside it, which only happens
where lines overlap. It separates the **core** oversubscribed run from the drift downstream
of it, and the core's length is what matters:

- **Core of 8+ lines** — real counterpoint, several voices at once. `scripts/realign_counterpoint.py`
  repairs it by splitting the region into per-character streams and aligning each over the
  *same* audio independently, so simultaneous lines are free to land on the same seconds.
  Repaired lines carry `"counterpoint": true` and are deliberately **not** monotonic across
  the region — within one stream they still are, and across streams they should not be.
  `build_viz_data.py` refuses to build an occurrence resting on an unrepaired one.
- **Shorter core** — nearly always a burst of rapid antiphony that is timed correctly.
  "The Schuyler Sisters" trading `Angelica / Eliza / And Peggy` in quarter-second lines reads
  as oversubscribed and is perfectly placed; re-timing it made it worse. These are reported
  as build warnings and left alone.

Only "Non-Stop" (core of 13) currently qualifies for repair. Its five finale lines were
checked against a hand-built single-voice alignment and match it to within 0.01s.

Check any line by ear with:

    python scripts/clip.py <slug> <line> [<end-line>]

which writes a wav to `clips/`.

## Annotations

`annotations/NN-slug.json` holds the Genius community annotations for each song — the
prose commentary attached to specific lyric spans. 1,934 referents / 1,954 annotations
across all 46 songs.

```json
{
  "slug": "burn", "geniusSongId": 2315135,
  "referentCount": 22, "annotationCount": 22,
  "referents": [ { "referentId": 7927282, "fragment": "...",
                   "isDescription": false, "url": "https://genius.com/...",
                   "annotations": [ { "id": 123, "body": "...", "votes": 41,
                                      "verified": false, "authors": ["..."] } ] } ]
}
```

`fragment` is the lyric span the annotation covers. It is *not* yet matched to a line
number — joining `fragment` back onto `lyrics/` line `n` is an open task, and the spans
frequently cover several lines at once, so the join is many-to-many.

Why these matter for motif work: annotators routinely state cross-song links outright.
659 annotations name another song by title, and 420 use explicit callback vocabulary
("reprise", "echoes", "foreshadows", "comes back"). That is several hundred
human-asserted motif links usable as an answer key when validating any automated
similarity measure. Density tracks the show's real callback sites — *The World Was Wide
Enough*, *Non-Stop*, *Satisfied*, *Right Hand Man*, *My Shot* lead.

Fetched by `scripts/fetch_annotations.py` (needs `GENIUS_ACCESS_TOKEN`; caches per song).
Note the Genius API deliberately does not serve lyrics — only annotations — which is
exactly the gap the saved HTML left. Song ids come from the saved pages rather than a
title search, so nothing has to guess which Genius song a track is.

Annotation bodies are user-written Genius content. Fine for local analysis and for
deriving links from; republishing the prose is a separate question.

## Motifs

### `motifs/catalogue.json` — the maintained set

A motif is a thing that comes back: a lyric, a tune, or both. An occurrence is one
statement of it, and it exists so you can do two things — hear that stretch of the track,
and read the words sung in it. Both derive from one address:

```json
{ "name": "aim no higher", "kind": "both", "source": "pudding", "note": null,
  "occurrences": [
    { "song": "ten-duel-commandments",     "from": 45, "to": 48, "primary": true },
    { "song": "blow-us-all-away",          "from": 72, "to": 75, "primary": true },
    { "song": "the-world-was-wide-enough", "from": 42, "to": 45, "primary": true }
  ] }
```

`from`/`to` are inclusive lyric line numbers as in `lyrics/`. **Playback times and lyric
text are not stored here** — `build_viz_data.py` derives the window from the alignment's
start of line `from` and end of line `to`, and the words from the lyrics file. Nothing is
written twice, so nothing can disagree with itself.

This replaced start/end seconds, which had two costs. Seconds are unreviewable — `0.03`–
`10.018` tells you nothing, `my-shot:1-5` you can check. And they made the join fuzzy: a
window overlapping a line by a hundredth of a second dragged the whole line in, so roughly
one occurrence in ten opened with a fragment of the line before it. Line addressing makes
that impossible by construction.

Fields:

- `kind` — `both` (words and tune together), `lyric` (words alone), or `melody` (a tune
  returning under different words). `melody` occurrences get no lyric highlighting, because
  there is no shared text to find and looking anyway lights up coincidental grammar. The
  current values are a machine first guess and want a human pass.
- `primary` — one occurrence per motif per song carries it: the statement every view draws
  and plays. The others still count and still show their timings.
- `source` — where the motif came from; `note` — free text, for anything that needs saying.
- A wordless occurrence — an instrumental restatement, an ensemble figure — may carry
  `start`/`end` in seconds instead of `from`/`to`. That is the exception, and the schema
  marks it as one rather than making every occurrence pay for it.

Migrated from the timestamped form by `scripts/migrate_catalogue.py` (one-shot; kept for
the record of how the numbers were derived).

### The two external catalogues

Neither is derived from this repo's own analysis. Both are *inputs* to a motif collection,
not the collection itself.

### `motifs/reference/pudding-hamilton.json`

From The Pudding's [*How musicals use motifs to tell
stories*](https://pudding.cool/2025/12/motifs/) (Dec 2025). **36 motifs, 167 timestamped
occurrences**, 35 of them spanning more than one song.

```json
{ "name": "aaron burr sir", "alias": null, "emoji": "🎩",
  "occurrenceCount": 5, "songCount": 5,
  "occurrences": [ { "slug": "aaron-burr-sir", "track": 2,
                     "start": 13.522, "end": 23.709,
                     "characters": ["aaron burr", "alexander hamilton"] } ] }
```

These are **musical** motifs — recurring *tunes* — hand-labelled by ear. That is a
different object from lyric repetition: a melody can return under entirely different
words, and those cases are invisible to any text-similarity method. This is the part of
the problem that could not have been derived from `lyrics/`.

Timestamps drop straight onto our audio with no offset. Their track durations match ours
to within 0.021–0.056s on all 46 tracks — the same source audio, re-encoded (MP3 encoders
pad the final frame). That is far below the precision of a hand-drawn 10–15s region.

Licensed MIT via [github.com/the-pudding/motifs-data](https://github.com/the-pudding/motifs-data),
so usable in a published visualiser with ordinary attribution. That repo is a Sept-2025
snapshot, though: 163 regions against the live build's 165, none the live build lacks, and
an older naming scheme. Diffed by region id the live bundle is a strict superset, so
`scripts/reference/fetch_pudding_motifs.py` scrapes the deployed bundle and keeps the repo's names
as `alias`. The trade-off is that the scrape targets a build artifact and **will break on
their next deploy** — the committed JSON is the durable copy.

Two data quirks, both preserved rather than papered over: region id
`region-9me5rf0kbrs` is reused across three distinct occurrences in their source, and 10
of our 46 songs carry no motif at all (Burn, Hurricane, Dear Theodosia, both Cabinet
Battles, What'd I Miss among them). The story was illustrating a concept across three
musicals, not exhaustively cataloguing Hamilton — so treat this as a high-quality seed,
not a complete set.

### `motifs/reference/visualhamilton.json`

From [*Hamilton, Visualized*](https://visualhamiltonmusical.wordpress.com/) (2015), one
author's leitmotif mapping. **62 caption entries** (21 by-theme, 41 by-song), 37 linking
two or more songs, 126 song references resolved, covering 38 of 46 songs.

The site's visualisations are flat PNG slides with no underlying data. What *is* machine
readable is each slide's `<figcaption>` — prose analysis naming the songs a motif runs
through. `scripts/reference/fetch_visualhamilton.py` takes the captions, recovers the motif name
from the leading quoted phrase, and resolves mentioned songs to slugs, keeping the caption
as evidence.

Song-level only — **no timestamps** — and one person's ear rather than a systematic pass.
Its value is as a second independent opinion: where it and The Pudding agree, found a
decade apart by different people, a motif is probably real. It also carries motifs The
Pudding lacks ("rise up!", "soldier's chorus", "the world will never be the same").

Known rough edges: 8 entries resolved zero songs (captions that discuss a motif without
naming other titles); "that would be enough" and "non-stop" each appear twice as motif
names and need merging or disambiguating; 8 songs are never referenced.

**The slide images are not extracted, and they do contain information the captions
don't.** Every slide shares one fixed layout — all 46 titles ringed around the perimeter
in identical positions. By-theme slides place vertices at the songs holding a motif and
join them as a complete graph, in two colour shades whose meaning is never stated (on
"Wait for it" the lighter shade appears to mark foreshadowed instances). By-song slides
are the richer half: the focal song is highlighted and rays fan out colour-coded per
motif, **with a named legend inside the image**. The captions miss real edges — "Wait for
it" shows a vertex at Non-Stop that its caption never mentions.

Extraction is tractable (calibrate the label ring once, detect line endpoints, cluster by
colour, snap to nearest anchor) but is a few hours of fiddly computer vision at 960x720
with overlapping and text-occluded lines, for a moderate gain over the captions. Deferred.
If the motif set proves too thin, transcribing the 42 by-song slides by reading them
directly is very feasible — just not reproducible the way a script is.

No stated licence. Local research copy; the derived motif→song mapping is factual, but the
caption prose should not be republished without asking.

## Provenance

Lyrics were extracted from saved genius.com pages. Those raw `*.html` captures and their `*_files/` asset folders have since been removed from this directory — extraction is settled and the caches they fed (`data/annotations/`, `data/motifs/reference/pudding-hamilton.json`) are committed. They were the source of the Genius song ids `scripts/fetch_annotations.py` uses, so re-fetching annotations from scratch would mean saving the pages again.

Sources by licence, since they differ and it matters at publication time:

| Source | Licence | Safe to republish? |
|---|---|---|
| The Pudding motifs | MIT | Yes, with attribution |
| Genius annotations | User-written, Genius ToS | Derive links; don't republish prose |
| Hamilton, Visualized | None stated | Derive mapping; ask before republishing captions |
| Lyrics / audio | Commercial | No |
