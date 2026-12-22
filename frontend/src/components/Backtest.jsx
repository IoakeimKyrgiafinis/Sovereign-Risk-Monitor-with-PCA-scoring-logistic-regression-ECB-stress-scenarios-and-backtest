import { useEffect, useMemo, useState } from 'react'
import { getBacktest } from '../api/client'
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer,
  ReferenceLine, CartesianGrid,
} from 'recharts'
import CountryToggles from './CountryToggles'
import { mergeSeries, lastIndexes, labelOffsets, endLabel } from '../chartUtils'
import {
  colorFor, GRID, INK, INK_SOFT, RULE, TIER_BOUNDS,
  axisTick, tooltipStyle, monthLabel,
} from '../theme'

const METRICS = [
  { id: 'risk_score', label: 'Risk score', unit: '' },
  { id: 'crisis_probability', label: 'Crisis within 12 months', unit: '%' },
]

const HEIGHT = 400
const MARGIN = { top: 64, right: 72, bottom: 0, left: 0 }
const X_AXIS_HEIGHT = 28

const fmt = (x, digits = 2) => (x == null ? '–' : x.toFixed(digits))
const pct = x => (x == null ? '–' : x > 0.99 && x < 1 ? '>99%' : `${Math.round(x * 100)}%`)

// Event labels are stacked in three rows so neighbouring onsets don't overlap
function EventLabel({ viewBox, value, row }) {
  if (!viewBox) return null
  const y = MARGIN.top - 50 + row * 15
  return (
    <g>
      <line x1={viewBox.x} x2={viewBox.x} y1={y + 3} y2={viewBox.y} stroke={RULE} />
      <text x={viewBox.x + 4} y={y} fill={INK} fontSize={11.5} fontFamily="Public Sans, sans-serif">
        {value}
      </text>
    </g>
  )
}

function leadText(months, windowMonths) {
  if (months == null) return 'Not reached'
  if (months >= windowMonths) return `${windowMonths}+ months before`
  return `${months} month${months === 1 ? '' : 's'} before`
}

