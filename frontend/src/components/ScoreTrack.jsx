import { TIER_BOUNDS, TIER_COLORS, tierFor } from '../theme'

const clamp = v => Math.max(0, Math.min(100, v))

// A 0–100 line with ticks at the tier boundaries and a dot at the score.
// Pass `from` to show where the score started (hollow dot) and how far it moved.
export default function ScoreTrack({ score, from, label }) {
  const to = clamp(score)
  const start = from == null ? null : clamp(from)
  const color = TIER_COLORS[tierFor(score)]
  const describe = start == null
    ? `${label}: score ${score.toFixed(1)} of 100`
    : `${label}: score moves from ${from.toFixed(1)} to ${score.toFixed(1)} of 100`

  return (
    <div className="track" role="img" aria-label={describe}>
      <div className="track-line" />
      <div className="track-tick" style={{ left: `${TIER_BOUNDS.moderate}%` }} />
      <div className="track-tick" style={{ left: `${TIER_BOUNDS.high}%` }} />
      {start != null && to > start && (
        <div className="track-span" style={{ left: `${start}%`, width: `${to - start}%` }} />
      )}
      {start != null && <div className="track-ghost" style={{ left: `${start}%` }} />}
      <div className="track-dot" style={{ left: `${to}%`, background: color }} />
    </div>
  )
}

// Axis labels to sit under a column of tracks
export function TrackScale() {
  return (
    <div className="track-scale" aria-hidden="true">
      <span style={{ left: 0 }}>0</span>
      <span style={{ left: `${TIER_BOUNDS.moderate / 2}%` }}>Low</span>
      <span style={{ left: `${(TIER_BOUNDS.moderate + TIER_BOUNDS.high) / 2}%` }}>Moderate</span>
      <span style={{ left: `${(TIER_BOUNDS.high + 100) / 2}%` }}>High</span>
      <span style={{ left: '100%' }}>100</span>
    </div>
  )
}
