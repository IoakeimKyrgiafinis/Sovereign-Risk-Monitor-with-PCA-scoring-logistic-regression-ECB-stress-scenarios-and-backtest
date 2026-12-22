import axios from 'axios'

// The site is served as static files (GitHub Pages). A scheduled GitHub Action
// runs backend/export_static.py, which writes every API response as JSON under
// public/data/, so the responses keep the same { status, data } shape as the API.
const api = axios.create({
  baseURL: `${import.meta.env.BASE_URL}data/`,
})

export const getScores = () => api.get('scores.json')
export const getHistoricalSpreads = () => api.get('historical-spreads.json')
export const getScenarios = () => api.get('scenarios.json')
export const getStressTest = (scenario) => api.get(`stress/${scenario}.json`)
export const getBacktest = () => api.get('backtest.json')
export const getMeta = () => api.get('meta.json')
export const getMetrics = () => api.get('metrics.json')
