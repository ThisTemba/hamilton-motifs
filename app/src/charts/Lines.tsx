import { useEffect, useMemo, useRef, useState } from 'react'
import { useAudio } from '../audio'
import { motifLabel } from '../labels'
import { CONTROLS, byFirstAppearance, cueOf, useMeasure } from '../lib'
import type { MotifData } from '../types'

const SLOT = 26 // between two routes stacked at the same station; also the room a name has
const TOP = 16
const FOOT = 196 // song names, set vertically
const LEFT = 10
const RIGHT = 12
const TITLE_MAX = 26
const MIN_PLOT = 1000
/**
 * Forty columns in the width of a page of prose leaves the stations packed and
 * the route names stacked on each other, so the plate is let out of the text
 * column to the width of the window and the drawing fills whatever that gives.
 * It only scrolls when even the window is too narrow for MIN_PLOT.
 */
const PIPE = 5 // a route at rest
/**
 * Half-width of the capsule enclosing a song's stops. Wide enough that a good
 * margin of it shows either side of the stops it holds: the stops are drawn over
 * it and take the clicks that land on them, so what is left of the capsule is
 * the only part that can be clicked to take the song. Too narrow and the two
 * targets are the same target.
 */
const PILL = 13
const CORNER = 8 // how hard a route turns when it changes lane
const STAGGER = 0.22 // spread of the turn between two stations, route by route
const GAP = 10 // clearance a name keeps from a station or the plate's edge
const DWELL = 90 // ms the pointer must settle before a hover counts

/** What the map is about: one motif, or one song, or nothing. */
type Subject = { kind: 'motif'; name: string } | { kind: 'song'; at: number } | null
const LABEL_FONT = "700 12.5px 'Libre Caslon Text', Georgia, serif" // matches .line-label

/** A count the reader can nudge, set as a pair of pushbuttons. */
function Stepper({
  label,
  value,
  set,
  min,
  max,
}: {
  label: string
  value: number
  set: (n: number) => void
  min: number
  max: number
}) {
  return (
    <span className="stepper">
      <span className="stepper-label">{label}</span>
      <button type="button" className="step" disabled={value <= min}
              onClick={() => set(Math.max(min, value - 1))} aria-label={`${label}: fewer`}>
        −
      </button>
      <b>{value}</b>
      <button type="button" className="step" disabled={value >= max}
              onClick={() => set(Math.min(max, value + 1))} aria-label={`${label}: more`}>
        +
      </button>
    </span>
  )
}

/**
 * A colour per route, distinct however many routes there are.
 *
 * A fixed table of ten was fine while the map opened on ten motifs, and wrong
 * the moment the threshold let twenty-seven through: the eleventh route wore the
 * first one's colour and the legend stopped being a key. So the hues are
 * generated instead, stepping by the golden angle — the arrangement a sunflower
 * uses, and for the same reason. Consecutive routes land on opposite sides of
 * the wheel, and no two land on each other until there are far more of them than
 * this score has motifs.
 *
 * Saturation and lightness cycle underneath, so where two hues do come close the
 * pair still differs on a second channel. Both stay in a narrow muted band: these
 * have to read as inks on aged paper, not as a chart of pie slices.
 *
 * The cycle lengths are not arbitrary. A golden-angle sequence puts its closest
 * hues at Fibonacci offsets apart — 8, 13, 21, 34 — so a lightness cycle of four
 * and a saturation cycle of two are chosen to land those pairs on different
 * rungs. Measured over every route the thresholds can draw, the closest pair is
 * 7.3 in CIELAB where three hues of the wheel apart used to be 3.7, and where
 * the old fixed table of ten repeated outright from the twentieth route.
 *
 * Ten categorical colours is already past what colour-blind readers can
 * separate, and twenty-seven is well past it — which is why every route is also
 * named on the drawing, and named again at every stop the pointer touches.
 */
const ANGLE = 137.508 // the golden angle, in degrees
const LIGHT = [46, 28, 40, 34]
const SAT = [46, 39]
const ink = (i: number) =>
  `hsl(${(8 + i * ANGLE) % 360} ${SAT[i % SAT.length]}% ${LIGHT[i % LIGHT.length]}%)`

