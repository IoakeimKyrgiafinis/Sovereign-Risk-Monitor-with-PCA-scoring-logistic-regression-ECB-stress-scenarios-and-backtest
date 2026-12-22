import { useEffect, useState } from 'react'
import { getScores, getHistoricalSpreads, getScenarios, getMeta, getMetrics } from './api/client'
import ScoreTable from './components/ScoreTable'
import StressTest from './components/StressTest'
import HistoricalChart from './components/HistoricalChart'
import Backtest from './components/Backtest'
import { bp, monthLabel } from './theme'
import './App.css'

const REPO_URL = 'https://github.com/IoakeimKyrgiafinis/Sovereign-Risk-Monitor-with-PCA-scoring-logistic-regression-ECB-stress-scenarios-and-backtest'

const WORDS = ['none', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten']
const word = n => WORDS[n] ?? String(n)
const capital = s => s.charAt(0).toUpperCase() + s.slice(1)
const list = items =>
  items.length <= 1 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`

// The headline and standfirst are written from the latest scores
function writeLede(scores) {
  const sorted = [...scores].sort((a, b) => b.risk_score - a.risk_score)
  const [first, second] = sorted
  const close = second && first.risk_score - second.risk_score < 3
  const leaders = close ? `${first.country} and ${second.country}` : first.country
  const verb = close ? 'carry' : 'carries'

  let headline
  if (first.risk_label === 'Low') headline = `Calm across the euro area, with ${leaders} at the top of a low-risk table`
  else headline = `${leaders} ${verb} the highest sovereign risk in the euro area`

  const tiers = ['High', 'Moderate', 'Low']
    .map(t => [t, scores.filter(s => s.risk_label === t).length])
    .filter(([, n]) => n > 0)
    .map(([t, n]) => `${word(n)} ${t.toLowerCase()}`)

  const widening = scores.filter(s => s.spread_momentum >= 0.1)
  const widest = [...scores].sort((a, b) => b.spread_vs_germany - a.spread_vs_germany)[0]

  const parts = [
    `Of ${word(scores.length)} sovereigns tracked, ${list(tiers)}.`,
    widening.length === 0
      ? 'No spread has widened by 10 bp or more over six months.'
      : `${capital(word(widening.length))} ${widening.length === 1 ? 'spread has' : 'spreads have'} widened by 10 bp or more over six months.`,
    `${widest.country} pays the widest spread over German Bunds, at ${bp(widest.spread_vs_germany)} bp.`,
  ]
  return { headline, standfirst: parts.join(' ') }
}

// Backtest standfirst, written from the real-time results for the first crisis
function writeBacktestLede(metrics) {
  const first = metrics?.episodes?.[0]
  if (!first) return 'The same model run back over every month since 2007, refitted each month on the data available at the time.'
  const when = monthLabel(first.onset)
  const win = metrics.lead_window_months ?? 24
  const lead = first.lead_months_high
  const scorePart = lead == null
    ? `Scored in real time, the composite never reached the high tier before ${first.country}’s ${when} bailout request`
    : `Scored in real time, the composite reached the high tier ${lead >= win ? `${win} months or more` : `${lead} month${lead === 1 ? '' : 's'}`} before ${first.country}’s ${when} bailout request`
  return `${scorePart}. The crisis probability could not help with that one, since no euro-area crisis had yet happened to learn from, so it is judged on the crises that followed.`
}

const formatDate = iso =>
  new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })

export default function App() {
  const [scores, setScores] = useState([])
  const [historical, setHistorical] = useState({})
  const [scenarios, setScenarios] = useState([])
  const [meta, setMeta] = useState(null)
  const [metrics, setMetrics] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    Promise.all([getScores(), getHistoricalSpreads(), getScenarios(), getMeta()])
      .then(([scoresRes, historicalRes, scenariosRes, metaRes]) => {
        setScores(scoresRes.data.data)
        setHistorical(historicalRes.data.data)
        setScenarios(scenariosRes.data.data)
        setMeta(metaRes.data)
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false))
    // Metrics are optional: the page still works without them
    getMetrics().then(res => setMetrics(res.data.data)).catch(() => setMetrics(null))
  }, [])

  if (loading) return <p className="status">Loading the latest scores…</p>

  if (error || scores.length === 0) return (
    <div className="status">
      <strong>The data files didn’t load.</strong>
      {error ? `${error}. ` : 'The scores file is empty. '}
      The page reads JSON written by the daily GitHub Action. If the action is failing,
      check that the FRED_API_KEY secret is set and run the workflow again.
    </div>
  )

  const { headline, standfirst } = writeLede(scores)

  return (
    <div className="page">
      <header className="masthead">
        <div className="masthead-bar">
          <span className="masthead-name">Sovereign Risk Monitor</span>
          <span>
            {meta ? <>Rebuilt {formatDate(meta.generated_at)}</> : 'Rebuilt daily'}
            {meta?.latest_observation && <>. Market data is monthly; latest month {monthLabel(meta.latest_observation)}</>}
          </span>
        </div>
        <div className="lede">
          <h1>{headline}</h1>
          <p>{standfirst}</p>
        </div>
      </header>

      <main>
        <section className="section" aria-labelledby="h-scores">
          <div className="section-head">
            <h2 id="h-scores">Where each country stands</h2>
            <p>
              A composite score from 0 to 100, built from four indicators: above 30 counts as moderate
              risk and above 60 as high. The crisis signal shows how likely the model thinks a sovereign
              crisis is to start within 12 months, in bands rather than percentages, because the backtest
              shows its exact figures have run too high.
            </p>
          </div>
          <ScoreTable scores={scores} />
          <p className="source">Sources: FRED (OECD bond yields), Eurostat (government debt).</p>
        </section>

        <section className="section" aria-labelledby="h-history">
          <div className="section-head">
            <h2 id="h-history">Spreads over German Bunds since 2005</h2>
            <p>
              What each government pays to borrow for ten years, over and above Germany. Choose
              countries to bring their lines forward.
            </p>
          </div>
          <HistoricalChart data={historical} />
        </section>

        <section className="section" aria-labelledby="h-backtest">
          <div className="section-head">
            <h2 id="h-backtest">Would the model have seen the crisis coming?</h2>
            <p>{writeBacktestLede(metrics)}</p>
          </div>
          <Backtest metrics={metrics} episodes={meta?.crisis_episodes ?? []} />
        </section>

        <section className="section" aria-labelledby="h-stress">
          <div className="section-head">
            <h2 id="h-stress">How much stress before a country changes tier</h2>
            <p>
              Widen euro-area spreads and watch the scores move, with each country hit in proportion to
              how its spread has historically moved with the rest. Or run the four formal scenarios, from a
              2018-style selloff to a replay of the 2012 crisis peak.
            </p>
          </div>
          <StressTest scores={scores} scenarios={scenarios} meta={meta} />
        </section>

        <section className="section" aria-labelledby="h-method">
          <div className="section-head">
            <h2 id="h-method">How the scores are built</h2>
          </div>
          <div className="notes">
            <div>
              <h3>Indicators</h3>
              <p>
                Four indicators per country: the 10-year bond spread over Germany, general government debt
                as a share of GDP, spread volatility (the annualised standard deviation of monthly spread
                changes over 12 months) and six-month spread momentum. Three of the four are calculated
                from the spread, so the score is about {Math.round((meta?.scoring?.market_weight_share ?? 0.75) * 100)}%
                market signal and {100 - Math.round((meta?.scoring?.market_weight_share ?? 0.75) * 100)}% fiscal.
              </p>
            </div>
            <div>
              <h3>Weighting and scaling</h3>
              <p>
                Debt gets a fixed 25%. The first principal component of the three market indicators splits
                the rest. Spread and debt are scaled between fixed bounds (0–400bp, 40–180% of GDP);
                volatility and momentum are scaled to the 92.5th percentile of their history to date. All of
                it is refitted on data available at each point in time.
              </p>
            </div>
            <div>
              <h3>Crisis probability</h3>
              <p>
                A logistic regression predicts whether a crisis starts within 12 months. It learns from the
                months before six crisis onsets, from Greece’s 2010 bailout request to its 2015 capital
                controls, and leaves out months already inside a crisis. The figure is the
                regression’s own probability. Its exact values have run too high in the backtest, so outside
                that section it is shown as a signal: no signal under 10%, watch from 10%, warning from 40%.
              </p>
            </div>
            <div>
              <h3>Data and limits</h3>
              <p>
                Yields are monthly OECD averages from FRED, so scores move once a month even though the site
                rebuilds daily. Debt is Eurostat’s general government gross debt, used only once
                published, but in its latest revised form. Six crises make a small sample, so treat the
                probability as a guide to relative risk.
              </p>
            </div>
          </div>
        </section>
      </main>

      <footer className="colophon">
        <span>Data from FRED and Eurostat. The site rebuilds every morning.</span>
        <a href={REPO_URL}>Code and methodology on GitHub</a>
      </footer>
    </div>
  )
}
