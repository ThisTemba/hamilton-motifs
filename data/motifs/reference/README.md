# Reference motifs — frozen

Everything in this directory is **background reading**. It shaped the motif
catalogue and is kept for provenance, but nothing here reaches the web page and
nothing here is maintained.

The maintained file is `../catalogue.json`. It is the only motif file the site
reads (via `scripts/build_viz_data.py`), the only one that is hand-edited, and it
is expected to grow well past everything collected here.

| File | What it is |
|---|---|
| `pudding-hamilton.json` | The Pudding's 36 motifs / 167 timestamped regions. The catalogue was seeded from this. MIT. |
| `visualhamilton.json` | *Hamilton, Visualized* slide captions, scraped. Song-level, no timestamps. |
| `visualhamilton-slides/` | The 62 slide PNGs those captions describe. The diagrams hold edges the captions never state. |
| `manual.json` | The by-theme slide diagrams, transcribed by eye — the image half of the same source. |
| `merged.json` | `manual` + `visualhamilton` reconciled into one song-level catalogue with per-link provenance. |

## Why they are frozen

Two of these are scrape artifacts. `scripts/reference/fetch_pudding_motifs.py`
targets a deployed build chunk and **will break on The Pudding's next deploy**;
the committed JSON is the durable copy. Re-running any of these scripts
overwrites the file it owns, which is exactly why the catalogue is a separate
file — a re-scrape must never be able to take hand-entered motifs with it.

If you want something from here in the catalogue, copy it across by hand. That
is the intended direction of travel, and the only one.

Licences differ and matter at publication time: The Pudding is MIT (attribute);
*Hamilton, Visualized* states no licence, so the derived motif→song mapping is
factual and usable but the caption prose should not be republished without
asking. See the *Motifs* section of `../../README.md` for the full account of
what each source is worth and where each is thin.
