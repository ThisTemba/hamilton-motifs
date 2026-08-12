/** Shape of data/motifs.json, written by scripts/build_viz_data.py. */

export interface Song {
  track: number
  act: 1 | 2
  title: string
  slug: string
  duration: number
  /** Seconds from the top of the recording — the axis every chart shares. */
  albumStart: number
}

/** A run of lyric either belongs to the recurring phrase, or wraps around it. */
export type DiffOp = 'motif' | 'variant'

export interface LinePart {
  /** Verbatim lyric, capitalisation and punctuation intact. */
  t: string
  op: DiffOp
}

export interface Line {
  /** Genius's speaker header for this line, verbatim. */
  speaker: string
  text: string
  start: number
  end: number
  /** The line split into marked runs; concatenating `t` rebuilds `text`. */
  parts: LinePart[]
  /** Canonical characters credited with this line by its Genius header. */
  cast: string[]
}

/** A stretch of one track, also placed on the album axis. */
export interface Window {
  start: number
  end: number
  albumStart: number
  albumEnd: number
}

/**
 * One motif in one song. The window on the appearance itself is the
 * catalogue's `primary` — the statement every view draws and plays. `extras`
 * are the other times the motif sounds in the same song: they carry timings so
 * the page can say "1 of 4 here" honestly, but no lyrics, and nothing draws
 * them.
 */
/** The build-time cut this appearance plays from. */
export interface Clip {
  /** Path under public/, e.g. "clips/my-shot--my-shot.mp3". */
  file: string
  /** Where the cut starts in the song — lyric timings are rebased off it. */
  offset: number
  duration: number
}

export interface Appearance extends Window {
  slug: string
  track: number
  title: string
  act: 1 | 2
  clip: Clip
  occurrenceCount: number
  extras: Window[]
  /** Genius's own speaker headers for this window, verbatim, in order. */
  speakers: string[]
  /** Those headers mapped onto canonical character names. Unordered. */
  cast: string[]
  lines: Line[]
}

export interface Motif {
  name: string
  /**
   * `both` recurs as words and tune together; `lyric` as words alone; `melody`
   * as a tune under different words, so its lyrics carry no highlighting and
   * the page must not present them as a diff.
   */
  kind: 'lyric' | 'melody' | 'both'
  note: string | null
  source: string | null
  firstAlbumStart: number
  appearanceCount: number
  occurrenceCount: number
  appearances: Appearance[]
}

export interface Counts {
  motifs: number
  appearances: number
  occurrences: number
  songs: number
  lines: number
}

export interface MotifData {
  albumSeconds: number
  songs: Song[]
  motifs: Motif[]
  counts: Counts
}