function Scorecard({ metrics }) {
  const eps = metrics.episodes ?? []
  const p = metrics.probability ?? {}
  const win = metrics.lead_window_months ?? 24
  return (
    <div className="scorecard">
      <h3>How early each crisis was flagged</h3>
      <div className="table-wrap">
        <table className="data-table compact">
          <thead>
            <tr>
              <th scope="col">Country</th>
              <th scope="col">Crisis began</th>
              <th scope="col">Score first moderate</th>
              <th scope="col">Score first high</th>
              <th scope="col">Highest 12-month probability beforehand</th>
            </tr>
          </thead>
          <tbody>
            {eps.map(e => (
              <tr key={`${e.country}-${e.onset}`}>
                <th scope="row" className="country">{e.country}</th>
                <td className="left">{monthLabel(e.onset)}<span className="event-note">{e.event}</span></td>
                <td>{leadText(e.lead_months_moderate, win)}</td>
                <td>{leadText(e.lead_months_high, win)}</td>
                <td>{e.max_probability_12m == null ? 'No model yet' : pct(e.max_probability_12m)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {p.auc != null && (
        <div className="stat-notes">
          <p>
            <strong>Ranking.</strong> From {monthLabel(p.available_from)}, when the crisis model first had a
            crisis to learn from, its probability ranks months that preceded a crisis above months that
            didn’t with an AUC of {fmt(p.auc)} out of sample
            {metrics.in_sample?.auc != null && <>, against {fmt(metrics.in_sample.auc)} on its own training data</>}.
            The composite score’s AUC over the whole backtest is {fmt(metrics.score?.auc)}.
          </p>
          <p>
            <strong>Accuracy.</strong> Its Brier score is {fmt(p.brier, 3)}, against {fmt(p.brier_base_rate, 3)} for
            always predicting the base rate of {pct(p.base_rate)}
            {p.brier_skill != null && <>, a skill score of {fmt(p.brier_skill)}</>}.
            {p.brier_skill != null && p.brier_skill < 0 && <> That is worse than the base rate: the probabilities run too high, so read them as a ranking of risk rather than as literal odds.</>}
            {' '}The composite score was in
            the high tier in {pct(metrics.score?.high_tier_hit_rate)} of the months before a crisis and in{' '}
            {pct(metrics.score?.high_tier_false_alarm_rate)} of calm months.
          </p>
        </div>
      )}

      {p.calibration?.length > 0 && (
        <div className="table-wrap">
          <table className="data-table compact calibration">
            <caption>Calibration: when the model said X%, how often a crisis followed within 12 months</caption>
            <thead>
              <tr>
                <th scope="col">Predicted</th>
                <th scope="col">Months</th>
                <th scope="col">Average prediction</th>
                <th scope="col">Crisis followed</th>
              </tr>
            </thead>
            <tbody>
              {p.calibration.map(b => (
                <tr key={b.from}>
                  <th scope="row" className="num">{Math.round(b.from * 100)}–{Math.round(b.to * 100)}%</th>
                  <td>{b.count}</td>
                  <td>{pct(b.mean_predicted)}</td>
                  <td>{pct(b.observed)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export default function Backtest({ metrics, episodes = [] }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(['Greece', 'Italy', 'Ireland'])
  const [metric, setMetric] = useState('risk_score')

  useEffect(() => {
    getBacktest()
      .then(res => setData(res.data.data))
      .catch(err => setError(err.message))
  }, [])

  const countries = useMemo(() => (data ? Object.keys(data) : []), [data])
  const rows = useMemo(() => (data ? mergeSeries(data, d => d[metric]) : []), [data, metric])

  if (error) return <p className="source">The backtest file didn’t load ({error}). The rest of the page is unaffected.</p>
  if (!data) return <p className="source">Loading the historical scores…</p>

  const ticks = rows.filter(d => d.date.endsWith('-01-01') && Number(d.date.slice(0, 4)) % 2 === 1).map(d => d.date)
  const last = lastIndexes(rows, countries)
  const offsets = labelOffsets(rows, selected, 100, HEIGHT - MARGIN.top - MARGIN.bottom - X_AXIS_HEIGHT)
  const unit = METRICS.find(m => m.id === metric).unit
  const toggle = c => setSelected(s => (s.includes(c) ? s.filter(x => x !== c) : [...s, c]))
  const firstDate = rows[0]?.date

  return (
    <figure>
      <div className="controls">
        <CountryToggles countries={countries} selected={selected} onToggle={toggle} />
        <div className="toggle-group" role="group" aria-label="Measure">
          {METRICS.map(m => (
            <button key={m.id} type="button" className="toggle" aria-pressed={metric === m.id} onClick={() => setMetric(m.id)}>
              {m.label}
            </button>
          ))}
        </div>
      </div>

      <ResponsiveContainer width="100%" height={HEIGHT}>
        <LineChart data={rows} margin={MARGIN}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis
            dataKey="date" ticks={ticks} tickFormatter={d => d.slice(0, 4)}
            axisLine={{ stroke: INK_SOFT }} tickLine={false} tick={axisTick} height={X_AXIS_HEIGHT}
          />
          <YAxis
            orientation="right" domain={[0, 100]} ticks={[0, 20, 40, 60, 80, 100]}
            axisLine={false} tickLine={false} tick={axisTick} width={48}
            tickFormatter={v => `${v}${unit}`}
          />
          {metric === 'risk_score' && [TIER_BOUNDS.moderate, TIER_BOUNDS.high].map(v => (
            <ReferenceLine
              key={v} y={v} stroke={INK_SOFT} strokeDasharray="2 3"
              label={{ value: v === TIER_BOUNDS.high ? 'High' : 'Moderate', position: 'insideBottomLeft', fill: INK_SOFT, fontSize: 11.5, fontFamily: 'Public Sans, sans-serif' }}
            />
          ))}
          {episodes.filter(e => !firstDate || e.onset >= firstDate).map((e, i) => (
            <ReferenceLine
              key={`${e.country}-${e.onset}`} x={e.onset} stroke={RULE}
              label={<EventLabel value={e.country} row={i % 3} />}
            />
          ))}
          <Tooltip
            {...tooltipStyle}
            labelFormatter={monthLabel}
            formatter={(val, name) => [val == null ? 'No model yet' : `${val.toFixed(1)}${unit}`, name]}
            itemSorter={item => -(item.value ?? 0)}
          />
          {selected.filter(c => countries.includes(c)).map(country => (
            <Line
              key={country}
              type="linear"
              dataKey={country}
              stroke={colorFor(country)}
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 3.5, strokeWidth: 0 }}
              connectNulls={metric === 'risk_score'}
              isAnimationActive={false}
              label={endLabel(country, colorFor(country), last[country], offsets[country])}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <figcaption className="source">
        Every month is scored by a model refitted that month on data available at the time: the scaling,
        the weights and the crisis model, with debt figures lagged to their publication date. Vertical
        lines mark crisis onsets. The 12-month probability is left blank inside a crisis and starts in{' '}
        {metrics?.probability?.available_from ? monthLabel(metrics.probability.available_from) : 'the month of the first onset'},
        the first month a crisis had happened for the model to learn from.
      </figcaption>

      {metrics && <Scorecard metrics={metrics} />}
    </figure>
  )
}
