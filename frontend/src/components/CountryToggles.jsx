import { colorFor } from '../theme'

// Text toggles that double as the chart key: the swatch shows the line colour.
export default function CountryToggles({ countries, selected, onToggle }) {
  return (
    <div className="toggle-group" role="group" aria-label="Countries to highlight">
      {countries.map(country => {
        const on = selected.includes(country)
        return (
          <button
            key={country}
            type="button"
            className="toggle"
            aria-pressed={on}
            onClick={() => onToggle(country)}
          >
            <span className="swatch" style={on ? { background: colorFor(country) } : undefined} />
            {country}
          </button>
        )
      })}
    </div>
  )
}
