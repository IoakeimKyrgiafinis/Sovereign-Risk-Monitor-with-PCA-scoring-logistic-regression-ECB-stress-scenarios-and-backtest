import { useEffect, useState } from 'react'
import { getScores, getHistoricalSpreads, getScenarios, getMeta } from './api/client'
import ScoreTable from './components/ScoreTable'
import StressTest from './components/StressTest'
import HistoricalChart from './components/HistoricalChart'
import Backtest from './components/Backtest'
import { bp } from './theme'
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

const formatDate = iso =>
  new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })

export default function App() {
  const [scores, setScores] = useState([])
  const [historical, setHistorical] = useState({})
  const [scenarios, setScenarios] = useState([])
  const [meta, setMeta] = useState(null)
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
            {meta ? <>Updated {formatDate(meta.generated_at)}</> : 'Updated daily'}
            {meta?.latest_observation && <>, with market data to {formatDate(meta.latest_observation)}</>}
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
              A composite score from 0 to 100, built from four indicators. Above 30 counts as
              moderate risk and above 60 as high.
            </p>
          </div>
          <ScoreTable scores={scores} />
          <p className="source">Sources: FRED, IMF World Economic Outlook.</p>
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
            <p>
              The same model run back over every month since 2005. It puts Greece in the high-risk
              tier from late 2009, months before the first bailout in May 2010.
            </p>
          </div>
          <Backtest />
        </section>

        <section className="section" aria-labelledby="h-stress">
          <div className="section-head">
            <h2 id="h-stress">How much stress before a country changes tier</h2>
            <p>
              Widen every spread at once and watch the scores move, or run the four formal scenarios,
              from a 2018-style selloff to a replay of the 2012 crisis peak.
            </p>
          </div>
          <StressTest scores={scores} scenarios={scenarios} weights={meta?.pca_weights} />
        </section>

        <section className="section" aria-labelledby="h-method">
          <div className="section-head">
            <h2 id="h-method">How the scores are built</h2>
          </div>
          <div className="notes">
            <div>
              <h3>Indicators</h3>
              <p>
                Four indicators per country: the 10-year bond spread over Germany (the market signal),
                general government debt as a share of GDP (the fiscal fundamental), spread volatility,
                measured as the annualised 12-month standard deviation of monthly spread changes, and
                six-month spread momentum, which shows whether the spread is widening.
              </p>
            </div>
            <div>
              <h3>Weighting</h3>
              <p>
                Weights for spread, volatility and momentum come from a principal component analysis of
                monthly data for all six countries since 2005. The first component’s loadings set the
                weights, so they reflect how euro-area stress has actually varied rather than a guess.
                Debt to GDP is annual, so it gets a fixed 25%.
              </p>
            </div>
            <div>
              <h3>Crisis probability</h3>
              <p>
                A logistic regression trained on 1,540 country-months, with crisis periods labelled from
                the 2010–2015 bailout programmes. The published probability blends the regression
                output with the composite score, because the regression alone barely moves when spreads
                are compressed.
              </p>
            </div>
          </div>
        </section>
      </main>

      <footer className="colophon">
        <span>Data from FRED and the IMF World Economic Outlook, refreshed every morning.</span>
        <a href={REPO_URL}>Code and methodology on GitHub</a>
      </footer>
    </div>
  )
}
