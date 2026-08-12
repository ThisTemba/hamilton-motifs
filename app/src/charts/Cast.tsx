import { useState } from 'react'

/**
 * The people in a statement, lit while they are singing and dimmed while they
 * are not.
 *
 * Portraits live in `app/public/cast/`, named for the canonical character:
 * lowercase, spaces hyphenated, so `King George` reads `king-george.png`. Any
 * of png / jpg / jpeg / webp works — the first that loads wins. A character
 * with no file falls back to an engraved monogram, which is also what happens
 * to a name added to the data before anyone has found a picture for them.
 */

const SIZE = 46
/** Tried in order; the first that loads wins, then the monogram. */
const FORMATS = ['png', 'jpg', 'jpeg', 'webp']

function fileFor(name: string, format: string): string {
  // BASE_URL, not a leading slash: this has to resolve under /<repo>/ too.
  return `${import.meta.env.BASE_URL}cast/${name.toLowerCase().replace(/\s+/g, '-')}.${format}`
}

/** An engraved monogram: one letter, or one per word for a compound name. */
function initials(name: string): string {
  const parts = name.split(/\s+/)
  return parts.map((w) => w[0]).join('').slice(0, 2).toUpperCase()
}

function Portrait({ name, lit }: { name: string; lit: boolean }) {
  // Walk the formats on error; running off the end means there is no portrait
  // for this character, and the monogram stands in.
  const [attempt, setAttempt] = useState(0)
  const format = FORMATS[attempt]

  return (
    <figure className={`portrait${lit ? ' lit' : ''}`} title={name}>
      <span className="frame">
        {format ? (
          <img key={format} src={fileFor(name, format)} alt="" width={SIZE} height={SIZE}
               onError={() => setAttempt((n) => n + 1)} />
        ) : (
          <span className="engraved" aria-hidden="true">{initials(name)}</span>
        )}
      </span>
      <figcaption>{name}</figcaption>
    </figure>
  )
}

export default function Cast({
  cast,
  singing,
  idle,
}: {
  /** Everyone heard anywhere in this statement, in order of first line. */
  cast: string[]
  /** Whoever is credited with the line sounding right now. */
  singing: string[]
  /** True when nothing is playing — then nobody is dimmed rather than everybody. */
  idle: boolean
}) {
  if (!cast.length) return null
  return (
    <div className="cast">
      {cast.map((name) => (
        <Portrait key={name} name={name} lit={idle || singing.includes(name)} />
      ))}
    </div>
  )
}
