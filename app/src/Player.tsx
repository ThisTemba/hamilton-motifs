import { useAudio } from './audio'
import { clock } from './lib'

/**
 * The play bar: what is sounding, how far through it you are, and how to stop.
 *
 * It replaces the album timeline that used to sit here. That strip drew every
 * appearance against 2h22m, which looked like the whole show at a glance and
 * told you nothing you could act on — the sketches below say where a motif
 * lands, and say it with names attached.
 *
 * Nothing renders while nothing is playing, so the page carries no chrome it is
 * not currently using.
 */
export default function Player() {
  const audio = useAudio()
  const cue = audio.queue[audio.index]

  if (audio.error) {
    return (
      <div className="player error" role="status">
        <span>{audio.error}</span>
      </div>
    )
  }
  if (!cue) return null

  return (
    <div className="player" role="status" aria-live="polite">
      <div className="player-inner">
        <button className="play" onClick={audio.stop} aria-label="Stop playback">■</button>
        <b>{cue.motif}</b>
        <em>{cue.title}</em>
        <span className="player-time">
          {clock(audio.time)} / {clock(cue.duration)}
        </span>
        {audio.queue.length > 1 && (
          <span className="player-queue">
            {audio.index + 1} of {audio.queue.length}
          </span>
        )}
      </div>
    </div>
  )
}
