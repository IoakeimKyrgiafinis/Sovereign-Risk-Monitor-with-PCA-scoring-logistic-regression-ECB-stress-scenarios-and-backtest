// Colours used inside SVG charts. Recharts writes these as SVG attributes,
// where CSS variables don't resolve, so they live here as plain hex values.
// Keep them in step with the custom properties in index.css.
export const INK = '#1F1A17'
export const INK_SOFT = '#5E5550'
export const RULE = '#CDB9AA'
export const GRID = '#E3D0C2'
export const MUTED_LINE = '#C4B3A6'
export const CRISIS_SHADE = '#F1DDCF'

export const TIER_COLORS = {
  Low: '#5F7C8E',
  Moderate: '#B8741A',
  High: '#8E1B2E',
}

export const COUNTRY_COLORS = {
  Greece: '#8E1B2E',
  Italy: '#B8741A',
  Spain: '#2E5B7A',
  Portugal: '#4E7A4A',
  France: '#6E4A7E',
  Ireland: '#3F7F7C',
}

export const COUNTRIES = Object.keys(COUNTRY_COLORS)

// Score bands, shared with the backend's pd.cut in src/model.py
export const TIER_BOUNDS = { moderate: 30, high: 60 }
export const tierFor = score =>
  score > TIER_BOUNDS.high ? 'High' : score > TIER_BOUNDS.moderate ? 'Moderate' : 'Low'

export const axisTick = { fontSize: 12, fill: INK_SOFT, fontFamily: "'Public Sans', sans-serif" }

export const tooltipStyle = {
  contentStyle: {
    background: '#FFF8F2',
    border: `1px solid ${RULE}`,
    borderRadius: 0,
    fontFamily: "'Public Sans', sans-serif",
    fontSize: 13,
    boxShadow: 'none',
  },
  labelStyle: { color: INK, fontWeight: 600, marginBottom: 4 },
  itemStyle: { padding: 0 },
}

// "2012-07-01" -> "Jul 2012"
export const monthLabel = iso =>
  new Date(iso + 'T00:00:00Z').toLocaleDateString('en-GB', { month: 'short', year: 'numeric', timeZone: 'UTC' })

export const bp = pp => Math.round(pp * 100)
