import { useState } from 'react'
import { getStressTest } from '../api/client'
import ScoreTrack, { TrackScale } from './ScoreTrack'
import { tierFor } from '../theme'

const THRESHOLDS = {
  spread_vs_germany: { low: 0.0, high: 4.0 },
  debt_gdp:          { low: 40.0, high: 180.0 },
  spread_volatility: { low: 0.0, high: 2.0 },
  spread_momentum:   { low: 0.0, high: 1.5 },
}

// [spread, debt, volatility, momentum] — fallback if meta.json has no weights
const DEFAULT_WEIGHTS = [0.276, 0.250, 0.270, 0.204]

const MAX_SHOCK = 500

const MARKS = [
  { bps: 0,   name: 'Baseline' },
  { bps: 100, name: 'Mild stress' },
  { bps: 250, name: 'ECB adverse' },
  { bps: 500, name: '2012 crisis' },
]

const SCENARIO_NAMES = {
  baseline: 'Baseline',
  mild_stress: 'Mild stress',
  adverse: 'ECB 2024 adverse',
  crisis_2012: '2012 crisis replay',
}

function normalize(val, low, high) {
  return Math.min(100, Math.max(0, ((Math.min(val, high) - low) / (high - low)) * 100))
}

function computeScore(country, shockBps, w = DEFAULT_WEIGHTS) {
  const shockedSpread = country.spread_vs_germany + shockBps / 100
  const score =
    normalize(shockedSpread, THRESHOLDS.spread_vs_germany.low, THRESHOLDS.spread_vs_germany.high) * w[0] +
    normalize(country.debt_gdp, THRESHOLDS.debt_gdp.low, THRESHOLDS.debt_gdp.high) * w[1] +
    normalize(country.spread_volatility, THRESHOLDS.spread_volatility.low, THRESHOLDS.spread_volatility.high) * w[2] +
    normalize(country.spread_momentum, THRESHOLDS.spread_momentum.low, THRESHOLDS.spread_momentum.high) * w[3]
  return Math.round(score * 10) / 10
}

// The smallest shock, in 5bp steps, that moves a country into the next tier
function tippingPoint(country, w) {
  const current = tierFor(computeScore(country, 0, w))
  if (current === 'High') return null
  for (let bps = 5; bps <= MAX_SHOCK; bps += 5) {
    if (tierFor(computeScore(country, bps, w)) !== current) return bps
  }
  return null
}

