# Sovereign Risk Monitor

**Live site:** https://ioakeimkyrgiafinis.github.io/Sovereign-Risk-Monitor-with-PCA-scoring-logistic-regression-ECB-stress-scenarios-and-backtest/

Credit-risk monitoring, early warning and stress testing for ten euro-area sovereigns: Greece, Italy, Spain, Portugal, Ireland, France, Belgium, Austria, the Netherlands and Finland.

Each country gets a composite risk score (0–100) and a probability that a sovereign crisis starts within the next 12 months. A real-time backtest checks both against the 2010–2015 crises using only information available at each point in time. Stress scenarios shock each country in proportion to its historical sensitivity.

---

## What it does

- **Current risk scores.** A composite 0–100 score per country with Low / Moderate / High tiers, plus a 12-month crisis signal (No signal / Watch / Warning) derived from the crisis probability.
- **Historical spreads.** 10-year spreads over German Bunds since 2005.
- **Real-time backtest.** Every month since 2007 is scored by a model refitted that month on data available at the time, with out-of-sample AUC, Brier score, calibration and the lead time before each crisis.
- **Shock explorer.** Widen the average euro-area spread from 0 to 500bp and see which countries change tier. Each country moves by its own beta, and the shock feeds into momentum and volatility.
- **Stress scenarios.** Four scenarios (Baseline, Mild stress, ECB adverse, 2012 crisis replay) run through the full model, including the crisis probability.

---

## Methodology

### Data
| Series | Source | Frequency |
|---|---|---|
| 10Y government bond yields | OECD via FRED (`IRLTLT01xxM156N`) | Monthly averages |
| General government consolidated gross debt, % of GDP (Maastricht) | Eurostat `gov_10dd_edpt1`; IMF WEO via FRED as fallback | Annual |

Spreads are measured over Germany. The yields are monthly averages published a few weeks after month end. The site rebuilds every day, but the scores only change when a new month is published.

Debt comes from Eurostat for all ten countries, since FRED carries the IMF debt series for only six of them. If Eurostat is unavailable during a build, those six fall back to the IMF series. Debt for year Y only enters the model from April of Y+1, when Eurostat first publishes it. The latest revised figures are used, not the vintages available at the time, so revisions such as Greece's 2009 deficit restatement are not reproduced.

### Indicators
| Indicator | Definition |
|---|---|
| Spread | 10Y yield minus the German 10Y yield, pp |
| Debt/GDP | General government gross debt, % of GDP, as published |
| Spread volatility | Annualised standard deviation of monthly spread changes over 12 months |
| Spread momentum | Change in the spread over 6 months; positive means widening |

Three of the four indicators are calculated from the spread. The composite is therefore about **75% market signal and 25% fiscal**, and should be read that way.

### Composite score
- **Scaling.** Each indicator is clipped and scaled to 0–100. Spread (0–4pp) and debt (40–180% of GDP) use fixed bounds set in advance. Volatility and momentum are scaled up to the 92.5th percentile of their history to date, with a floor of 0.5pp.
- **Weighting.** Debt/GDP gets a fixed 25% because it is annual. The absolute loadings of the first principal component of the three market indicators split the remaining 75%.
- **Tiers.** Above 30 is Moderate and above 60 is High.

### 12-month crisis probability
- **Target.** Whether a crisis *starts* within the next 12 months. This is an early-warning question, not "are we in a crisis?".
- **Crisis onsets:**
  - Greece: April 2010, programme request
  - Ireland: November 2010
  - Portugal: April 2011
  - Italy: August 2011, when the ECB started buying its bonds
  - Spain: June 2012, bank programme request
  - Greece: January 2015, snap election, then capital controls

  Each episode's end date is listed in `backend/src/model.py`.
- **Training.** Months already inside a crisis are left out, which avoids post-crisis bias.
- **Model.** A logistic regression on the four standardised indicators, with L2 regularisation and no class reweighting. The published probability is the regression's own output, with no blending, and the backtest reports its calibration.

### Real-time backtest
`fit(features, as_of)` fits everything (scaling bounds, PCA weights, crisis model) on rows dated on or before `as_of`, with crisis labels limited to what was known by then:

- A pre-crisis month only counts as positive once the crisis has started.
- A month only counts as negative once its 12-month window has passed.

The live scores call `fit` with the latest month. The backtest calls it for every month from January 2007 and scores that month only. A test (`TestNoLookAhead`) checks that changing future data leaves past backtest scores unchanged.

The crisis model can only exist once a crisis has happened. So it starts in April 2010 and is judged on the crises that followed. Greece 2010 can only be judged on the composite score.

**Metrics reported** (in `metrics.json` and on the site):
- Out-of-sample AUC for the probability and for the composite score
- Brier score against a base-rate forecast, and the Brier skill score
- A calibration table
- High-tier hit and false-alarm rates
- For each crisis: the first month the score reached Moderate and High, and the highest probability in the preceding 12 months
- In-sample AUC and Brier score for comparison

