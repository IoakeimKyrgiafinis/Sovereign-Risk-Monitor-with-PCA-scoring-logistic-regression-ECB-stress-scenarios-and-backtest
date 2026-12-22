// Browser copy of the scoring and stress rules. All numbers (bounds, weights,
// tiers, betas, recent spread changes) come from meta.json, written by the
// Python build, so there is one source of truth. shared/scoring_cases.json
// checks that this file and backend/src/{model,stress}.py give the same answers.

export function normalize(value, [low, high]) {
  const clipped = Math.min(Math.max(value, low), high)
  return ((clipped - low) / (high - low)) * 100
}

export function riskScore(indicators, scoring) {
  return scoring.features.reduce(
    (sum, f) => sum + normalize(indicators[f], scoring.bounds[f]) * scoring.weights[f],
    0,
  )
}

export function tierFor(score, tiers) {
  if (score > tiers.high) return 'High'
  if (score > tiers.moderate) return 'Moderate'
  return 'Low'
}

function sampleStd(xs) {
  const mean = xs.reduce((a, b) => a + b, 0) / xs.length
  const variance = xs.reduce((a, x) => a + (x - mean) ** 2, 0) / (xs.length - 1)
  return Math.sqrt(variance)
}

// The shock arrives as `shockMonths` equal monthly widenings
export function stressedVolatility(recentChanges, shock, shockMonths, window) {
  const steps = Array(shockMonths).fill(shock / shockMonths)
  const xs = [...recentChanges, ...steps].slice(-window)
  return xs.length > 1 ? sampleStd(xs) * Math.sqrt(12) : 0
}

// Indicators after a common-factor shock (pp), scaled by the country's beta
export function applyShock(indicators, kit, commonShock, debtShock, stress) {
  const shock = (kit?.beta ?? 1) * commonShock
  if (commonShock === 0 && debtShock === 0) return { ...indicators, spread_shock: 0 }
  return {
    spread_vs_germany: Math.max(0, indicators.spread_vs_germany + shock),
    debt_gdp: indicators.debt_gdp + debtShock,
    spread_momentum: indicators.spread_momentum + shock,
    spread_volatility: shock !== 0
      ? stressedVolatility(kit?.recent_changes ?? [], shock, stress.shock_months, stress.volatility_window_months)
      : indicators.spread_volatility,
    spread_shock: shock,
  }
}
