// Merge { country: [{date, ...}] } into one row per date for Recharts
export function mergeSeries(data, pick) {
  const byDate = new Map()
  Object.entries(data).forEach(([country, series]) => {
    series.forEach(d => {
      if (!byDate.has(d.date)) byDate.set(d.date, { date: d.date })
      byDate.get(d.date)[country] = pick(d)
    })
  })
  return [...byDate.values()].sort((a, b) => (a.date < b.date ? -1 : 1))
}

// Index of each country's last non-empty point
export function lastIndexes(rows, countries) {
  const out = {}
  countries.forEach(c => {
    for (let i = rows.length - 1; i >= 0; i--) {
      if (rows[i][c] != null) { out[c] = i; break }
    }
  })
  return out
}

// Line-end labels sit where each line finishes, and when lines end close together
// the labels are pushed apart so they stay readable. Returns a pixel offset per country.
export function labelOffsets(rows, countries, domainMax, plotHeight, gap = 15, domainMin = 0) {
  const last = lastIndexes(rows, countries)
  const items = countries
    .filter(c => last[c] != null)
    .map(c => {
      const natural = (1 - (rows[last[c]][c] - domainMin) / (domainMax - domainMin)) * plotHeight
      return { c, natural, y: natural }
    })
    .sort((a, b) => a.natural - b.natural)
  for (let i = 1; i < items.length; i++) {
    items[i].y = Math.max(items[i].y, items[i - 1].y + gap)
  }
  // If the stack ran off the bottom, shift it back up
  const overflow = items.length ? items[items.length - 1].y - plotHeight : 0
  if (overflow > 0) items.forEach(it => { it.y -= overflow })
  return Object.fromEntries(items.map(it => [it.c, it.y - it.natural]))
}

// Label drawn once, at the last point of a highlighted line
export function endLabel(name, color, lastIndex, offset = 0) {
  function EndLabel({ x, y, index }) {
    if (index !== lastIndex || x == null || y == null) return null
    return (
      <text x={x + 6} y={y + offset} dy={4} fill={color} fontSize={12} fontWeight={600}
        fontFamily="Public Sans, sans-serif">
        {name}
      </text>
    )
  }
  return EndLabel
}