/**
 * Sketch III — the line map, laid out on the running order.
 *
 * Songs are stations on one horizontal axis, earliest at the left. Every motif
 * is a route drawn through the songs it is stated in, so a line leaving one
 * station and arriving at another says *these two songs share this material*.
 * Lines cross between stations, which is the figure: the score braiding itself
 * together as it goes.
 *
 * There is one row per motif and no two lines ever share one: they occupy the
 * same place only at the instant they cross. Where routes meet at a station they
 * are gathered into adjacent rows, so a song five motifs deep reads as one solid
 * block and a song with one reads as a halt.
 *
 * Which routes appear is the reach stepper's decision: the map opens on the
 * motifs stated in three songs or more, and `hidden` carries the rest.
 */
export default function Lines({
  data,
  onSelect,
  hidden,
  minSongs,
  onMinSongs,
}: {
  data: MotifData
  onSelect: (name: string, follow: boolean) => void
  hidden: ReadonlySet<string>
  /** The reach threshold — see App. */
  minSongs: number
  onMinSongs: (n: number) => void
}) {
  const audio = useAudio()
  const [ref, width] = useMeasure()
  const [hover, setHover] = useState<string | null>(null)
  // The station the pointer is on, which is all a stop has to say for itself.
  const [hoverStop, setHoverStop] = useState<number | null>(null)
  const [hoverStation, setHoverStation] = useState<number | null>(null)
  const [showEmpty, setShowEmpty] = useState(false)
  /**
   * What the map is about, and it stays about it. Playback used to be the only
   * thing that lit anything, so the moment a clip ended the map forgot where the
   * reader was and they had to find the route again to play the next stop. A
   * subject outlives the sound.
   *
   * It is one of two kinds. A motif asks where does this go; a song asks what
   * does this hold. They light different things, so which one is in force is
   * legible from the drawing itself.
   */
  const [subject, setSubject] = useState<Subject>(null)

  /**
   * Hover waits a moment before it counts.
   *
   * A sweep across the plate crosses a dozen five-pixel lines in half a second,
   * and without this each crossing repaints every route's opacity and then
   * undoes it — ten full repaints and a flicker. Requiring the pointer to settle
   * means a line merely passed over never registers at all, while a line the
   * reader actually stopped on registers almost at once. Letting go is immediate:
   * waiting to release a highlight is what feels broken.
   */
  const dwell = useRef(0)
  const wantHover = (set: () => void) => {
    window.clearTimeout(dwell.current)
    dwell.current = window.setTimeout(set, DWELL)
  }
  useEffect(() => () => window.clearTimeout(dwell.current), [])

  /**
   * Everything the pointer was pointing at, dropped at once.
   *
   * Each mark clears its own hover on the way out, but a pointer moving fast
   * enough — diagonally off the plate, say — can leave without the mark under it
   * ever seeing the exit, and the highlight sticks. So the drawing clears it
   * twice over: once when the pointer leaves the plate, and once on any move
   * that lands on bare paper rather than on a mark. Both are cheap, since
   * setting state it already holds costs React nothing.
   */
  const dropHover = () => {
    window.clearTimeout(dwell.current)
    setHover(null)
    setHoverStop(null)
    setHoverStation(null)
  }

  const pickMotif = (name: string) => setSubject({ kind: 'motif', name })
  const pickSong = (i: number) => setSubject({ kind: 'song', at: i })

  // Put the pointer down on bare paper, or press Escape, and the map has nothing
  // to say again — the same gesture that stops the sound.
  useEffect(() => {
    if (!subject) return
    const off = (e: Event) => {
      const el = e.target as Element | null
      if (!el?.closest?.(CONTROLS)) setSubject(null)
    }
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSubject(null)
    }
    window.addEventListener('pointerdown', off)
    window.addEventListener('keydown', key)
    return () => {
      window.removeEventListener('pointerdown', off)
      window.removeEventListener('keydown', key)
    }
  }, [subject])

  /**
   * Which motifs are in play is `hidden`, and nothing else: the reach stepper
   * rebuilds that set rather than filtering on top of it, so lowering it really
   * does bring motifs back.
   *
   * A song earns a column by having something to show — one of the drawn motifs
   * must call there — unless the reader asks for the rest, which is a real
   * question: the songs that quote nothing are a fact about the score, and on
   * the running order they are where the map goes quiet. They cost width, so
   * they are off by default.
   */
  const reach = Math.max(2, ...data.motifs.map((m) => m.appearanceCount))
  const pool = byFirstAppearance(data.motifs).filter((m) => !hidden.has(m.name))
  const songs = showEmpty
    ? data.songs
    : data.songs.filter((s) => pool.some((m) => m.appearances.some((a) => a.slug === s.slug)))
  const index = new Map(songs.map((s, i) => [s.slug, i]))
  const shown = pool.filter((m) => m.appearances.some((a) => index.has(a.slug)))
  const colourOf = new Map(shown.map((m, i) => [m.name, ink(i)]))

  /** Where each route stops, and the stretch of album it is alive across. */
  const stopsAt: Set<string>[] = songs.map(() => new Set())
  const span = new Map<string, [number, number]>()
  /**
   * How far into a song each route calls there — the second the drawn statement
   * starts, so a station's stops can be stacked in the order the song says them.
   * It is the primary's second, not the motif's first sound in that song: the
   * stop is the primary, and it is the primary the click plays.
   */
  const callAt: Map<string, number>[] = songs.map(() => new Map())
  for (const m of shown) {
    const at: number[] = []
    for (const a of m.appearances) {
      const i = index.get(a.slug)
      if (i !== undefined) {
        stopsAt[i].add(m.name)
        callAt[i].set(m.name, a.start)
        at.push(i)
      }
    }
    if (at.length) span.set(m.name, [Math.min(...at), Math.max(...at)])
  }

  /** When each motif is stated within each song, for ordering a junction. */
  const statedAt = new Map<string, number>()
  for (const m of shown)
    for (const a of m.appearances) {
      const i = index.get(a.slug)
      if (i !== undefined) statedAt.set(`${i}:${m.name}`, a.start)
    }

  /** The one motif in the one song currently sounding, if anything is. */
  let liveMotif: string | null = null
  let liveSong: number | null = null
  for (const m of shown)
    for (const a of m.appearances) {
      const i = index.get(a.slug)
      if (i !== undefined && audio.isCurrent(a.clip.file)) {
        liveMotif = m.name
        liveSong = i
      }
    }
  const live = liveMotif !== null && liveSong !== null

  /**
   * What the map is lit for: the subject if there is one, otherwise whatever the
   * pointer is over. Hovering is a preview of exactly the state a click would
   * fix, so it paints the same way — the difference is that it does not last,
   * and that the legend marks the subject and merely outlines a hover.
   *
   * While a subject is in force the pointer is ignored, or crossing the plate on
   * the way to something would repaint the view being read.
   */
  const focus: Subject = subject ?? (
    hoverStation !== null
      ? { kind: 'song', at: hoverStation }
      : hover
        ? { kind: 'motif', name: hover }
        : null
  )
  const onMotif = focus?.kind === 'motif' ? focus.name : null
  const onSong = focus?.kind === 'song' ? focus.at : null

  /**
   * Which songs the map names outright.
   *
   * With a motif in hand that is every station it calls at, all named at once —
   * the route's own itinerary, which is the thing the reader is holding it to
   * read. With a song in hand, or a clip sounding, it is that one. A stop under
   * the pointer names itself either way.
   *
   * Names are said in place, under the capsule. A card floating over the drawing
   * would cover the very lines being read.
   */
  const named = new Set<number>()
  if (onMotif) songs.forEach((_, i) => stopsAt[i].has(onMotif) && named.add(i))
  else if (onSong !== null) named.add(onSong)
  else if (live && liveSong !== null) named.add(liveSong)
  if (hoverStop !== null) named.add(hoverStop)

  /**
   * Lane assignment: one lane per motif, held for the whole album, and at every
   * song the routes stopping there sit in adjacent lanes.
   *
   * So the chart is a permutation of the routes that gets rewritten as it goes.
   * Nothing ever shares a lane — two lines are only ever in the same place at
   * the instant they cross — and a junction is a solid contiguous block of stops
   * rather than something the eye has to assemble.
   *
   * At each song the stopping routes are gathered into a contiguous block. The
   * block can sit at any height, so it goes wherever costs the least movement:
   * every position is tried and the one that displaces the other lines least
   * wins. The lines not stopping keep their relative order and slide past.
   *
   * Within the block the order is the song's own: top to bottom is the order the
   * song states the motifs. That is worth paying bends for — a junction read
   * downwards is then the song's running order, so the block says not only which
   * motifs meet here but in what sequence, which is otherwise nowhere on the map.
   */
  const lanes = Math.max(1, shown.length)

  /**
   * Gathering from one starting order. Walks the songs left to right; at each
   * one the stopping routes are pulled into a contiguous block, sorted into the
   * order the song states them, tried at every height, and settled where it
   * costs least. Cost counts the bends a reader can actually see first — a route
   * moved outside its own span is drawn nowhere and so is free — and total
   * distance only to break ties.
   *
   * Only the block's placement is the search's to choose now; its internal order
   * is the song's. Ties inside it — two statements timed the same second — fall
   * back to the incumbent order, since the sort is stable.
   */
  const gather = (seed: string[]) => {
    const order = [...seed]
    const out: Map<string, number>[] = []
    for (let i = 0; i < songs.length; i++) {
      const calls = order
        .filter((n) => stopsAt[i].has(n))
        .sort((a, b) => (callAt[i].get(a) ?? 0) - (callAt[i].get(b) ?? 0))
      if (calls.length > 1) {
        const rest = order.filter((n) => !stopsAt[i].has(n))
        const was = new Map(order.map((n, at) => [n, at]))
        let best: string[] | null = null
        let leastBends = Infinity
        let leastMoved = Infinity
        for (let b = 0; b <= rest.length; b++) {
          const cand = [...rest.slice(0, b), ...calls, ...rest.slice(b)]
          let bends = 0
          let moved = 0
          for (let at = 0; at < cand.length; at++) {
            const n = cand[at]
            const from = was.get(n) ?? at
            if (at === from) continue
            moved += Math.abs(at - from)
            const sp = span.get(n)
            if (sp && i > 0 && sp[0] <= i - 1 && i <= sp[1]) bends++
          }
          if (bends < leastBends || (bends === leastBends && moved < leastMoved)) {
            leastBends = bends
            leastMoved = moved
            best = cand
          }
        }
        if (best) order.splice(0, order.length, ...best)
      }
      out.push(new Map(order.map((n, at) => [n, at])))
    }
    let bends = 0
    for (const m of shown) {
      const sp = span.get(m.name)
      if (!sp) continue
      for (let i = sp[0]; i < sp[1]; i++)
        if (out[i].get(m.name) !== out[i + 1].get(m.name)) bends++
    }
    return { slots: out, bends }
  }

  /**
   * Which order to start from, which turns out to matter far more than anything
   * gathering does afterwards. Two routes that keep meeting want to begin as
   * neighbours; start them apart and every junction drags one across the other.
   * Starting from the running order costs 36 bends on this data. Hill-climbing
   * on adjacent swaps, from a spread of starting orders, finds 16.
   *
   * The search is deterministic — a fixed Lehmer generator, not Math.random —
   * so the same map is drawn every time, and memoised on the set of routes and
   * songs, so hovering and playback never pay for it.
   */
  const layoutKey = `${shown.map((m) => m.name).join('|')}::${songs.map((s) => s.slug).join('|')}`
  // eslint-disable-next-line react-hooks/exhaustive-deps -- layoutKey names every input
  const { slots } = useMemo(() => {
    const climb = (seed: string[]) => {
      let order = seed
      let best = gather(order)
      for (let pass = 0; pass < 6; pass++) {
        let better = false
        for (let i = 0; i + 1 < order.length; i++) {
          const cand = [...order]
          cand[i] = order[i + 1]
          cand[i + 1] = order[i]
          const got = gather(cand)
          if (got.bends < best.bends) {
            best = got
            order = cand
            better = true
          }
        }
        if (!better) break
      }
      return best
    }

    const start = shown.map((m) => m.name)
    let best = climb(start)
    // Searching costs O(songs x routes squared) a go, so a crowded map gets
    // fewer attempts: the point is a legible ten-line map, not an optimal
    // forty-five-line one.
    const tries = start.length <= 12 ? 80 : start.length <= 20 ? 20 : start.length <= 30 ? 8 : 3
    let x = 12345
    const next = () => (x = (x * 48271) % 2147483647)
    for (let t = 0; t < tries && best.bends > 0; t++) {
      const seed = [...start]
      for (let i = seed.length - 1; i > 0; i--) {
        const j = next() % (i + 1)
        const swap = seed[i]
        seed[i] = seed[j]
        seed[j] = swap
      }
      const got = climb(seed)
      if (got.bends < best.bends) best = got
    }
    return best
  }, [layoutKey])


  const plotW = Math.max(width, MIN_PLOT)
  const cell = (plotW - LEFT - RIGHT) / songs.length
  const x = (i: number) => LEFT + (i + 0.5) * cell
  const bandH = lanes * SLOT
  const y = (slot: number) => TOP + slot * SLOT + SLOT / 2

  const footTop = TOP + bandH + 10
  // The foot is measured from the axis, not from the top, or the act names fall
  // off the bottom of the plate.
  const height = footTop + FOOT
  const actTwo = songs.findIndex((s) => s.act === 2)
  // What the line map draws heavy. Nothing is heavy when the map has no subject
  // and the pointer is away; the page's own selection does not count, or the map
  // would open already arguing for a motif nobody picked.
  const followed = onMotif


  const routes = shown.map((m, r) => {
    const stops = m.appearances
      .map((a) => ({ a, i: index.get(a.slug) }))
      .filter((s): s is { a: (typeof m.appearances)[number]; i: number } => s.i !== undefined)
      .sort((p, q) => p.i - q.i)
    // The line is drawn across every column it is alive in, not stop to stop —
    // that is where the lane changes happen, and where it steps around another
    // route's station.
    const s = span.get(m.name)
    const track: [number, number][] = []
    if (s)
      for (let i = s[0]; i <= s[1]; i++) {
        const slot = slots[i].get(m.name)
        if (slot !== undefined) track.push([x(i), y(slot)])
      }
    // Each route turns at its own point between two stations, so lane changes
    // over the same stretch never stack into one vertical.
    const at = 0.5 + (r / Math.max(1, shown.length - 1) - 0.5) * STAGGER * 2

    /**
     * Where to write the route's name: at its first stop, always.
     *
     * The name answers one question — where does this motif enter the show — so
     * it belongs beside the answer and nowhere else. An earlier version hunted
     * for the first stretch of line flat and empty enough to letter in, which
     * put some names a long way right of the thing they name for no reason the
     * reader could see.
     *
     * It runs rightward from the stop. The only exception is a route whose first
     * stop is so near the right edge that the name would fall off the plate, and
     * then it runs leftward from the same stop — still at the start.
     */
    let mark: { x: number; y: number; anchor: 'middle' | 'start' | 'end' } | null = null
    if (stops.length) {
      const first = stops[0].i
      const lane = y(slots[first].get(m.name) ?? 0)
      const room = plotW - RIGHT - x(first) - GAP
      mark =
        room >= textWidth(motifLabel(m.name))
          ? { x: x(first) + GAP, y: lane, anchor: 'start' }
          : { x: x(first) - GAP, y: lane, anchor: 'end' }
    }

    return { m, stops, track, at, mark, colour: colourOf.get(m.name) as string }
  })

  // Pipes and stops are drawn in two separate passes so the interchange capsules
  // can sit between them; both passes need the followed route drawn last.
  const byFollowed = [...routes].sort(
    (a, b) => Number(a.m.name === followed) - Number(b.m.name === followed),
  )

  /**
   * What is sounding, and what that lights up.
   *
   * Playing a clip lights one route and the stations along it — the line at full
   * strength end to end, and a capsule at full strength at every song it calls
   * at, the sounding one included. Everything else goes to the background: the
   * other routes, and the stations this route never reaches.
   *
   * There is no middle tier. A half-lit capsule for the other motifs meeting at
   * the sounding song said "these are related too", which is true of most of the
   * map and so tells the reader nothing; two states say the one thing worth
   * saying, which is where this motif goes.
   *
   * Playback outranks the pointer. Something sounding is the reader's own doing
   * and it moves on its own; letting a cursor resting anywhere on the plate
   * repaint it would make the map flicker between two stories at once.
   */
  const FAINT = 0.15

  /** A route is lit if it is the subject, or if it calls at the subject song. */
  const routeAlpha = (name: string) => {
    if (onMotif) return name === onMotif ? 1 : FAINT
    if (onSong !== null) return stopsAt[onSong].has(name) ? 1 : FAINT
    return 1
  }

  /**
   * A station is lit where the subject motif calls, or if it is itself the
   * subject. Capsule and foot name take this together: a lit capsule under a
   * faded name would read as a fault rather than as a distinction.
   *
   * A subject song lights only its own capsule, not the stations of every route
   * that calls there. Lighting those would light most of the map, which answers
   * nothing — the capsule is the question and the lit lines are the answer.
   */
  const stationAlpha = (i: number) => {
    if (onMotif) return stopsAt[i].has(onMotif) ? 1 : FAINT
    if (onSong !== null) return i === onSong ? 1 : FAINT
    return 1
  }

  /**
   * A stop follows its own route, except at the sounding station, where the
   * whole junction stays legible so the reader can see what else that song is
   * holding.
   */
  const stopAlpha = (name: string, i: number) =>
    live && i === liveSong ? 1 : routeAlpha(name)

  const controls = (
    <div className="grid-bar">
      <span className="pick-count">
        {shown.length} motifs · {songs.length} songs
      </span>
      <Stepper label="Min songs per motif" value={minSongs} set={onMinSongs} min={2} max={reach} />
      <label className="toggle">
        <input type="checkbox" checked={showEmpty}
               onChange={(e) => setShowEmpty(e.target.checked)} />
        Songs with no motifs
      </label>
      {subject && (
        <button type="button" className="step" onClick={() => setSubject(null)}>
          Clear {subject.kind === 'motif' ? motifLabel(subject.name) : songs[subject.at]?.title}
        </button>
      )}
    </div>
  )

  // Filtered down to nothing: say so rather than drawing an empty plate.
  if (!shown.length || !songs.length)
    return (
      <>
        {controls}
        <p className="motif-note">Nothing passes both filters. Ease one of them.</p>
      </>
    )

  return (
    <>
      {controls}
      <div className="plot" ref={ref}>
        <svg width={plotW} height={height} role="img"
             onPointerLeave={dropHover}
             onPointerMove={(e) => {
               if (!(e.target as Element).closest?.('.mark')) dropHover()
             }}
             aria-label="Songs as stations along the running order, each motif a coloured route through the songs it is stated in">

          {/* Stations the routes never call at still happened; they read as gaps. */}
          {songs.map((s, i) => (
            <line key={`t${s.slug}`} x1={x(i)} x2={x(i)}
                  y1={stopsAt[i].size ? TOP - 6 : TOP + bandH / 2 - 3}
                  y2={stopsAt[i].size ? TOP + bandH + 6 : TOP + bandH / 2 + 3}
                  stroke="var(--rule)" strokeWidth={stopsAt[i].size ? 0.7 : 1}
                  opacity={stopsAt[i].size ? 0.5 : 0.7} />
          ))}

          {actTwo > 0 && (
            <line x1={x(actTwo) - cell / 2} x2={x(actTwo) - cell / 2}
                  y1={TOP - 12} y2={footTop + FOOT - 14}
                  stroke="var(--ink-3)" strokeWidth={1} />
          )}

          {/* Routes, the followed one last so it rides over the braid. */}
          {byFollowed.map(({ m, track, at, colour }) => {
            const on = m.name === followed
            const d = pipe(track, at)
            return (
              <g key={m.name} className="mark route-layer"
                 onPointerEnter={() => wantHover(() => setHover(m.name))}
                 onPointerLeave={dropHover}
                 onClick={() => {
                   pickMotif(m.name)
                   onSelect(m.name, false)
                 }}
                 opacity={routeAlpha(m.name)}>
                {/* A hairline of paper under each pipe, so a crossing reads as
                    one route passing over another rather than as a junction. */}
                <path d={d} fill="none" stroke="var(--paper-2)"
                      strokeWidth={(on ? PIPE + 2 : PIPE) + 3}
                      strokeLinecap="round" strokeLinejoin="round" />
                <path d={d} fill="none" stroke={colour}
                      strokeWidth={on ? PIPE + 2 : PIPE}
                      strokeLinecap="round" strokeLinejoin="round" />
              </g>
            )
          })}

          {/* The interchange: because the stops at a song are always adjacent,
              one capsule can enclose the whole junction, the way a transit map
              rings the platforms that count as one station. It sits over the
              pipes and under the stops. */}
          {songs.map((s, i) => {
            const here = [...stopsAt[i]]
            if (!here.length) return null
            const ys = here.map((n) => y(slots[i].get(n) ?? 0))
            const top = Math.min(...ys)
            const bottom = Math.max(...ys)
            const chosen = subject?.kind === 'song' && subject.at === i
            return (
              <g key={`p${s.slug}`} className="mark"
                 onPointerEnter={() => wantHover(() => setHoverStation(i))}
                 onPointerLeave={dropHover}
                 onClick={() => pickSong(i)}
                 opacity={stationAlpha(i)}>
                <rect x={x(i) - PILL} y={top - PILL}
                      width={PILL * 2} height={bottom - top + PILL * 2}
                      rx={PILL} fill="var(--paper-3)"
                      stroke={chosen ? 'var(--ink)' : 'var(--rule)'}
                      strokeWidth={chosen ? 1.8 : 0.8} />
                <title>{`Everything ${s.title} holds`}</title>
              </g>
            )
          })}

          {/* Stops, hollow until they sound; and the route's name lettered
              along it wherever it runs flat and calls nowhere. */}
          {byFollowed.map(({ m, stops, mark, colour }) => {
            const on = m.name === followed
            const name = motifLabel(m.name)
            // Opacity is set per mark rather than on the group: a stop at the
            // sounding station stays lit even where its own route has gone to
            // the background, and a group opacity could only dim it.
            return (
              <g key={`n${m.name}`} className="route-layer"
                 onPointerEnter={() => wantHover(() => setHover(m.name))}
                 onPointerLeave={dropHover}>
                {mark && (
                  <text className="line-label mark" x={mark.x} y={mark.y - 9} fill={colour}
                        textAnchor={mark.anchor} opacity={routeAlpha(m.name)}
                        onClick={() => {
                          pickMotif(m.name)
                          onSelect(m.name, false)
                        }}>
                    {name}
                  </text>
                )}
                {stops.map(({ a, i }) => {
                  const sounding = audio.isCurrent(a.clip.file)
                  const under = hoverStop === i && hover === m.name
                  return (
                    <g key={a.slug} className="mark"
                       opacity={stopAlpha(m.name, i)}
                       onPointerEnter={() =>
                         wantHover(() => {
                           setHover(m.name)
                           setHoverStop(i)
                         })
                       }
                       onPointerLeave={() => setHoverStop(null)}
                       onClick={() => {
                         pickMotif(m.name)
                         onSelect(m.name, false)
                         audio.play([cueOf(m.name, a)])
                       }}>
                      <circle cx={x(i)} cy={y(slots[i].get(m.name) ?? 0)}
                              r={(sounding ? 7.4 : on ? 6.6 : 5.8) + (under ? 1.4 : 0)}
                              fill={sounding ? colour : 'var(--paper-3)'}
                              stroke={colour}
                              strokeWidth={(sounding || on ? 2.6 : 2.2) + (under ? 0.5 : 0)} />
                      <title>{`Play ${motifLabel(m.name)} in ${a.title}`}</title>
                    </g>
                  )
                })}
              </g>
            )
          })}

          {/* The sounding song names itself, under its own capsule — or over it
              where the capsule reaches too near the foot. Last of everything, so
              it is never buried under a stop belonging to some other route. */}
          {[...named].map((i) => {
            const here = [...stopsAt[i]]
            if (!here.length) return null
            const ys = here.map((n) => y(slots[i].get(n) ?? 0))
            const top = Math.min(...ys)
            const bottom = Math.max(...ys)
            const under = bottom + PILL + 16 < footTop - 4
            return (
              <text key={`n${i}`} className="station-name" x={x(i)}
                    y={under ? bottom + PILL + 16 : top - PILL - 8}
                    opacity={stationAlpha(i)}>
                {songs[i].title}
              </text>
            )
          })}

          <line className="axis-line" x1={LEFT} x2={plotW - RIGHT} y1={footTop} y2={footTop} />

          {songs.map((s, i) => (
            <text key={`l${s.slug}`}
                  className={`song-label place${stopsAt[i].size ? ' station mark' : ''}`}
                  transform={`rotate(-90 ${x(i)} ${footTop + 8})`}
                  x={x(i)} y={footTop + 8} opacity={stationAlpha(i)}
                  onPointerEnter={
                    stopsAt[i].size ? () => wantHover(() => setHoverStation(i)) : undefined
                  }
                  onPointerLeave={stopsAt[i].size ? dropHover : undefined}
                  onClick={stopsAt[i].size ? () => pickSong(i) : undefined}>
              {s.title.length > TITLE_MAX ? `${s.title.slice(0, TITLE_MAX - 1)}…` : s.title}
              <title>
                {`${s.track}. ${s.title} — ${stopsAt[i].size} of the drawn motifs`}
              </title>
            </text>
          ))}

          <text className="tick-label" x={LEFT + 2} y={footTop + FOOT - 6}>ACT I</text>
          {actTwo > 0 && (
            <text className="tick-label" x={x(actTwo) - cell / 2 + 6} y={footTop + FOOT - 6}>
              ACT II
            </text>
          )}
        </svg>
      </div>
    </>
  )
}

