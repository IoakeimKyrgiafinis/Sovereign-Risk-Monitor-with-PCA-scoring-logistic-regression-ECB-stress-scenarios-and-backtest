import { crisisSignal } from '../theme'

export default function Signal({ pct }) {
  const label = crisisSignal(pct)
  if (label == null) return <span className="quiet">–</span>
  return <span className={`signal signal-${label.replace(' ', '-')}`}>{label}</span>
}
