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

**Unless the run sits against a hole.** Alignment is monotonic, so a stretch of a song with
no lyric on it is exactly where displaced lines would have come from: anything crammed in
beside one had all that audio available and did not use it. The end of "Helpless" packs seven
lines into 4.6s at 26 chars/sec — unremarkable on its own, and damning next to the
sixteen-second hole in front of it. So a run against a hole is judged against a much lower
ceiling (`GAP_RATE`, 20 chars/sec), and is repaired whatever its core length: the hole is
independent proof the lines are displaced, which is the only thing core length was ever
deciding.

The hole counts on **either side**, at different sizes. A hole *before* a run has to be 10s
(`GAP_S`) because leading holes are ordinary — intros, vamps, the space between verses leave
lyric-free stretches everywhere, so only a big one says anything. A hole *after* an already
oversubscribed run is not ordinary, so it only has to be 2.5s (`TRAIL_GAP_S`). That asymmetry
is measured specificity rather than a safety margin: album-wide, a run over `GAP_RATE` with a
trailing hole that size occurs in exactly two places, and at 5s in none. "Ten Duel
Commandments" counts `one two three four five six seven eight nine` in 1.9s and then leaves
2.6s silent before `Number ten paces` — the count plainly belongs in the seconds the aligner
declined to use, and the tail of `Summon all the courage you require` was clipped half a
second short as collateral.

Repairing a gap region needs the window to reach back across the hole. Padding alone cannot,
because it is measured from timings that are themselves the error, so the window starts at
the end of the last line before the hole.

**A region that already holds repaired lines is left alone.** It has been through the pass
once, when the flag described the whole failure; what is left over is the residue the first
attempt could not place. Re-running is not a second opinion, because the repaired lines are
excluded from the rate measurement that flagged it, so the region the detector is describing
is no longer the region being aligned. Ignoring this carried `Satisfied, satisfied` thirty
seconds onto the later chorus of "Non-Stop".

The repair pass aligns with MMS_FA's **star token** at each end of every stream. Ordinary
forced alignment must consume the whole window it is given, and these windows deliberately
hold audio the stream does not cover — the padding, the hole, and every second the *other*
voices are singing. Without a star to absorb it the leftovers smear into the neighbouring
lines: the three `In New York, you can be a new man`s at the end of "Helpless" came out as
one twenty-second line and two short ones. With one, placements stop moving when the window
moves. No star goes *between* lines of a stream — consecutive lines from one voice really are
sung back to back, and a star there only lets them drift apart.

"Placements stop moving when the window moves" is also the test, not just the argument. A
stream gripping its own audio lands in the same place whatever padding it is given; one that
has drifted onto a look-alike is being held there by the window's edges. `MIN_RATE` catches a
stream smeared across its window, but not one that travelled somewhere else intact — two
repeated words fit a later chorus as neatly as they fit their own. So every stream is aligned
twice, over windows differing by `STABILITY_PAD_S`, and only lines agreeing to within
`STABILITY_TOL` are written. The rest are reported as dropped and left as they were.

Three regions currently qualify for repair:

- **"Non-Stop"** (core of 13). Its five finale lines were checked against a hand-built
  single-voice alignment and match it to within 0.01s.
- **"Helpless" 96–102**, caught by the gap rule. The women's three `In New York, you can be
  a new man`s were sitting at 241.7–244.3, past the end of the singing; they belong at
  230.8–240.1, under Eliza's `Helpless / Down for the count and I'm / Drownin' in 'em`.
- **"Ten Duel Commandments" 46–52**, caught by the trailing-hole rule. Two of the four lines
  survive the stability test: `Summon all the courage you require` ends at 100.53 rather than
  100.01, which is mid-word, and the company's `One, two, three, four` moves to 98.63–99.45,
  under Hamilton's line — the counterpoint that made the region oversubscribed in the first
  place. `Then count` and `Five, six, seven, eight, nine` move between windows and are left
  alone, so the region stays partly wrong.

  `Then count` since had to be repaired by hand — it is the one line on the album (of 3,436)
  timed wholly *inside* its predecessor's span, 100.03–100.27 against line 46's
  98.53–100.53. Nothing detects that: the region is not oversubscribed, so
  `check_alignment.py` is silent, and the line is short rather than long, so it is not
  leading slack either. It only surfaced because `aim no higher` extended to cover it and
  the clip got *shorter* — `build_viz_data.py` takes a window's end from its last line, so a
  nested line truncates the window to before its neighbour has finished. It is re-seated in
  the only gap available, 100.535 (end of 46) to 100.831 (start of the company's count), and
  carries `"manual": true`. No script reads that key; it marks the line as not the aligner's
  work. **Re-running `align.py` on this song reverts it** — check for the key afterwards.

### Leading slack

A separate and much smaller fault, repaired by `scripts/tighten_onsets.py`. Nothing is
displaced here — the line is in the right place and its end is right — it is only reaching
backwards. `align.py` gives a line the first frame that consumed any character of it, which
is correct wherever the singing runs continuously. Where the recording holds sound with no
lyric on it — laughter, a shriek, a vamp — the star token is meant to absorb it, but CTC
may spend the leading letter of the coming word there instead, holding an `a` across the
noise, and the line's start slides back to wherever the smear began. Eliza's `Angelica` in
"Take a Break" was timed from 186.28 when she does not sing it until 189.23; the seconds in
front are the sisters shrieking, and every clip cut from that window opened on them.

A line is suspect when it is both **long for its words** (under 4 chars/sec, over 2s) and
**near-zero confidence** — 30 lines album-wide, most of which turn out to be genuine held
notes. Each is re-aligned alone over its own span, with a star at each end so the alignment
can decline the audio rather than stretch across it, and the later start is kept if it moves
by at least a second. Only the start: a held vowel does not stop where its characters do,
so ends are not safe to trim the way fronts are.

The placement is then put a second time over a window starting halfway between the old start
and the proposed one, and believed only if it lands twice in the same place. The second
window has to stay **inside the line's own span**, which is why it halves the disputed
stretch rather than padding. Padding backwards crosses into the previous line and forwards
into the next, and this album repeats itself — `Angelica's arriving today` sits directly in
front of `Angelica`, a second `burn` behind Eliza's held one, `the first private orphanage`
behind `The orphanage` — so a single-line alignment given that audio happily matches the
neighbour's word instead. Both padded probes did exactly that before the test was changed.

The separation is clean rather than judged: the onsets that hold move by at most 0.20s under
that perturbation, the ones that wander by at least 0.53s, and nothing lands in between.
Five lines qualify album-wide, of 3,436:

| | was | now |
|---|---|---|
| "Alexander Hamilton" 67 `But just you wait` | 225.25 | 226.40 |
| "My Shot" 83 `Ay, yo, I'm just like my country` | 179.91 | 186.33 |
| "Dear Theodosia" 39 `Someday, someday` | 165.69 | 168.24 |
| "Take a Break" 82 `Angelica` | 186.28 | 189.23 |
| "Burn" 36 `Burn` | 155.93 | 157.88 |

Repaired lines carry `"tightened": <the start they moved from>`, which is both provenance
and the reason a second run leaves them alone. Nine further candidates fail the stability
test and are deliberately left as they were, including Eliza's held `Burn` at line 18 and
Lafayette's `Da-da-da-dat`.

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
