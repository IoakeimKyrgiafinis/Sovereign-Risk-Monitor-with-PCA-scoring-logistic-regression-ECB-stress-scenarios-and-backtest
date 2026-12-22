// Run with: npm test  (node's built-in test runner)
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { applyShock, riskScore, tierFor } from './scoring.js'

const fixture = JSON.parse(readFileSync(new URL('../../shared/scoring_cases.json', import.meta.url)))

for (const c of fixture.cases) {
  test(`browser scoring matches Python: ${c.name}`, () => {
    const kit = { beta: c.beta, recent_changes: fixture.recent_changes }
    const shocked = applyShock(c.indicators, kit, c.common_shock, c.debt_shock, fixture.stress)
    for (const [f, v] of Object.entries(c.expected.shocked)) {
      assert.ok(Math.abs(shocked[f] - v) < 1e-9, `${f}: ${shocked[f]} vs ${v}`)
    }
    const score = riskScore(shocked, fixture.scoring)
    assert.ok(Math.abs(score - c.expected.risk_score) < 1e-9)
    assert.equal(tierFor(score, fixture.scoring.tiers), c.expected.risk_label)
  })
}
