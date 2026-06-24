import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'

function scoreClass(score) {
  if (score >= 85) return 'score-redline'
  if (score >= 65) return 'score-high'
  if (score >= 40) return 'score-medium'
  return 'score-low'
}

// What the model recommended at scoring time
function decisionBadge(decision) {
  const map = {
    auto_approve: { label: 'Auto-Approve', color: 'var(--signal-green)' },
    soft_intervention: { label: 'Soft Action', color: 'var(--signal-amber)' },
    manual_review: { label: 'Flag for Review', color: 'var(--signal-paper)' },
    auto_block: { label: 'Auto-Block', color: 'var(--signal-red)' },
  }
  return map[decision] || { label: decision, color: 'var(--fg-muted)' }
}

// The final outcome — what actually happened
function statusBadge(status, reviewerAction) {
  // If a reviewer acted, show that. Otherwise show the system status.
  if (reviewerAction) {
    const map = {
      approve: { label: 'Approved', color: 'var(--signal-green)' },
      approve_prepaid: { label: 'Prepaid Only', color: 'var(--signal-blue)' },
      request_verification: { label: 'Verifying', color: 'var(--signal-amber)' },
      reject: { label: 'Rejected', color: 'var(--signal-red)' },
    }
    return map[reviewerAction] || { label: reviewerAction, color: 'var(--fg-muted)' }
  }
  const map = {
    approved: { label: 'Approved', color: 'var(--signal-green)' },
    approved_with_intervention: { label: 'Soft Approved', color: 'var(--signal-amber)' },
    pending: { label: 'Pending', color: 'var(--signal-paper)' },
    blocked: { label: 'Blocked', color: 'var(--signal-red)' },
  }
  return map[status] || { label: status, color: 'var(--fg-muted)' }
}

function formatTime(iso) {
  const d = new Date(iso)
  const now = new Date()
  const diffMs = now - d
  const diffMin = Math.floor(diffMs / 60000)
  if (diffMin < 1) return 'just now'
  if (diffMin < 60) return `${diffMin}m ago`
  const diffHr = Math.floor(diffMin / 60)
  if (diffHr < 24) return `${diffHr}h ago`
  return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })
}
function patternBadge(pattern) {
  const map = {
    device_ring:     { label: 'Device Ring',  color: 'var(--signal-red)' },
    address_ring:    { label: 'Address Ring', color: 'var(--signal-red)' },
    bot_behavior:    { label: 'Bot-like',     color: 'var(--signal-amber)' },
    rto_habitual:    { label: 'RTO Habit',    color: 'var(--signal-amber)' },
    geographic_risk: { label: 'Geo Risk',     color: 'var(--signal-paper)' },
    multi_factor:    { label: 'Multi-Factor', color: 'var(--signal-paper)' },
    other:           { label: 'Other',        color: 'var(--fg-muted)' },
  }
  return map[pattern] || { label: pattern || '—', color: 'var(--fg-muted)' }
}

