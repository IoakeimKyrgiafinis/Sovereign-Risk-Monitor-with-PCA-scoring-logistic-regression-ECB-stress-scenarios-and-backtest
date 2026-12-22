import { useMemo, useState } from 'react'
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer,
  ReferenceArea, CartesianGrid,
} from 'recharts'
import CountryToggles from './CountryToggles'
import { mergeSeries, lastIndexes, labelOffsets, endLabel } from '../chartUtils'
import {
  colorFor, GRID, MUTED_LINE, CRISIS_SHADE, INK_SOFT,
  axisTick, tooltipStyle, monthLabel,
} from '../theme'

const HEIGHT = 380
const MARGIN = { top: 24, right: 72, bottom: 0, left: 0 }
const X_AXIS_HEIGHT = 28

export default function HistoricalChart({ data }) {
  const [selected, setSelected] = useState(['Greece', 'Italy'])

  const countries = useMemo(() => Object.keys(data), [data])
  const rows = useMemo(() => mergeSeries(data, d => Math.round(d.spread * 100)), [data])
  const ticks = rows.filter(d => d.date.endsWith('-01-01') && Number(d.date.slice(0, 4)) % 2 === 1).map(d => d.date)
  const values = rows.flatMap(r => countries.map(c => r[c] ?? 0))
  const domainMax = Math.ceil(Math.max(...values) / 500) * 500
  // A few spreads dip just below Germany's; keep the axis on round 500bp steps
  const domainMin = Math.min(0, Math.floor(Math.min(...values) / 500) * 500)
  const yTicks = []
  for (let v = domainMin; v <= domainMax; v += 500) yTicks.push(v)
  const last = lastIndexes(rows, countries)
  const offsets = labelOffsets(rows, selected, domainMax - domainMin, HEIGHT - MARGIN.top - MARGIN.bottom - X_AXIS_HEIGHT)

  const toggle = c => setSelected(s => (s.includes(c) ? s.filter(x => x !== c) : [...s, c]))
  // Grey lines first, so the highlighted ones draw on top
  const order = [...countries.filter(c => !selected.includes(c)), ...countries.filter(c => selected.includes(c))]

  return (
    <figure>
      <div className="controls">
        <CountryToggles countries={countries} selected={selected} onToggle={toggle} />
      </div>
      <ResponsiveContainer width="100%" height={HEIGHT}>
        <LineChart data={rows} margin={MARGIN}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <ReferenceArea
            x1="2010-01-01" x2="2012-07-01" fill={CRISIS_SHADE} fillOpacity={1} ifOverflow="extendDomain"
            label={{ value: 'Euro-area debt crisis', position: 'insideTopLeft', fill: INK_SOFT, fontSize: 12, fontFamily: 'Public Sans, sans-serif', dy: -20 }}
          />
          <XAxis
            dataKey="date" ticks={ticks} tickFormatter={d => d.slice(0, 4)}
            axisLine={{ stroke: INK_SOFT }} tickLine={false} tick={axisTick} height={X_AXIS_HEIGHT}
          />
          <YAxis
            orientation="right" domain={[domainMin, domainMax]} ticks={yTicks} axisLine={false} tickLine={false}
            tick={axisTick} width={48}
          />
          <Tooltip
            {...tooltipStyle}
            labelFormatter={monthLabel}
            formatter={(val, name) => [`${val} bp`, name]}
            itemSorter={item => -item.value}
          />
          {order.map(country => {
            const on = selected.includes(country)
            return (
              <Line
                key={country}
                type="linear"
                dataKey={country}
                stroke={on ? colorFor(country) : MUTED_LINE}
                strokeWidth={on ? 2 : 1}
                dot={false}
                activeDot={on ? { r: 3.5, strokeWidth: 0 } : false}
                connectNulls
                isAnimationActive={false}
                tooltipType={on ? undefined : 'none'}
                label={on ? endLabel(country, colorFor(country), last[country], offsets[country]) : undefined}
              />
            )
          })}
        </LineChart>
      </ResponsiveContainer>
      <figcaption className="source">
        10-year government bond yield minus the German Bund yield, monthly, in basis points.
        Grey lines are the countries not highlighted. Source: FRED.
      </figcaption>
    </figure>
  )
}