/**
 * A route as pipework: it runs level out of a station, turns square, changes
 * lane, and turns square again into the next. Corners are eased, not mitred.
 *
 * The turn happens at a different point between stations for each route —
 * `at`, spread across the middle third — so that two routes changing lane over
 * the same stretch don't lay their vertical runs on top of each other. That is
 * the whole trick keeping a crossing legible: only one line is ever vertical at
 * any given x.
 */
function pipe(pts: [number, number][], at: number): string {
  if (!pts.length) return ''
  if (pts.length === 1) return `M ${pts[0][0]} ${pts[0][1]}`
  const path: [number, number][] = [pts[0]]
  for (let i = 1; i < pts.length; i++) {
    const [px, py] = pts[i - 1]
    const [cx, cy] = pts[i]
    if (py !== cy) {
      const turn = px + (cx - px) * at
      path.push([turn, py], [turn, cy])
    }
    path.push([cx, cy])
  }
  return roundedPath(path, CORNER)
}

/** A polyline with its corners eased off. Zero-length segments are dropped. */
function roundedPath(raw: [number, number][], r: number): string {
  const pts = raw.filter((p, i) => i === 0 || p[0] !== raw[i - 1][0] || p[1] !== raw[i - 1][1])
  if (pts.length < 2) return ''
  let d = `M ${pts[0][0]} ${pts[0][1]}`
  for (let i = 1; i < pts.length - 1; i++) {
    const [px, py] = pts[i - 1]
    const [cx, cy] = pts[i]
    const [nx, ny] = pts[i + 1]
    const a = toward(cx, cy, px, py, Math.min(r, Math.hypot(cx - px, cy - py) / 2))
    const b = toward(cx, cy, nx, ny, Math.min(r, Math.hypot(nx - cx, ny - cy) / 2))
    d += ` L ${a[0]} ${a[1]} Q ${cx} ${cy} ${b[0]} ${b[1]}`
  }
  const end = pts[pts.length - 1]
  return `${d} L ${end[0]} ${end[1]}`
}

/**
 * How wide a route's name actually sets, in the face the chart uses.
 *
 * Measured rather than reckoned from the character count: an estimate is what
 * abbreviated names that had room to spare. Answers are cached, and the canvas
 * is made once. If the web face has not loaded yet the fallback is measured
 * instead, which is near enough to place a label by.
 */
const widths = new Map<string, number>()
let scratch: CanvasRenderingContext2D | null | undefined
function textWidth(text: string): number {
  const had = widths.get(text)
  if (had !== undefined) return had
  if (scratch === undefined) {
    scratch = document.createElement('canvas').getContext('2d')
    if (scratch) scratch.font = LABEL_FONT
  }
  const w = scratch ? scratch.measureText(text).width : text.length * 6.6
  widths.set(text, w)
  return w
}

/** `dist` px from (x,y) along the way to (tx,ty). */
function toward(x: number, y: number, tx: number, ty: number, dist: number): [number, number] {
  const len = Math.hypot(tx - x, ty - y) || 1
  return [x + ((tx - x) / len) * dist, y + ((ty - y) / len) * dist]
}