export default function AllOrders() {
  const [orders, setOrders] = useState(null)
  const [filter, setFilter] = useState('all')
  const [patternFilter, setPatternFilter] = useState('all')
  const [error, setError] = useState(null)

  const load = async () => {
    try {
      const data = await api.allOrders({
        decision: filter,
        pattern: patternFilter,
        limit: 500,
      })
      setOrders(data)
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => {
    load()
  }, [filter, patternFilter])

  const filters = [
    { id: 'all', label: 'All Orders' },
    { id: 'auto_approve', label: 'Auto-Approved' },
    { id: 'soft_intervention', label: 'Soft Intervention' },
    { id: 'manual_review', label: 'Manual Review' },
    { id: 'auto_block', label: 'Auto-Blocked' },
  ]

  if (error) return <div className="empty">Cannot load orders · {error}</div>

  const gridCols = '80px 1fr 130px 140px 130px 100px 90px 130px 90px'
  return (
    <div className="fade-in">
      <div className="page-header">
        <h1 className="page-header__title">Audit Log</h1>
        <div className="page-header__meta">
          {orders ? `${orders.length} orders shown` : 'loading…'}
        </div>
      </div>

      {/* Filter tabs */}
      <div style={{ display: 'flex', gap: '1px', marginBottom: '2rem', background: 'var(--border-subtle)', border: '1px solid var(--border-subtle)' }}>
        {filters.map(f => (
          <button
            key={f.id}
            onClick={() => setFilter(f.id)}
            style={{
              flex: 1,
              background: filter === f.id ? 'var(--bg-card-hover)' : 'var(--bg-card)',
              color: filter === f.id ? 'var(--signal-paper)' : 'var(--fg-secondary)',
              border: 'none',
              borderBottom: filter === f.id ? '2px solid var(--signal-paper)' : '2px solid transparent',
              padding: '0.875rem',
              fontFamily: 'var(--font-mono)',
              fontSize: '0.7rem',
              letterSpacing: '0.15em',
              textTransform: 'uppercase',
              cursor: 'pointer',
              transition: 'all 150ms',
            }}
          >
            {f.label}
          </button>
        ))}
      </div>
      {/* Pattern filter dropdown */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '2rem' }}>
        <label style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', letterSpacing: '0.15em', color: 'var(--fg-muted)', textTransform: 'uppercase' }}>
          Fraud pattern:
        </label>
        <select
          value={patternFilter}
          onChange={(e) => setPatternFilter(e.target.value)}
          style={{
            padding: '0.5rem 0.75rem',
            background: 'var(--bg-card)',
            border: '1px solid var(--border-subtle)',
            color: 'var(--fg-primary)',
            fontFamily: 'var(--font-mono)',
            fontSize: '0.8rem',
            cursor: 'pointer',
            minWidth: '220px',
          }}
        >
          <option value="all">All patterns</option>
          <option value="device_ring">Device Ring</option>
          <option value="address_ring">Address Ring</option>
          <option value="bot_behavior">Bot-like Behavior</option>
          <option value="rto_habitual">RTO Habitual</option>
          <option value="geographic_risk">Geographic Risk</option>
          <option value="multi_factor">Multi-Factor Risk</option>
          <option value="other">Other / Unclassified</option>
        </select>
        {patternFilter !== 'all' && (
          <button
            onClick={() => setPatternFilter('all')}
            style={{
              background: 'transparent',
              border: '1px solid var(--border-subtle)',
              color: 'var(--fg-muted)',
              padding: '0.4rem 0.75rem',
              fontFamily: 'var(--font-mono)',
              fontSize: '0.7rem',
              letterSpacing: '0.1em',
              cursor: 'pointer',
            }}
          >
            CLEAR
          </button>
        )}
      </div>

      {orders == null ? (
        <div className="loading">Loading orders…</div>
      ) : orders.length === 0 ? (
        <div className="empty">No orders match this filter.</div>
      ) : (
        <div className="queue">
          <div className="queue__row queue__row--header" style={{ gridTemplateColumns: gridCols }}>
            <div>Score</div>
            <div>Top finding</div>
            <div>Pattern</div>
            <div>Model said</div>
            <div>Final outcome</div>
            <div>Value</div>
            <div>Payment</div>
            <div>Order ID</div>
            <div>Time</div>
          </div>
          {orders.map(o => {
            const dBadge = decisionBadge(o.decision)
            const sBadge = statusBadge(o.status, o.reviewer_action)
            const wasOverridden = o.reviewer_action && (
              (o.decision === 'manual_review' && o.reviewer_action === 'approve') ||
              (o.decision === 'auto_block' && o.reviewer_action === 'approve')
            )
            return (
              <Link
                key={o.order_id}
                to={`/order/${o.order_id}`}
                className="queue__row"
                style={{ gridTemplateColumns: gridCols }}
              >
                <div className={`queue__score ${scoreClass(o.risk_score)}`}>{o.risk_score.toFixed(0)}</div>
                <div className="queue__top-reason">{o.top_reason}</div>
                <div>
                  {(() => {
                    const pBadge = patternBadge(o.pattern)
                    return (
                      <span style={{
                        fontFamily: 'var(--font-mono)',
                        fontSize: '0.6rem',
                        textTransform: 'uppercase',
                        letterSpacing: '0.08em',
                        color: pBadge.color,
                        padding: '0.2rem 0.4rem',
                        border: `1px solid ${pBadge.color}`,
                        display: 'inline-block',
                        whiteSpace: 'nowrap',
                      }}>
                        {pBadge.label}
                      </span>
                    )
                  })()}
                </div>
                <div>
                  <span style={{
                    fontFamily: 'var(--font-mono)',
                    fontSize: '0.65rem',
                    textTransform: 'uppercase',
                    letterSpacing: '0.1em',
                    color: dBadge.color,
                    padding: '0.25rem 0.5rem',
                    border: `1px solid ${dBadge.color}`,
                    display: 'inline-block',
                  }}>
                    {dBadge.label}
                  </span>
                </div>
                <div>
                  <span style={{
                    fontFamily: 'var(--font-mono)',
                    fontSize: '0.65rem',
                    textTransform: 'uppercase',
                    letterSpacing: '0.1em',
                    color: sBadge.color,
                    padding: '0.25rem 0.5rem',
                    border: `1px solid ${sBadge.color}`,
                    background: o.reviewer_action ? 'rgba(255,255,255,0.03)' : 'transparent',
                    display: 'inline-block',
                  }}>
                    {sBadge.label}
                    {wasOverridden && <span style={{ marginLeft: '0.3rem', opacity: 0.7 }}>↻</span>}
                  </span>
                </div>
                <div className="queue__value">₹{o.order_value_inr.toLocaleString('en-IN')}</div>
                <div>
                  <span className={`queue__payment ${o.payment_method === 'COD' ? 'queue__payment--cod' : ''}`}>
                    {o.payment_method}
                  </span>
                </div>
                <div className="queue__id">{o.order_id.slice(-12)}</div>
                <div className="queue__time">{formatTime(o.created_at)}</div>
              </Link>
            )
          })}
        </div>
      )}
    </div>
  )
}