import { useEffect } from 'react'
import { useAudio } from '../audio'
import Cast from './Cast'
import { motifLabel } from '../labels'
import { actLabel, byFirstAppearance, clock, cueOf, extrasNote, pad2, useMeasure } from '../lib'
import type { Appearance, Motif, MotifData } from '../types'

/**
 * Sketch II — the thread pulled out of the spine, statement by statement.
 *
 * The words in red are the motif: what this statement shares with the motif's
 * first. Everything the new song wraps around them stays in ink and steps back
 * half a shade, so what changed on the way back is exactly the part your eye
 * does not snag on. A `melody` motif came back as a tune under different words,
 * so there is nothing shared to mark and its lyrics stay plain — that nothing
 * lights up is the point.
 */
export default function Diffs({
  data,
  selected,
  onSelect,
}: {
  data: MotifData
  selected: string
  onSelect: (name: string, follow: boolean) => void
}) {
  const audio = useAudio()
  // Every motif the spine above shows, in the same order, so the two sections
  // are the same list read two ways.
  const candidates = byFirstAppearance(data.motifs)
  const motif = candidates.find((m) => m.name === selected) ?? candidates[0]
  const label = motifLabel(motif.name)
  const allCues = motif.appearances.map((a) => cueOf(motif.name, a))
  const runningAll = audio.queue.length === allCues.length && audio.queue[0]?.motif === label

  const at = candidates.findIndex((m) => m.name === motif.name)
  const step = (by: number) => {
    const next = candidates[(at + by + candidates.length) % candidates.length]
    onSelect(next.name, false)
  }

  // Reading straight through is arrow keys, not forty-six clicks. The handler
  // stands down while a form control has focus so it never fights the select.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return
      const t = e.target as HTMLElement | null
      if (t && ['SELECT', 'INPUT', 'TEXTAREA'].includes(t.tagName)) return
      step(e.key === 'ArrowLeft' ? -1 : 1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  return (
    <>
      <div className="picker">
        <button className="step" onClick={() => step(-1)} aria-label="Previous motif">◀</button>

        <label className="pick">
          <span className="sr-only">Motif</span>
          <select value={motif.name} onChange={(e) => onSelect(e.target.value, false)}>
            {candidates.map((m) => (
              <option key={m.name} value={m.name}>
                {motifLabel(m.name)} — {m.appearanceCount}{' '}
                {m.appearanceCount === 1 ? 'song' : 'songs'}
              </option>
            ))}
          </select>
        </label>

        <button className="step" onClick={() => step(1)} aria-label="Next motif">▶</button>

        <span className="pick-count">
          {at + 1} of {candidates.length} · {kindLabel(motif.kind)}
        </span>

        <button className="play-all" onClick={() => (runningAll ? audio.stop() : audio.play(allCues))}>
          {runningAll ? '■ Stop' : `▶ Play all ${motif.appearanceCount} in order`}
        </button>
      </div>

      <ThreadStrip data={data} motif={motif} />

      {motif.note && <p className="motif-note">{motif.note}</p>}

      <div className="diff-list">
        {motif.appearances.map((a, i) => (
          <Row key={a.slug} motif={motif.name} a={a} first={i === 0}
               plain={motif.kind === 'melody'} />
        ))}
      </div>
    </>
  )
}

function kindLabel(kind: Motif['kind']): string {
  return { both: 'words & music', lyric: 'words alone', melody: 'melody only' }[kind]
}

/**
 * The selected thread on its own, at album scale: the same axis as the spine
 * above, holding just this motif's stitches. It keeps hold of *when* while the
 * panels below spread the statements out to reading size.
 */
function ThreadStrip({ data, motif }: { data: MotifData; motif: Motif }) {
  const audio = useAudio()
  const [ref, width] = useMeasure()
  const W = Math.max(width, 320)
  const PAD = 4
  const Y = 20
  const x = (t: number) => PAD + (t / data.albumSeconds) * (W - 2 * PAD)
  const first = motif.appearances[0]
  const last = motif.appearances[motif.appearances.length - 1]
  const actTwoStart = data.songs.find((s) => s.act === 2)?.albumStart

  return (
    <div className="thread-strip" ref={ref}>
      <svg width={W} height={44}
           aria-label={`Where “${motifLabel(motif.name)}” lands across the album`}>
        <line x1={PAD} x2={W - PAD} y1={Y} y2={Y} stroke="var(--rule)" />
        {data.songs.slice(1).map((s) => (
          <line key={s.slug} x1={x(s.albumStart)} x2={x(s.albumStart)}
                y1={Y - 2.5} y2={Y + 2.5} stroke="var(--rule-soft)" />
        ))}
        {actTwoStart !== undefined && (
          <>
            <line x1={x(actTwoStart)} x2={x(actTwoStart)} y1={Y - 7} y2={Y + 7}
                  stroke="var(--ink-3)" />
            <text className="tick-label" x={x(actTwoStart) + 5} y={Y + 16}>ACT II</text>
          </>
        )}
        <text className="tick-label" x={PAD} y={Y + 16}>ACT I</text>

        {motif.appearanceCount > 1 && (
          <line x1={x(first.albumStart)} x2={x(last.albumStart)} y1={Y} y2={Y}
                stroke="var(--thread)" strokeWidth={1} opacity={0.8} />
        )}
        {motif.appearances.map((a) => {
          const sx = x(a.albumStart)
          const sounding = audio.isCurrent(a.clip.file)
          return (
            <g key={a.slug} className="mark"
               onClick={() => audio.play([cueOf(motif.name, a)])}>
              <line x1={sx - 2.2} y1={Y + 5.5} x2={sx + 2.2} y2={Y - 5.5}
                    stroke="var(--thread)" strokeWidth={sounding ? 3 : 2}
                    strokeLinecap="round" />
              <rect x={sx - 6} y={Y - 11} width={12} height={22} fill="transparent">
                <title>{`Play ${motifLabel(motif.name)} in ${a.title}`}</title>
              </rect>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

function Row({
  motif,
  a,
  first,
  plain,
}: {
  motif: string
  a: Appearance
  first: boolean
  plain: boolean
}) {
  const audio = useAudio()
  const sounding = audio.isCurrent(a.clip.file)
  const more = extrasNote(a)

  // The line under the needle is the last one to have started — it holds until
  // the next one begins rather than ending with its own last word, so the mark
  // doesn't blink out in the breath between lines. Before the first line has
  // started (the cue's lead-in) it waits on that first line.
  const liveIndex = sounding
    ? Math.max(0, a.lines.findLastIndex((l) => audio.time >= l.start))
    : -1

  return (
    <article className={`diff-row${sounding ? ' sounding' : ''}`}>
      <div className="diff-meta">
        <span className="t">
          {a.title}
          {first && <em className="first-tag">first statement</em>}
        </span>
        <button className="play" onClick={() => (sounding ? audio.stop() : audio.play([cueOf(motif, a)]))}
                aria-label={sounding
                  ? `Stop ${motifLabel(motif)} in ${a.title}`
                  : `Play ${motifLabel(motif)} in ${a.title}`}>
          {sounding ? '■ Stop' : '▶ Play'}
        </button>
        <span className="m">
          {pad2(a.track)} · {actLabel(a.act)} · at {clock(a.start)}
          {more && <><br />{more}</>}
        </span>
      </div>
      <p className={`diff-text${plain ? ' plain' : ''}`}>
        {a.lines.map((l, j) => {
          const live = j === liveIndex
          // Name the singer only when it changes, the way a libretto does.
          const took = j === 0 || a.lines[j - 1].speaker !== l.speaker
          return (
            <span key={j} className={`diff-line${live ? ' live' : ''}`}>
              <i className="who">{took ? l.speaker : ''}</i>
              <span className="say">
                {l.parts.map((p, k) =>
                  p.op === 'motif'
                    ? <mark key={k} className="quoted">{p.t}</mark>
                    : <span key={k}>{p.t}</span>,
                )}
              </span>
            </span>
          )
        })}
      </p>
      <Cast cast={a.cast} singing={a.lines[liveIndex]?.cast ?? []} idle={!sounding} />
    </article>
  )
}
