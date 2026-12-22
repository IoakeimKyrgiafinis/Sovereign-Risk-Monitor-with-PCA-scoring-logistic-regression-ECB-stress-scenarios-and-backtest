import { useState } from 'react'
import { getStressTest } from '../api/client'
import ScoreTrack, { TrackScale } from './ScoreTrack'
import { applyShock, riskScore, tierFor } from '../scoring'

const MAX_SHOCK = 500

const MARKS = [
  { bps: 0,   name: 'Baseline' },
  { bps: 100, name: 'Mild stress' },
  { bps: 250, name: 'ECB adverse' },
  { bps: 500, name: '2012 crisis' },
]

const COUNT = ['No country', 'One country', 'Two countries', 'Three countries', 'Four countries',
  'Five countries', 'Six countries', 'Seven countries', 'Eight countries', 'Nine countries', 'Ten countries']

const indicatorsOf = c => ({
  spread_vs_germany: c.spread_vs_germany,
  debt_gdp: c.debt_gdp,
  spread_volatility: c.spread_volatility,
  spread_momentum: c.spread_momentum,
})

// ── Shock explorer ───────────────────────────────────────────
function ShockExplorer({ scores, meta }) {
  const [shock, setShock] = useState(0)
  const { scoring, stress } = meta
  const kits = stress.countries

  // Smallest common shock, in 5bp steps, that moves a country up a tier
  const tippingPoint = (c, baseTier) => {
    if (baseTier === 'High') return null
    for (let bps = 5; bps <= MAX_SHOCK; bps += 5) {
      const s = riskScore(applyShock(indicatorsOf(c), kits[c.country], bps / 100, 0, stress), scoring)
      if (tierFor(s, scoring.tiers) !== baseTier) return bps
    }
    return null
  }

  const rows = scores.map(c => {
    const base = riskScore(indicatorsOf(c), scoring)
    const shocked = applyShock(indicatorsOf(c), kits[c.country], shock / 100, 0, stress)
    const now = riskScore(shocked, scoring)
    const baseTier = tierFor(base, scoring.tiers)
    return {
      country: c.country,
      beta: kits[c.country]?.beta ?? 1,
      countryShock: Math.round(shocked.spread_shock * 100),
      base, now, baseTier,
      tier: tierFor(now, scoring.tiers),
      flipsAt: tippingPoint(c, baseTier),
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
            {shock === 0 ? 'Drag to widen spreads' : `${COUNT[moved] ?? `${moved} countries`} changed tier`}
          </small>
        </div>
        <div>
          <label htmlFor="shock" className="sans" style={{ fontSize: 'var(--step--1)', color: 'var(--ink-soft)' }}>
            Widening of the average euro-area spread, in basis points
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
              <th scope="col" title="How much the country's spread moves for each 1bp move in the average spread">Beta</th>
              <th scope="col">Its shock, bp</th>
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
                <td className="quiet">{r.beta.toFixed(2)}</td>
                <td>{shock === 0 ? '–' : `+${r.countryShock}`}</td>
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
        Hollow dots are today’s scores. Each country’s shock is the average shock times its beta, estimated
        from monthly spread changes since 2005. The widening is assumed to arrive over{' '}
        {stress.shock_months} months, so it also raises momentum and volatility. The explorer shocks spreads
        only; the ECB scenarios also add debt and report the crisis probability.
      </p>
    </div>
  )
}

// ── ECB scenarios ────────────────────────────────────────────
function ScenarioAnalysis({ scenarios }) {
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

  const rows = result ? [...result.data].sort((a, b) => b.risk_score - a.risk_score) : []
  const prob = p => (p == null ? '–' : p > 99 ? '>99%' : p < 1 ? '<1%' : `${Math.round(p)}%`)

  return (
    <div>
      <div className="toggle-group" role="group" aria-label="Scenario" style={{ marginBottom: '1rem' }}>
        {scenarios.map(s => (
          <button key={s.name} type="button" className="toggle" aria-pressed={selected === s.name} onClick={() => run(s.name)}>
            {s.label ?? s.name.replace(/_/g, ' ')}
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
                <th scope="col">Spread shock, bp</th>
                <th scope="col" className="col-track"><TrackScale /></th>
                <th scope="col">Today</th>
                <th scope="col">Stressed</th>
                <th scope="col">Tier</th>
                <th scope="col">Crisis within 12 months</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.country}>
                  <th scope="row" className="country">{r.country}</th>
                  <td>{r.spread_shock_bp > 0 ? `+${r.spread_shock_bp}` : '–'}</td>
                  <td className="col-track"><ScoreTrack score={r.risk_score} from={r.baseline_score} label={r.country} /></td>
                  <td className="quiet">{r.baseline_score.toFixed(1)}</td>
                  <td><strong>{r.risk_score.toFixed(1)}</strong></td>
                  <td className={`tier tier-${r.risk_label}`}>
                    {r.label_changed ? `${r.risk_label}, from ${r.baseline_label.toLowerCase()}` : r.risk_label}
                  </td>
                  <td>
                    {r.crisis_probability == null ? '–' : (
                      <>{r.label_changed || r.crisis_probability !== r.baseline_probability
                        ? <><span className="quiet">{prob(r.baseline_probability)} → </span>{prob(r.crisis_probability)}</>
                        : prob(r.crisis_probability)}</>
                    )}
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

export default function StressTest({ scores, scenarios, meta }) {
  const [tab, setTab] = useState('explorer')
  const tabs = [
    { id: 'explorer', label: 'Shock explorer' },
    { id: 'scenarios', label: 'ECB scenarios' },
  ]
  const canExplore = meta?.scoring && meta?.stress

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
          ? (canExplore
              ? <ShockExplorer scores={scores} meta={meta} />
              : <p className="scenario-note">The explorer needs the scoring rules in meta.json, which this build doesn’t have.</p>)
          : <ScenarioAnalysis scenarios={scenarios} />}
      </div>
    </div>
  )
}
