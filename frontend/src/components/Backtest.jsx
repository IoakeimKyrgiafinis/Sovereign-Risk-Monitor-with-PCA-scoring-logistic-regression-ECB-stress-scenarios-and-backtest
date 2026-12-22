import { useEffect, useMemo, useState } from 'react'
import { getBacktest } from '../api/client'
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer,
  ReferenceLine, CartesianGrid,
} from 'recharts'
import CountryToggles from './CountryToggles'
import { mergeSeries, lastIndexes, labelOffsets, endLabel } from '../chartUtils'
import {
  COUNTRIES, COUNTRY_COLORS, GRID, INK, INK_SOFT, RULE, TIER_BOUNDS,
  axisTick, tooltipStyle, monthLabel,
} from '../theme'

const CRISIS_EVENTS = [
  { date: '2010-05-01', label: 'Greek bailout' },
  { date: '2010-11-01', label: 'Irish bailout' },
  { date: '2011-04-01', label: 'Portuguese bailout' },
  { date: '2012-07-01', label: '“Whatever it takes”' },
  { date: '2015-01-01', label: 'Greek snap election' },
]

const METRICS = [
  { id: 'risk_score', label: 'Risk score', unit: '' },
  { id: 'crisis_probability', label: 'Crisis probability', unit: '%' },
]

const HEIGHT = 400
const MARGIN = { top: 64, right: 72, bottom: 0, left: 0 }
const X_AXIS_HEIGHT = 28

// Event labels are stacked in three rows so neighbouring events don't overlap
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

export default function Backtest() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [selected, setSelected] = useState(['Greece', 'Italy', 'Ireland'])
  const [metric, setMetric] = useState('risk_score')

  useEffect(() => {
    getBacktest()
      .then(res => setData(res.data.data))
      .catch(err => setError(err.message))
  }, [])

  const rows = useMemo(() => (data ? mergeSeries(data, d => d[metric]) : []), [data, metric])

  if (error) return <p className="source">The backtest file didn’t load ({error}). The rest of the page is unaffected.</p>
  if (!data) return <p className="source">Loading the historical scores…</p>

  const ticks = rows.filter(d => d.date.endsWith('-01-01') && Number(d.date.slice(0, 4)) % 2 === 1).map(d => d.date)
  const last = lastIndexes(rows, COUNTRIES)
  const offsets = labelOffsets(rows, selected, 100, HEIGHT - MARGIN.top - MARGIN.bottom - X_AXIS_HEIGHT)
  const unit = METRICS.find(m => m.id === metric).unit
  const toggle = c => setSelected(s => (s.includes(c) ? s.filter(x => x !== c) : [...s, c]))

  return (
    <figure>
      <div className="controls">
        <CountryToggles selected={selected} onToggle={toggle} />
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
          {CRISIS_EVENTS.map((e, i) => (
            <ReferenceLine key={e.date} x={e.date} stroke={RULE} label={<EventLabel value={e.label} row={i % 3} />} />
          ))}
          <Tooltip
            {...tooltipStyle}
            labelFormatter={monthLabel}
            formatter={(val, name) => [`${val.toFixed(1)}${unit}`, name]}
            itemSorter={item => -item.value}
          />
          {selected.map(country => (
            <Line
              key={country}
              type="linear"
              dataKey={country}
              stroke={COUNTRY_COLORS[country]}
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 3.5, strokeWidth: 0 }}
              connectNulls
              isAnimationActive={false}
              label={endLabel(country, COUNTRY_COLORS[country], last[country], offsets[country])}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <figcaption className="source">
        Each month’s indicators are scored with the model fitted on the full 2005–present sample.
        Dotted lines mark the tier boundaries; vertical lines mark official crisis events.
      </figcaption>
    </figure>
  )
}