### Stress testing
- **Shock definition.** Scenarios shock the common spread factor, which is the equal-weighted average spread. Each country's shock is that shock times its **beta**, the slope of its monthly spread changes on the factor's changes since 2005, clipped to 0.1–5. Before clipping, the betas average to one, so the scenario size is also the average shock.
- **Volatility and momentum.** The widening is assumed to arrive over 3 months. It raises momentum by the full shock and enters the volatility window as three large monthly changes.
- **Scenarios:**

| Scenario | Average spread shock | Debt shock |
|---|---|---|
| Mild stress (2018 Italian selloff) | +100bp | +5pp of GDP |
| ECB adverse (in the spirit of the 2024 adverse scenario) | +250bp | +15pp |
| 2012 crisis replay | +500bp | +25pp |

The shock explorer in the browser uses the same rules. Bounds, weights, tiers, betas and recent spread changes all come from `meta.json`. `shared/scoring_cases.json` is a fixture that both the Python tests and `frontend/src/scoring.test.js` check, so the two implementations can't drift apart.

### Limitations
- Six crisis episodes is a small sample. Out of sample, the probability ranks risk well but has run too high: its Brier score has been worse than a base-rate forecast. Read it as a ranking of relative risk, not as literal odds. For that reason the site shows it as a signal outside the backtest section: no signal under 10%, watch from 10%, warning from 40% (round thresholds set in advance, not fitted). The backtest section keeps the exact figures next to the calibration table.
- Global stress in 2008–09 pushed most countries into the moderate or high tier, which flatters lead times and lowers the precision of high-tier warnings.
- Crisis dates are a judgement call. Alternative datings, such as market-stress onsets instead of programme requests, would change the labels.
- Debt figures are the latest revised versions, not the vintages available at the time.
- The weights and scaling move slowly as history accumulates. Early backtest years rest on a short, calm history, which inflates scores in 2008.

---

## Tech stack

| Layer | Technology |
|---|---|
| Modelling | Python 3.12, scikit-learn (PCA, LogisticRegression), pandas, numpy |
| API (local development) | FastAPI |
| Frontend | React + Vite, Recharts |
| Tests | pytest (offline, synthetic data), node:test |
| Data | FRED API (OECD yields), Eurostat API (government debt) |
| Deployment | GitHub Pages, rebuilt daily by GitHub Actions |

---

## How the live site is built

The site runs entirely as static files, with no server:

1. A GitHub Action (`.github/workflows/pages.yml`) runs every day at 05:17 UTC and on every push to `main`.
2. It runs the backend tests, then `backend/export_static.py`. That script downloads the FRED and Eurostat data, fits the model, runs the real-time backtest and the stress scenarios, and writes every response as JSON. A NaN anywhere fails the build.
3. It lints, tests and builds the React frontend with those files included, and publishes it to GitHub Pages.

The FastAPI app builds the same payloads through `src/pipeline.py`, for local development.

## Running locally

### Backend
```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
echo "FRED_API_KEY=your_key_here" > .env
uvicorn main:app --reload
```

Get a free FRED API key at https://fred.stlouisfed.org/docs/api/api_key.html

### Tests
```bash
cd backend && python -m pytest -q     # no FRED key or network needed
cd frontend && npm test
```

If you change the scoring or stress rules, regenerate the shared fixture with `python -m scripts.make_scoring_fixture` (from `backend/`) and update `frontend/src/scoring.js` to match.

### Frontend
```bash
cd frontend
npm install
npm run dev
```

To fill `frontend/public/data/` without FRED access, run the export on synthetic data. The numbers are made up but have the right shape:
```bash
cd backend
python -c "from tests.synthetic import synthetic_panel; from src.pipeline import build_all; from export_static import export; export(build_all(synthetic_panel()), '../frontend/public/data')"
```

---

## Project structure
```
├── backend/
│   ├── main.py                 FastAPI app (local development)
│   ├── export_static.py        writes the JSON for GitHub Pages
│   ├── routers/                API endpoints
│   ├── src/
│   │   ├── data.py             FRED downloads, monthly panel, debt publication lag
│   │   ├── model.py            scoring, early-warning labels, fit(as_of), backtest, evaluation
│   │   ├── stress.py           betas, shocks, scenarios
│   │   └── pipeline.py         builds every payload
│   ├── scripts/make_scoring_fixture.py
│   └── tests/                  pytest suite + synthetic data generator
├── shared/scoring_cases.json   Python/JS parity fixture
└── frontend/
    └── src/
        ├── App.jsx
        ├── scoring.js          browser copy of the scoring and stress rules
        ├── scoring.test.js
        └── components/         ScoreTable, HistoricalChart, Backtest, StressTest, …
```
