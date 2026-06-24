import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'

function scoreClass(score) {
  if (score >= 85) return 'score-redline'
  if (score >= 65) return 'score-high'
  if (score >= 40) return 'score-medium'
  return 'score-low'
}

function formatTime(iso) {
  const d = new Date(iso)
  return d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })
}

export default function ReviewQueue() {
  const [queue, setQueue] = useState(null)
  const [stats, setStats] = useState(null)
  const [error, setError] = useState(null)

  const load = async () => {
    try {
      const [q, s] = await Promise.all([api.queue(50), api.stats()])
      setQueue(q)
      setStats(s)
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    load()
    const interval = setInterval(load, 10000)  // refresh every 10s
    return () => clearInterval(interval)
  }, [])

  if (error) return <div className="empty">Cannot reach API · {error}</div>
  if (!queue || !stats) return <div className="loading">Loading dossiers…</div>

  return (
    <div className="fade-in">
      <div className="page-header">
        <h1 className="page-header__title">Review Queue</h1>
        <div className="page-header__meta">{queue.length} pending · auto-refresh 10s</div>
      </div>

      <div className="stats-strip">
        <div className="stat">
          <div className="stat__label">Total scored</div>
          <div className="stat__value">{stats.total_orders_today}</div>
        </div>
        <div className="stat">
          <div className="stat__label">Auto-approved</div>
          <div className="stat__value">{stats.auto_approved}</div>
        </div>
        <div className="stat">
          <div className="stat__label">Flagged</div>
          <div className="stat__value stat__value--warn">{stats.flagged_for_review}</div>
        </div>
        <div className="stat">
          <div className="stat__label">Pending review</div>
          <div className="stat__value stat__value--alert">{stats.pending_review}</div>
        </div>
        <div className="stat">
          <div className="stat__label">Avg risk score</div>
          <div className="stat__value">{stats.avg_risk_score.toFixed(1)}</div>
        </div>
      </div>

      {queue.length === 0 ? (
        <div className="empty">No pending dossiers. Visit the Simulator to generate one.</div>
      ) : (
        <div className="queue">
          <div className="queue__row queue__row--header">
            <div>Score</div>
            <div>Top finding</div>
            <div>Order value</div>
            <div>Payment</div>
            <div>Order ID</div>
            <div>Time</div>
          </div>
          {queue.map(o => (
            <Link key={o.order_id} to={`/order/${o.order_id}`} className="queue__row">
              <div className={`queue__score ${scoreClass(o.risk_score)}`}>{o.risk_score.toFixed(0)}</div>
              <div className="queue__top-reason">{o.top_reason}</div>
              <div className="queue__value">₹{o.order_value_inr.toLocaleString('en-IN')}</div>
              <div>
                <span className={`queue__payment ${o.payment_method === 'COD' ? 'queue__payment--cod' : ''}`}>
                  {o.payment_method}
                </span>
              </div>
              <div className="queue__id">{o.order_id.slice(-12)}</div>
              <div className="queue__time">{formatTime(o.created_at)}</div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
