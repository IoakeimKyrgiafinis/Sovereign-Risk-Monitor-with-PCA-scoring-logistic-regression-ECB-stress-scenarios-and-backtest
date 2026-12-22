import ScoreTrack, { TrackScale } from './ScoreTrack'
import { bp } from '../theme'

const signed = n => (n > 0 ? `+${n}` : n < 0 ? `−${Math.abs(n)}` : '0')

export default function ScoreTable({ scores }) {
  const sorted = [...scores].sort((a, b) => b.risk_score - a.risk_score)

  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">Country</th>
            <th scope="col" className="col-track"><TrackScale /></th>
            <th scope="col">Score</th>
            <th scope="col">Tier</th>
            <th scope="col">Spread, bp</th>
            <th scope="col" title="Change in the spread over the last six months">6-month change, bp</th>
            <th scope="col">Debt, % GDP</th>
            <th scope="col" title="Annualised 12-month volatility of monthly spread changes, in percentage points">Volatility</th>
            <th scope="col" title="Probability that a sovereign crisis starts within the next 12 months">Crisis in next 12 months</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map(c => {
            const change = bp(c.spread_momentum)
            return (
              <tr key={c.country}>
                <th scope="row" className="country">{c.country}</th>
                <td className="col-track"><ScoreTrack score={c.risk_score} label={c.country} /></td>
                <td><strong>{c.risk_score.toFixed(1)}</strong></td>
                <td className={`tier tier-${c.risk_label}`}>{c.risk_label}</td>
                <td>{bp(c.spread_vs_germany)}</td>
                <td className={change >= 20 ? 'widening' : change <= -20 ? 'quiet' : undefined}>{signed(change)}</td>
                <td>{c.debt_gdp.toFixed(1)}</td>
                <td>{c.spread_volatility.toFixed(2)}</td>
                <td>{c.crisis_probability == null ? '–' : c.crisis_probability < 1 ? '<1%' : c.crisis_probability > 99 ? '>99%' : `${Math.round(c.crisis_probability)}%`}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
