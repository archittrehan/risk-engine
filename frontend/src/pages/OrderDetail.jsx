import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { api } from '../api.js'

function scoreClass(score) {
  if (score >= 85) return 'score-redline'
  if (score >= 65) return 'score-high'
  if (score >= 40) return 'score-medium'
  return 'score-low'
}

function scoreLabel(score) {
  if (score >= 85) return 'REDLINE — AUTO-BLOCK'
  if (score >= 65) return 'HIGH — MANUAL REVIEW'
  if (score >= 40) return 'MEDIUM — INTERVENTION'
  return 'LOW — AUTO-APPROVE'
}

function ReasonRow({ reason }) {
  return (
    <div className="reason">
      <div className={`reason__arrow reason__arrow--${reason.direction}`}>
        {reason.direction === 'up' ? '↑' : '↓'}
      </div>
      <div className="reason__text">{reason.text}</div>
      <div className="reason__meta">
        <span className={`reason__confidence reason__confidence--${reason.confidence}`}>
          {reason.confidence}
        </span>
        <span className="reason__impact">{reason.impact >= 0 ? '+' : ''}{reason.impact.toFixed(2)}</span>
      </div>
    </div>
  )
}

function Bucket({ kind, title, subtitle, signals }) {
  return (
    <div className="bucket">
      <div className={`bucket__head bucket__head--${kind}`}>
        <span className={`bucket__icon bucket__icon--${kind}`}>{title.charAt(0)}</span>
        <span className="bucket__title">{title}</span>
        <span className="bucket__subtitle">{subtitle}</span>
      </div>
      <div className="bucket__body">
        {signals.length === 0 ? (
          <div className="bucket__empty">No notable signals in this bucket.</div>
        ) : (
          signals.map((s, i) => <ReasonRow key={i} reason={s} />)
        )}
      </div>
    </div>
  )
}