// ── Shock explorer ───────────────────────────────────────────
function ShockExplorer({ scores, weights }) {
  const [shock, setShock] = useState(0)
  const w = weights && weights.spread_momentum != null
    ? [weights.spread_vs_germany, weights.debt_gdp, weights.spread_volatility, weights.spread_momentum]
    : DEFAULT_WEIGHTS

  const rows = scores.map(c => {
    const base = computeScore(c, 0, w)
    const now = computeScore(c, shock, w)
    return {
      country: c.country,
      base, now,
      baseTier: tierFor(base),
      tier: tierFor(now),
      flipsAt: tippingPoint(c, w),
    }
  }).sort((a, b) => b.now - a.now)

  const moved = rows.filter(r => r.tier !== r.baseTier).length
  const nearest = MARKS.reduce((a, m) => (Math.abs(m.bps - shock) < Math.abs(a.bps - shock) ? m : a))

  return (
    <div>
      <div className="shock">
        <div className="shock-readout" aria-live="polite">
          {shock === 0 ? 'No shock' : `+${shock} bp`}
          <small>
            {shock === 0
              ? 'Drag to widen every spread'
              : `${moved === 0 ? 'No country' : moved === 1 ? 'One country' : `${['', '', 'Two', 'Three', 'Four', 'Five', 'Six'][moved] ?? moved} countries`} changed tier`}
          </small>
        </div>
        <div>
          <label htmlFor="shock" className="sans" style={{ fontSize: 'var(--step--1)', color: 'var(--ink-soft)' }}>
            Spread shock applied to every country, in basis points
          </label>
          <input
            id="shock" className="slider" type="range" min={0} max={MAX_SHOCK} step={5}
            value={shock} onChange={e => setShock(Number(e.target.value))}
            aria-valuetext={`${shock} basis points, near the ${nearest.name.toLowerCase()} scenario`}
          />
          <div className="slider-marks">
            {MARKS.map(m => (
              <button key={m.bps} type="button" style={{ left: `${(m.bps / MAX_SHOCK) * 100}%` }} onClick={() => setShock(m.bps)}>
                {m.name}<br />{m.bps === 0 ? '0' : `+${m.bps}`}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Country</th>
              <th scope="col" className="col-track"><TrackScale /></th>
              <th scope="col">Score</th>
              <th scope="col">Tier</th>
              <th scope="col">Next tier at</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.country}>
                <th scope="row" className="country">{r.country}</th>
                <td className="col-track">
                  <ScoreTrack score={r.now} from={shock > 0 ? r.base : null} label={r.country} />
                </td>
                <td><strong>{r.now.toFixed(1)}</strong></td>
                <td className={`tier tier-${r.tier}`}>
                  {r.tier !== r.baseTier ? `${r.tier}, from ${r.baseTier.toLowerCase()}` : r.tier}
                </td>
                <td className="quiet">
                  {r.flipsAt == null
                    ? (r.baseTier === 'High' ? 'Already high' : 'Beyond +500 bp')
                    : r.tier !== r.baseTier ? `Crossed at +${r.flipsAt} bp` : `+${r.flipsAt} bp`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="source">
        Hollow dots are today’s scores. The explorer shocks spreads only and recomputes the composite
        score in your browser; the ECB scenarios also shock debt and run the full model.
      </p>
    </div>
  )
}

// ── ECB scenarios ────────────────────────────────────────────
function ScenarioAnalysis({ scores, scenarios }) {
  const [selected, setSelected] = useState(null)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const run = name => {
    setSelected(name)
    setLoading(true)
    setError(null)
    getStressTest(name)
      .then(res => setResult(res.data))
      .catch(err => setError(err.message))
      .finally(() => setLoading(false))
  }

  const rows = result
    ? result.data.map(d => {
        const base = scores.find(s => s.country === d.country)
        return {
          country: d.country,
          base: base ? base.risk_score : 0,
          baseTier: base ? base.risk_label : d.risk_label,
          stressed: d.risk_score,
          delta: d.risk_score_delta,
          tier: d.risk_label,
          changed: d.label_changed,
        }
      }).sort((a, b) => b.stressed - a.stressed)
    : []

  return (
    <div>
      <div className="toggle-group" role="group" aria-label="Scenario" style={{ marginBottom: '1rem' }}>
        {scenarios.map(s => (
          <button key={s.name} type="button" className="toggle" aria-pressed={selected === s.name} onClick={() => run(s.name)}>
            {SCENARIO_NAMES[s.name] ?? s.name.replace(/_/g, ' ')}
          </button>
        ))}
      </div>

      {!selected && <p className="scenario-note">Choose a scenario to run it through the full model.</p>}
      {error && <p className="scenario-note">The scenario file didn’t load ({error}). Try another scenario or reload the page.</p>}
      {result && <p className="scenario-note">{result.description}.</p>}

      {result && (
        <div className="table-wrap" style={{ opacity: loading ? 0.5 : 1 }}>
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">Country</th>
                <th scope="col" className="col-track"><TrackScale /></th>
                <th scope="col">Today</th>
                <th scope="col">Stressed</th>
                <th scope="col">Change</th>
                <th scope="col">Tier</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.country}>
                  <th scope="row" className="country">{r.country}</th>
                  <td className="col-track"><ScoreTrack score={r.stressed} from={r.base} label={r.country} /></td>
                  <td className="quiet">{r.base.toFixed(1)}</td>
                  <td><strong>{r.stressed.toFixed(1)}</strong></td>
                  <td className={r.delta > 0 ? 'widening' : 'quiet'}>{r.delta > 0 ? '+' : ''}{r.delta.toFixed(1)}</td>
                  <td className={`tier tier-${r.tier}`}>
                    {r.changed ? `${r.tier}, from ${r.baseTier.toLowerCase()}` : r.tier}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export default function StressTest({ scores, scenarios, weights }) {
  const [tab, setTab] = useState('explorer')
  const tabs = [
    { id: 'explorer', label: 'Shock explorer' },
    { id: 'scenarios', label: 'ECB scenarios' },
  ]

  return (
    <div>
      <div className="tabs" role="tablist">
        {tabs.map(t => (
          <button
            key={t.id} type="button" role="tab" className="tab" id={`tab-${t.id}`}
            aria-selected={tab === t.id} aria-controls={`panel-${t.id}`} onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === 'explorer'
          ? <ShockExplorer scores={scores} weights={weights} />
          : <ScenarioAnalysis scores={scores} scenarios={scenarios} />}
      </div>
    </div>
  )
}
