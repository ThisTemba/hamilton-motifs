import { useAudio } from '../audio'
import { motifLabel } from '../labels'
import { AppearanceTip, byFirstAppearance, cueOf, useMeasure } from '../lib'
import type { TipApi } from '../lib'
import type { MotifData } from '../types'

const GUTTER = 232 // motif names — widest label measures 207px at 13.5px
const ROW = 16
const FOOT = 194 // song names, set vertically
const TITLE_MAX = 26
const MIN_CELL = 20
const NODE = 3.4
const TOP = 7 // the first row's ascenders need somewhere to go

/**
 * Sketch I — every motif against every song.
 *
 * A statement lasts about ten seconds inside a two-and-a-half-hour recording,
 * so drawing it to scale draws a hairline: at that ratio these are instants,
 * not spans. They are therefore nodes, and the axis they sit on is the running
 * order rather than the clock — one column per song, named, including the eight
 * songs that quote nothing.
 *
 * Every node is the same size. How often a motif repeats inside one song is a
 * detail of that song, not a comparison across the grid, so it lives in the
 * tooltip ("1 of 8 in this song") rather than in the mark.
 */
export default function MotifMatrix({
  data,
  tip,
  hot,
  setHot,
}: {
  data: MotifData
  tip: TipApi
  hot: string | null
  setHot: (m: string | null) => void
}) {
  const audio = useAudio()
  const [ref, width] = useMeasure()

  const rows = byFirstAppearance(data.motifs)
  const songs = data.songs
  const cell = Math.max((width - GUTTER) / songs.length, MIN_CELL)
  const plotWidth = GUTTER + cell * songs.length
  const height = rows.length * ROW

  const cx = (slug: string) => GUTTER + (songs.findIndex((s) => s.slug === slug) + 0.5) * cell
  const cy = (r: number) => r * ROW + ROW / 2

  const actTwo = songs.findIndex((s) => s.act === 2)

  return (
    <div className="plot" ref={ref}>
      <svg width={plotWidth} height={TOP + height + FOOT} role="img"
           aria-label="Every motif against every song, in running order">
        <g transform={`translate(0, ${TOP})`}>
        {songs.map((s, i) => (
          <rect key={s.slug} x={GUTTER + i * cell} y={0} width={cell} height={height}
                fill={i % 2 ? 'var(--rule-soft)' : 'transparent'} opacity={0.4} />
        ))}

        {actTwo > 0 && (
          <line x1={GUTTER + actTwo * cell} x2={GUTTER + actTwo * cell}
                y1={-4} y2={height + FOOT - 8} stroke="var(--ink-3)" strokeWidth={1} />
        )}

        {rows.map((m, r) => {
          const on = hot === m.name
          return (
            <g key={m.name}
               onPointerEnter={() => setHot(m.name)}
               onPointerLeave={() => setHot(null)}>
              <rect x={0} y={r * ROW} width={plotWidth} height={ROW}
                    fill={on ? 'var(--paper-3)' : 'transparent'} />
              <text className={`row-label mark${on ? ' on' : ''}`} x={GUTTER - 12} y={cy(r) + 4}
                    textAnchor="end"
                    onClick={() => audio.play(m.appearances.map((a) => cueOf(m.name, a)))}>
                {motifLabel(m.name)}
                <title>
                  {`Play all ${m.appearanceCount} appearances of “${motifLabel(m.name)}” in order`}
                </title>
              </text>

              {m.appearances.map((a) => {
                const sounding = audio.isCurrent(a.clip.file)
                return (
                  <g key={a.slug}>
                    <circle cx={cx(a.slug)} cy={cy(r)} r={NODE}
                            fill={sounding ? 'var(--ink)' : 'var(--mark)'}
                            opacity={hot && !on ? 0.28 : 1} />
                    {/* The hit target is the whole cell; the node can be 2px. */}
                    <rect className="mark" x={cx(a.slug) - cell / 2} y={r * ROW}
                          width={cell} height={ROW} fill="transparent"
                          onPointerMove={(e) => tip.show(e, <AppearanceTip motif={m.name} a={a} />)}
                          onPointerLeave={tip.hide}
                          onClick={() => audio.play([cueOf(m.name, a)])}>
                      <title>{`Play ${motifLabel(m.name)} in ${a.title}`}</title>
                    </rect>
                  </g>
                )
              })}
            </g>
          )
        })}

        <line className="axis-line" x1={GUTTER} x2={plotWidth} y1={height + 2} y2={height + 2} />

        {songs.map((s, i) => (
          <text key={s.slug} className="song-label"
                transform={`rotate(-90 ${GUTTER + (i + 0.5) * cell} ${height + 10})`}
                x={GUTTER + (i + 0.5) * cell} y={height + 10}>
            {s.title.length > TITLE_MAX ? `${s.title.slice(0, TITLE_MAX - 1)}…` : s.title}
            <title>{`${s.track}. ${s.title}`}</title>
          </text>
        ))}

        <text className="tick-label" x={GUTTER} y={height + FOOT - 2}>ACT I</text>
        {actTwo > 0 && (
          <text className="tick-label" x={GUTTER + actTwo * cell + 6} y={height + FOOT - 2}>
            ACT II
          </text>
        )}

        </g>
      </svg>
    </div>
  )
}