export default function OrderDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [order, setOrder] = useState(null)
  const [action, setAction] = useState(null)
  const [notes, setNotes] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    api.orderDetail(id).then(setOrder).catch(e => setError(e.message))
  }, [id])

  if (error) return <div className="empty">Cannot load order · {error}</div>
  if (!order) return <div className="loading">Opening dossier…</div>

  const submitDecision = async () => {
    if (!action) return
    setSubmitting(true)
    try {
      await api.decide(id, {
        order_id: id,
        reviewer_id: 'reviewer_001',
        action,
        notes: notes.trim() || null,
      })
      navigate('/')
    } catch (e) {
      setError(e.message)
      setSubmitting(false)
    }
  }

  const createdAt = new Date(order.created_at).toLocaleString('en-IN', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'
  })

  return (
    <div className="fade-in">
      <div className="page-header">
        <h1 className="page-header__title">Dossier</h1>
        <div className="page-header__meta">
          <span style={{ color: 'var(--signal-paper)' }}>{order.order_id}</span> · Filed {createdAt}
        </div>
      </div>

      <div className="detail-grid">
        <div className="detail-main">
          <div className="case-hero">
            <div className="case-hero__grid">
              <div className="case-score">
                <div className={`case-score__number ${scoreClass(order.risk_score)}`}>
                  {order.risk_score.toFixed(0)}
                </div>
                <div className="case-score__scale">RISK / 100</div>
                <div className={`case-score__label ${scoreClass(order.risk_score)}`}>
                  {scoreLabel(order.risk_score)}
                </div>
              </div>
              <div className="case-meta">
                <div className="case-meta__item">
                  <div className="case-meta__label">Account</div>
                  <div className="case-meta__value case-meta__value--mono">{order.account_id}</div>
                </div>
                <div className="case-meta__item">
                  <div className="case-meta__label">Order Value</div>
                  <div className="case-meta__value">₹{order.order_value_inr.toLocaleString('en-IN')}</div>
                </div>
                <div className="case-meta__item">
                  <div className="case-meta__label">Payment Method</div>
                  <div className="case-meta__value">{order.payment_method}</div>
                </div>
                <div className="case-meta__item">
                  <div className="case-meta__label">Account Age</div>
                  <div className="case-meta__value">{order.account_age_days} days</div>
                </div>
                <div className="case-meta__item">
                  <div className="case-meta__label">Decision Tier</div>
                  <div className="case-meta__value" style={{ textTransform: 'capitalize' }}>
                    {order.decision.replace(/_/g, ' ')}
                  </div>
                </div>
                <div className="case-meta__item">
                  <div className="case-meta__label">Pincode</div>
                  <div className="case-meta__value case-meta__value--mono">
                    {order.pincode || '—'}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Evidence buckets */}
          <Bucket kind="who" title="Who" subtitle="Identity signals" signals={order.who_signals} />
          <Bucket kind="where" title="Where" subtitle="Geographic signals" signals={order.where_signals} />
          <Bucket kind="how" title="How" subtitle="Behavioral & network signals" signals={order.how_signals} />
        </div>

        <aside className="sidebar">
          <section className="panel">
            <div className="panel__head">Reviewer Action</div>
            <div className="panel__body">
              <div className="action-list">
                <button
                  className={`action-btn action-btn--approve ${action === 'approve' ? 'action-btn--selected' : ''}`}
                  onClick={() => setAction('approve')}
                >
                  <span>Approve</span>
                  <span className="action-btn__hint">trust user</span>
                </button>
                <button
                  className={`action-btn action-btn--prepaid ${action === 'approve_prepaid' ? 'action-btn--selected' : ''}`}
                  onClick={() => setAction('approve_prepaid')}
                >
                  <span>Approve · Prepaid only</span>
                  <span className="action-btn__hint">no CoD</span>
                </button>
                <button
                  className={`action-btn action-btn--verify ${action === 'request_verification' ? 'action-btn--selected' : ''}`}
                  onClick={() => setAction('request_verification')}
                >
                  <span>Request Verification</span>
                  <span className="action-btn__hint">4-hr SLA</span>
                </button>
                <button
                  className={`action-btn action-btn--reject ${action === 'reject' ? 'action-btn--selected' : ''}`}
                  onClick={() => setAction('reject')}
                >
                  <span>Reject &amp; Block</span>
                  <span className="action-btn__hint">confirmed fraud</span>
                </button>
              </div>

              <textarea
                className="notes-textarea"
                placeholder="Reviewer notes (required for override) — what led to this decision?"
                value={notes}
                onChange={e => setNotes(e.target.value)}
              />

              <button
                className="submit-btn"
                onClick={submitDecision}
                disabled={!action || submitting}
              >
                {submitting ? 'Recording…' : 'Submit Decision'}
              </button>
            </div>
          </section>

          <section className="panel">
            <div className="panel__head">Profile Facts</div>
            <div className="panel__body facts">
              <div className="fact">
                <span className="fact__label">Email Verified</span>
                <span className={`fact__value ${order.email_verified ? '' : 'fact__value--warn'}`}>
                  {order.email_verified ? 'yes' : 'no'}
                </span>
              </div>
              <div className="fact">
                <span className="fact__label">Phone Verified</span>
                <span className={`fact__value ${order.phone_verified ? '' : 'fact__value--warn'}`}>
                  {order.phone_verified ? 'yes' : 'no'}
                </span>
              </div>
              <div className="fact">
                <span className="fact__label">Prior Orders</span>
                <span className="fact__value">{order.prior_orders}</span>
              </div>
              <div className="fact">
                <span className="fact__label">Prior RTO Rate</span>
                <span className={`fact__value ${order.prior_rto_rate > 0.3 ? 'fact__value--alert' : ''}`}>
                  {(order.prior_rto_rate * 100).toFixed(0)}%
                </span>
              </div>
              <div className="fact">
                <span className="fact__label">Device Accounts</span>
                <span className={`fact__value ${order.device_unique_accounts >= 4 ? 'fact__value--alert' : ''}`}>
                  {order.device_unique_accounts}
                </span>
              </div>
              <div className="fact">
                <span className="fact__label">Address Accounts</span>
                <span className={`fact__value ${order.address_unique_accounts >= 5 ? 'fact__value--alert' : ''}`}>
                  {order.address_unique_accounts}
                </span>
              </div>
              <div className="fact">
                <span className="fact__label">Pincode RTO Rate</span>
                <span className={`fact__value ${order.pincode_rto_rate > 0.25 ? 'fact__value--warn' : ''}`}>
                  {order.pincode_rto_rate != null ? `${(order.pincode_rto_rate * 100).toFixed(0)}%` : '—'}
                </span>
              </div>
              <div className="fact">
                <span className="fact__label">CoD Allowed</span>
                <span className={`fact__value ${!order.cod_allowed ? 'fact__value--alert' : ''}`}>
                  {order.cod_allowed ? 'yes' : 'blocked'}
                </span>
              </div>
              <div className="fact">
                <span className="fact__label">CoD Limit</span>
                <span className="fact__value">₹{order.cod_limit_inr.toLocaleString('en-IN')}</span>
              </div>
            </div>
          </section>
        </aside>
      </div>
    </div>
  )
}
