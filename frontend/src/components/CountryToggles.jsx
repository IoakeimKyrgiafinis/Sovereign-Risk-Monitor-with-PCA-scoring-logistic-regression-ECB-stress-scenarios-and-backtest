import { COUNTRIES, COUNTRY_COLORS } from '../theme'

// Text toggles that double as the chart key: the swatch shows the line colour.
export default function CountryToggles({ selected, onToggle }) {
  return (
    <div className="toggle-group" role="group" aria-label="Countries to highlight">
      {COUNTRIES.map(country => {
        const on = selected.includes(country)
        return (
          <button
            key={country}
            type="button"
            className="toggle"
            aria-pressed={on}
            onClick={() => onToggle(country)}
          >
            <span className="swatch" style={on ? { background: COUNTRY_COLORS[country] } : undefined} />
            {country}
          </button>
        )
      })}
    </div>
  )
}
