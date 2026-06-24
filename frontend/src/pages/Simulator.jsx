import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'

function scoreClass(score) {
  if (score >= 85) return 'score-redline'
  if (score >= 65) return 'score-high'
  if (score >= 40) return 'score-medium'
  return 'score-low'
}

export default function Simulator() {
  const [scenarios, setScenarios] = useState([])
  const [lastResult, setLastResult] = useState(null)
  const [loading, setLoading] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api.scenarios().then(d => setScenarios(d.scenarios)).catch(e => setError(e.message))
  }, [])

  const runScenario = async (scenarioId) => {
    setLoading(scenarioId)
    setLastResult(null)
    try {
      const res = await api.simulate(scenarioId)
      setLastResult({ ...res, scenario: scenarioId })
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(null)
    }
  }

  return (
    <div className="fade-in">
      <div className="page-header">
        <h1 className="page-header__title">Checkout Simulator</h1>
        <div className="page-header__meta">Mock e-commerce → scoring engine</div>
      </div>

      <p style={{ color: 'var(--fg-secondary)', maxWidth: 720, marginBottom: '2rem', fontSize: '0.95rem' }}>
        Each card below generates a synthetic checkout request matching a specific customer archetype,
        sends it to the scoring API, and returns the risk decision. Use this in place of a real e-commerce
        platform integration. High-risk results are added to the review queue automatically.
      </p>

      {error && <div className="empty">Error · {error}</div>}

      <div className="simulator-grid">
        {scenarios.map(s => (
          <div className="sim-card" key={s.id}>
            <div className="sim-card__name">{s.name}</div>
            <div className="sim-card__desc">{s.description}</div>
            <button
              className="sim-card__btn"
              onClick={() => runScenario(s.id)}
              disabled={loading === s.id}
            >
              {loading === s.id ? 'Scoring…' : 'Generate Order'}
            </button>
          </div>
        ))}
      </div>

      {lastResult && (
        <div className="sim-result fade-in" key={lastResult.order_id}>
          <div className={`sim-result__score ${scoreClass(lastResult.risk_score)}`}>
            {lastResult.risk_score.toFixed(0)}
          </div>
          <div>
            <div className="sim-result__decision">
              {lastResult.decision.replace(/_/g, ' ')} · {lastResult.scenario.replace(/_/g, ' ')}
            </div>
            <div className="sim-result__order">
              {lastResult.order_id}
              {lastResult.requires_review && (
                <Link
                  to={`/order/${lastResult.order_id}`}
                  style={{
                    marginLeft: '1rem',
                    color: 'var(--signal-paper)',
                    fontFamily: 'var(--font-body)',
                    fontSize: '0.85rem',
                    textDecoration: 'underline',
                  }}
                >
                  Open dossier →
                </Link>
              )}
            </div>
            <div className="sim-result__reasons">
              {lastResult.reasons.slice(0, 4).map((r, i) => (
                <div className="sim-result__reason" key={i}>
                  <span style={{
                    color: r.direction === 'up' ? 'var(--signal-red)' : 'var(--signal-green)',
                    fontFamily: 'var(--font-mono)',
                    marginRight: '0.5rem'
                  }}>
                    {r.direction === 'up' ? '↑' : '↓'}
                  </span>
                  {r.text}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
