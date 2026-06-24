import { useEffect, useState, useMemo } from 'react'
import { api } from '../api.js'

// ============================================================
// SCORE BAND BAD RATES (measured from test set, 100K orders)
// These rates are FIXED — model only routes orders, doesn't
// change which ones are truly bad.
// ============================================================
const SCORE_BAND_RATES = [
  { min: 0,  max: 30,  fraud: 0.0085, rto: 0.110 },
  { min: 30, max: 35,  fraud: 0.0059, rto: 0.096 },
  { min: 35, max: 40,  fraud: 0.0062, rto: 0.084 },
  { min: 40, max: 45,  fraud: 0.0060, rto: 0.093 },
  { min: 45, max: 50,  fraud: 0.0107, rto: 0.114 },
  { min: 50, max: 55,  fraud: 0.0118, rto: 0.130 },
  { min: 55, max: 60,  fraud: 0.0137, rto: 0.164 },
  { min: 60, max: 65,  fraud: 0.0236, rto: 0.194 },
  { min: 65, max: 70,  fraud: 0.0292, rto: 0.227 },
  { min: 70, max: 80,  fraud: 0.0331, rto: 0.339 },
  { min: 80, max: 85,  fraud: 0.0553, rto: 0.468 },
  { min: 85, max: 101, fraud: 0.4220, rto: 0.562 },
]

function getBandRates(score) {
  for (const band of SCORE_BAND_RATES) {
    if (score >= band.min && score < band.max) return band
  }
  return SCORE_BAND_RATES[SCORE_BAND_RATES.length - 1]
}

const COST_PER_RTO = 400
const COST_LTV = 8000
const COST_MANUAL_REVIEW = 13

// Tier action effectiveness (assumptions)
const SOFT_FRAUD_REDUCTION = 0.10
const SOFT_RTO_REDUCTION = 0.20
const REVIEWER_CATCH_RATE = 0.85

const COD_DROPOFF_SOFT = 0.25
const COD_DROPOFF_REVIEW = 0.10

const TIER_META = {
  auto_approve:      { label: 'Auto-Approve',      color: 'var(--signal-green)',     desc: 'cleared with no human touch' },
  soft_intervention: { label: 'Soft Intervention', color: 'var(--signal-amber)',     desc: 'approved with friction' },
  manual_review:     { label: 'Manual Review',     color: 'var(--signal-paper)',     desc: 'sent to reviewer queue' },
  auto_block:        { label: 'Auto-Block',        color: 'var(--signal-red)',       desc: 'rejected outright' },
}
const TIER_ORDER = ['auto_approve', 'soft_intervention', 'manual_review', 'auto_block']

function histColor(bucket) {
  if (bucket >= 85) return 'var(--signal-red)'
  if (bucket >= 65) return 'var(--signal-amber)'
  if (bucket >= 35) return 'var(--signal-paper-dim)'
  return 'var(--signal-green)'
}

function formatINR(n) {
  const num = Number(n || 0)
  const abs = Math.abs(Math.round(num))
  const sign = num < 0 ? '-' : ''
  return sign + '₹' + abs.toLocaleString('en-IN')
}

function classifyOrder(score, t) {
  if (score < t.softCutoff) return 'auto_approve'
  if (score < t.reviewCutoff) return 'soft_intervention'
  if (score < t.blockCutoff) return 'manual_review'
  return 'auto_block'
}
function PincodeTable() {
  const [pincodes, setPincodes] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api.pincodeRisk(20)
      .then(setPincodes)
      .catch(e => setError(e.message))
  }, [])

  if (error) return <div className="empty">Cannot load pincodes · {error}</div>
  if (!pincodes) return <div className="loading">Loading pincodes…</div>

  const fraudColor = (rate) => {
    if (rate >= 0.12) return 'var(--signal-red)'
    if (rate >= 0.08) return 'var(--signal-amber)'
    if (rate >= 0.04) return 'var(--signal-paper-dim)'
    return 'var(--signal-green)'
  }

  const tierColor = (tier) => {
    if (tier === 4) return 'var(--signal-red)'
    if (tier === 3) return 'var(--signal-amber)'
    if (tier === 2) return 'var(--signal-paper)'
    return 'var(--signal-green)'
  }

  return (
    <div style={{ border: '1px solid var(--border-subtle)', background: 'var(--bg-card)', marginBottom: '2rem' }}>
      <div style={{ padding: '0.75rem 1.5rem', borderBottom: '1px solid var(--border-subtle)',
        display: 'grid', gridTemplateColumns: '0.4fr 1fr 0.6fr 1fr 1fr 1fr', gap: '0.75rem',
        fontFamily: 'var(--font-mono)', fontSize: '0.65rem', letterSpacing: '0.1em', color: 'var(--fg-muted)' }}>
        <div>#</div>
        <div>PINCODE</div>
        <div>TIER</div>
        <div style={{ textAlign: 'right' }}>FRAUD RATE</div>
        <div style={{ textAlign: 'right' }}>RTO RATE</div>
        <div style={{ textAlign: 'right' }}>VOLUME (30D)</div>
      </div>
      {pincodes.map((p, i) => (
        <div key={p.pincode} style={{
          padding: '0.75rem 1.5rem',
          borderBottom: i < pincodes.length - 1 ? '1px solid var(--border-subtle)' : 'none',
          display: 'grid', gridTemplateColumns: '0.4fr 1fr 0.6fr 1fr 1fr 1fr', gap: '0.75rem',
          alignItems: 'center', fontSize: '0.85rem'
        }}>
          <div style={{ fontFamily: 'var(--font-mono)', color: 'var(--fg-muted)' }}>{i + 1}</div>
          <div style={{ fontFamily: 'var(--font-mono)', color: 'var(--fg-primary)', fontWeight: 600 }}>{p.pincode}</div>
          <div style={{ fontFamily: 'var(--font-mono)', color: tierColor(p.tier), fontWeight: 600 }}>T{p.tier}</div>
          <div style={{ textAlign: 'right', fontFamily: 'var(--font-mono)', color: fraudColor(p.fraud_rate), fontWeight: 600 }}>
            {(p.fraud_rate * 100).toFixed(2)}%
          </div>
          <div style={{ textAlign: 'right', fontFamily: 'var(--font-mono)', color: 'var(--fg-secondary)' }}>
            {(p.rto_rate * 100).toFixed(2)}%
          </div>
          <div style={{ textAlign: 'right', fontFamily: 'var(--font-mono)', color: 'var(--fg-muted)' }}>
            {p.volume_30d.toLocaleString('en-IN')}
          </div>
        </div>
      ))}
    </div>
  )
}
function FraudPatterns() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    api.fraudPatterns()
      .then(setData)
      .catch(e => setError(e.message))
  }, [])

  if (error) return <div className="empty">Cannot load patterns · {error}</div>
  if (!data) return <div className="loading">Loading patterns…</div>

  const severityColor = {
    'high':    'var(--signal-red)',
    'medium':  'var(--signal-amber)',
    'low_med': 'var(--signal-paper)',
    'low':     'var(--fg-muted)',
  }

  const severityLabel = {
    'high':    'HIGH',
    'medium':  'MED',
    'low_med': 'LOW-MED',
    'low':     'LOW',
  }

  const maxCount = Math.max(...data.patterns.map(p => p.count), 1)

  return (
    <div>
      <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.75rem', color: 'var(--fg-muted)', marginBottom: '1rem' }}>
        Analyzing {data.total_high_risk} orders with score ≥ 65
      </div>
      <div style={{ border: '1px solid var(--border-subtle)', background: 'var(--bg-card)', marginBottom: '2rem' }}>
        {data.patterns.map((p, i) => (
          <div key={p.key} style={{
            padding: '1.25rem 1.5rem',
            borderBottom: i < data.patterns.length - 1 ? '1px solid var(--border-subtle)' : 'none',
          }}>
            <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: '0.5rem' }}>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.75rem' }}>
                <span style={{ fontFamily: 'var(--font-display)', fontSize: '1.1rem', fontWeight: 700, color: severityColor[p.severity] }}>
                  {p.label}
                </span>
                <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.6rem', letterSpacing: '0.15em', color: severityColor[p.severity], border: `1px solid ${severityColor[p.severity]}`, padding: '0.1rem 0.4rem', borderRadius: '2px' }}>
                  {severityLabel[p.severity]}
                </span>
                <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--fg-muted)' }}>
                  {p.desc}
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '1rem' }}>
                <span style={{ fontFamily: 'var(--font-display)', fontSize: '1.5rem', fontWeight: 700, color: severityColor[p.severity], minWidth: '3rem', textAlign: 'right' }}>
                  {p.count}
                </span>
                <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.85rem', color: 'var(--fg-muted)', minWidth: '3.5rem', textAlign: 'right' }}>
                  {p.pct.toFixed(1)}%
                </span>
              </div>
            </div>
            <div style={{ height: '6px', background: 'var(--bg-base)', overflow: 'hidden', marginBottom: '0.5rem' }}>
              <div style={{ width: `${(p.count / maxCount) * 100}%`, height: '100%', background: severityColor[p.severity], transition: 'width 400ms ease-out' }} />
            </div>
            {p.sample_order_ids && p.sample_order_ids.length > 0 && (
              <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.65rem', color: 'var(--fg-muted)', marginTop: '0.5rem' }}>
                Sample orders: {p.sample_order_ids.slice(0, 3).join(' · ')}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
export default function Analytics() {
  const [rawOrders, setRawOrders] = useState(null)
  const [error, setError] = useState(null)

  const [softCutoff, setSoftCutoff] = useState(35)
  const [reviewCutoff, setReviewCutoff] = useState(65)
  const [blockCutoff, setBlockCutoff] = useState(85)

  const [pendingSoft, setPendingSoft] = useState(35)
  const [pendingReview, setPendingReview] = useState(65)
  const [pendingBlock, setPendingBlock] = useState(85)

  const load = async () => {
    try {
      const data = await api.rawOrders()
      setRawOrders(data)
    } catch (e) { setError(e.message) }
  }

  useEffect(() => {
    load()
    const interval = setInterval(load, 15000)
    return () => clearInterval(interval)
  }, [])

  const analytics = useMemo(() => {
    if (!rawOrders || rawOrders.length === 0) return null

    const t = { softCutoff, reviewCutoff, blockCutoff }
    const total = rawOrders.length

    // STEP 1: Per-order expected bad outcome costs (score-band based)
    const perOrder = rawOrders.map(o => {
      const rates = getBandRates(o.risk_score)
      return {
        ...o,
        expected_fraud_p: rates.fraud,
        expected_rto_p: rates.rto,
        expected_fraud_cost: rates.fraud * o.order_value_inr,
        expected_rto_cost: rates.rto * COST_PER_RTO,
      }
    })

    // STEP 2: Baseline (no model anywhere)
    const baseline_fraud = perOrder.reduce((s, o) => s + o.expected_fraud_cost, 0)
    const baseline_rto = perOrder.reduce((s, o) => s + o.expected_rto_cost, 0)
    const baseline_total = baseline_fraud + baseline_rto

    // STEP 3: With model — bucket + apply tier actions
    const tierBuckets = { auto_approve: [], soft_intervention: [], manual_review: [], auto_block: [] }
    for (const o of perOrder) {
      tierBuckets[classifyOrder(o.risk_score, t)].push(o)
    }

    const tiers = {}
    const financial = {}
    let totalModelCost = 0
    let totalFraudLeak = 0, totalRtoLeak = 0
    let totalReviewerCost = 0, totalFalseBlock = 0, totalConversionLoss = 0

    for (const tierName of TIER_ORDER) {
      const orders = tierBuckets[tierName]
      const n = orders.length
      const totalValue = orders.reduce((s, o) => s + o.order_value_inr, 0)
      const avgValue = n > 0 ? totalValue / n : 0
      const codOrders = orders.filter(o => o.payment_method === 'COD')
      const codCount = codOrders.length
      const codAvgValue = codCount > 0 ? codOrders.reduce((s, o) => s + o.order_value_inr, 0) / codCount : 0

      const expectedFraud = orders.reduce((s, o) => s + o.expected_fraud_cost, 0)
      const expectedRto = orders.reduce((s, o) => s + o.expected_rto_cost, 0)
      const expectedBad = expectedFraud + expectedRto

      tiers[tierName] = { count: n, avg_value: avgValue, total_value: totalValue, cod_count: codCount, cod_avg_value: codAvgValue }

      if (n === 0) {
        financial[tierName] = { expected_bad: 0, fraud_cost: 0, rto_cost: 0, reviewer_cost: 0, false_block_cost: 0, conversion_loss: 0, tier_cost: 0, tier_saving: 0 }
        continue
      }

      let actualFraudCost = 0, actualRtoCost = 0
      let reviewerCost = 0, falseBlockCost = 0, conversionLoss = 0

      if (tierName === 'auto_approve') {
        actualFraudCost = expectedFraud
        actualRtoCost = expectedRto
      } else if (tierName === 'soft_intervention') {
        actualFraudCost = expectedFraud * (1 - SOFT_FRAUD_REDUCTION)
        actualRtoCost = expectedRto * (1 - SOFT_RTO_REDUCTION)
        const dropouts = codCount * COD_DROPOFF_SOFT
        conversionLoss = dropouts * (codAvgValue + COST_LTV)
      } else if (tierName === 'manual_review') {
        actualFraudCost = expectedFraud * (1 - REVIEWER_CATCH_RATE)
        actualRtoCost = expectedRto * (1 - REVIEWER_CATCH_RATE)
        reviewerCost = n * COST_MANUAL_REVIEW
        const dropouts = codCount * COD_DROPOFF_REVIEW
        conversionLoss = dropouts * (codAvgValue + COST_LTV)
      } else if (tierName === 'auto_block') {
        // All bad caught; false blocks = orders that would've been clean
        const expectedBadOrders = orders.reduce((s, o) => s + (1 - (1 - o.expected_fraud_p) * (1 - o.expected_rto_p)), 0)
        const falseBlockCount = Math.max(0, n - expectedBadOrders)
        falseBlockCost = falseBlockCount * (avgValue + COST_LTV)
      }

      const tierCost = actualFraudCost + actualRtoCost + reviewerCost + falseBlockCost + conversionLoss
      const tierSaving = expectedBad - tierCost

      financial[tierName] = {
        expected_bad: expectedBad,
        fraud_cost: actualFraudCost,
        rto_cost: actualRtoCost,
        reviewer_cost: reviewerCost,
        false_block_cost: falseBlockCost,
        conversion_loss: conversionLoss,
        tier_cost: tierCost,
        tier_saving: tierSaving,
      }

      totalModelCost += tierCost
      totalFraudLeak += actualFraudCost
      totalRtoLeak += actualRtoCost
      totalReviewerCost += reviewerCost
      totalFalseBlock += falseBlockCost
      totalConversionLoss += conversionLoss
    }

    const businessSavings = baseline_total - totalModelCost

    const histBuckets = Array(10).fill(0).map((_, i) => ({ range: `${i*10}-${i*10+9}`, bucket: i*10, count: 0 }))
    for (const o of rawOrders) {
      const idx = Math.min(9, Math.floor(o.risk_score / 10))
      histBuckets[idx].count++
    }

    const paymentSplit = {}
    for (const o of rawOrders) {
      paymentSplit[o.payment_method] = (paymentSplit[o.payment_method] || 0) + 1
    }

    const avgScore = rawOrders.reduce((s, o) => s + o.risk_score, 0) / total

    return {
      total_orders: total, tiers, financial,
      histogram: histBuckets, payment_split: paymentSplit, avg_score: avgScore,
      summary: {
        baseline_cost: baseline_total,
        baseline_fraud, baseline_rto,
        model_cost: totalModelCost,
        model_fraud_leak: totalFraudLeak,
        model_rto_leak: totalRtoLeak,
        model_reviewer_cost: totalReviewerCost,
        model_false_blocks: totalFalseBlock,
        model_conversion_loss: totalConversionLoss,
        business_savings: businessSavings,
      },
    }
  }, [rawOrders, softCutoff, reviewCutoff, blockCutoff])

  const applyThresholds = () => {
    if (pendingSoft > pendingReview || pendingReview > pendingBlock) {
      alert('Invalid thresholds: Auto-Approve cannot exceed Manual Review, and Manual Review cannot exceed Auto-Block')
      return
    }
    setSoftCutoff(pendingSoft); setReviewCutoff(pendingReview); setBlockCutoff(pendingBlock)
  }
  const resetThresholds = () => {
    setPendingSoft(35); setPendingReview(65); setPendingBlock(85)
    setSoftCutoff(35); setReviewCutoff(65); setBlockCutoff(85)
  }

  if (error) return <div className="empty">Cannot load analytics · {error}</div>
  if (!rawOrders) return <div className="loading">Loading orders…</div>
  if (!analytics) return (
    <div className="fade-in">
      <div className="page-header"><h1 className="page-header__title">Analytics</h1></div>
      <div className="empty">No orders yet. Use the Simulator to generate some.</div>
    </div>
  )

  const { total_orders: total, tiers, financial, summary } = analytics
  const reviewCount = tiers.manual_review?.count || 0
  const blockCount = tiers.auto_block?.count || 0
  const reviewPct = ((reviewCount / total) * 100).toFixed(1)
  const autoHandledPct = (((total - reviewCount) / total) * 100).toFixed(1)
  const maxHist = Math.max(...analytics.histogram.map(h => h.count), 1)
  const maxTier = Math.max(...TIER_ORDER.map(t => tiers[t]?.count || 0), 1)
  const savings = summary.business_savings || 0
  const savingsPositive = savings >= 0
  const thresholdsModified = (softCutoff !== 35 || reviewCutoff !== 65 || blockCutoff !== 85)

  return (
    <div className="fade-in">
      <div className="page-header">
        <h1 className="page-header__title">Analytics</h1>
        <div className="page-header__meta">{total.toLocaleString('en-IN')} orders</div>
      </div>

      <div style={{ border: '1px solid var(--signal-paper-dim)', background: 'var(--bg-card)', padding: '1.25rem 1.5rem', marginBottom: '2rem' }}>
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: '0.75rem' }}>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', letterSpacing: '0.15em', color: 'var(--signal-paper)' }}>THRESHOLD SIMULATOR</div>
          {thresholdsModified && (
            <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--signal-amber)' }}>● MODIFIED FROM DEFAULT (35 / 65 / 85)</span>
          )}
        </div>
        <p style={{ fontSize: '0.8rem', color: 'var(--fg-muted)', marginBottom: '1rem', fontStyle: 'italic' }}>
          Adjust thresholds to see how tier boundaries impact business outcomes. Bad outcome rates are fixed per score band — the model only routes orders, it doesn't change which are truly bad.
        </p>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr) auto auto', gap: '1rem', alignItems: 'end' }}>
          <div>
            <label style={{ display: 'block', fontFamily: 'var(--font-mono)', fontSize: '0.7rem', letterSpacing: '0.05em', color: 'var(--signal-green)', marginBottom: '0.3rem' }}>Auto-Approve cutoff (S &lt; X)</label>
            <input type="number" min="0" max="100" value={pendingSoft} onChange={(e) => setPendingSoft(parseInt(e.target.value) || 0)} style={{ width: '100%', padding: '0.5rem 0.75rem', background: 'var(--bg-base)', border: '1px solid var(--border-subtle)', color: 'var(--fg-primary)', fontFamily: 'var(--font-mono)', fontSize: '1rem' }} />
          </div>
          <div>
            <label style={{ display: 'block', fontFamily: 'var(--font-mono)', fontSize: '0.7rem', letterSpacing: '0.05em', color: 'var(--signal-paper)', marginBottom: '0.3rem' }}>Manual Review starts at</label>
            <input type="number" min="0" max="100" value={pendingReview} onChange={(e) => setPendingReview(parseInt(e.target.value) || 0)} style={{ width: '100%', padding: '0.5rem 0.75rem', background: 'var(--bg-base)', border: '1px solid var(--border-subtle)', color: 'var(--fg-primary)', fontFamily: 'var(--font-mono)', fontSize: '1rem' }} />
          </div>
          <div>
            <label style={{ display: 'block', fontFamily: 'var(--font-mono)', fontSize: '0.7rem', letterSpacing: '0.05em', color: 'var(--signal-red)', marginBottom: '0.3rem' }}>Auto-Block starts at</label>
            <input type="number" min="0" max="100" value={pendingBlock} onChange={(e) => setPendingBlock(parseInt(e.target.value) || 0)} style={{ width: '100%', padding: '0.5rem 0.75rem', background: 'var(--bg-base)', border: '1px solid var(--border-subtle)', color: 'var(--fg-primary)', fontFamily: 'var(--font-mono)', fontSize: '1rem' }} />
          </div>
          <button onClick={applyThresholds} style={{ padding: '0.5rem 1.25rem', background: 'var(--signal-paper)', border: 'none', color: 'var(--bg-base)', fontFamily: 'var(--font-mono)', fontSize: '0.8rem', letterSpacing: '0.1em', cursor: 'pointer', fontWeight: 700 }}>APPLY</button>
          <button onClick={resetThresholds} style={{ padding: '0.5rem 1rem', background: 'transparent', border: '1px solid var(--border-subtle)', color: 'var(--fg-muted)', fontFamily: 'var(--font-mono)', fontSize: '0.75rem', letterSpacing: '0.1em', cursor: 'pointer' }}>RESET</button>
        </div>
        <div style={{ marginTop: '0.75rem', fontFamily: 'var(--font-mono)', fontSize: '0.75rem', color: 'var(--fg-secondary)' }}>
          Active: Auto-Approve &lt; <b>{softCutoff}</b> · Soft {softCutoff}-{reviewCutoff-1} · Manual Review {reviewCutoff}-{blockCutoff-1} · Auto-Block ≥ <b>{blockCutoff}</b>
        </div>
      </div>

      <div className="stats-strip" style={{ marginBottom: '2.5rem' }}>
        <div className="stat"><div className="stat__label">Total scored</div><div className="stat__value">{total.toLocaleString('en-IN')}</div></div>
        <div className="stat"><div className="stat__label">Avg risk score</div><div className="stat__value">{analytics.avg_score.toFixed(1)}</div></div>
        <div className="stat"><div className="stat__label">Auto-handled</div><div className="stat__value" style={{ color: 'var(--signal-green)' }}>{autoHandledPct}%</div></div>
        <div className="stat"><div className="stat__label">Need review</div><div className="stat__value stat__value--warn">{reviewPct}%</div></div>
        <div className="stat"><div className="stat__label">Auto-blocked</div><div className="stat__value stat__value--alert">{blockCount.toLocaleString('en-IN')}</div></div>
      </div>

      <h2 style={{ fontFamily: 'var(--font-display)', fontSize: '1.4rem', fontWeight: 600, marginBottom: '1.5rem', color: 'var(--fg-primary)' }}>Where orders land</h2>
      <div style={{ border: '1px solid var(--border-subtle)', background: 'var(--bg-card)', marginBottom: '2.5rem' }}>
        {TIER_ORDER.map((tierKey, i) => {
          const tier = tiers[tierKey] || { count: 0, avg_value: 0 }
          const meta = TIER_META[tierKey]
          const pct = ((tier.count / total) * 100)
          const barWidth = (tier.count / maxTier) * 100
          const range = tierKey === 'auto_approve' ? `S < ${softCutoff}` :
                       tierKey === 'soft_intervention' ? `S ${softCutoff}-${reviewCutoff-1}` :
                       tierKey === 'manual_review' ? `S ${reviewCutoff}-${blockCutoff-1}` : `S ≥ ${blockCutoff}`
          return (
            <div key={tierKey} style={{ padding: '1.25rem 1.5rem', borderBottom: i < TIER_ORDER.length - 1 ? '1px solid var(--border-subtle)' : 'none' }}>
              <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: '0.5rem' }}>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: '0.75rem' }}>
                  <span style={{ fontFamily: 'var(--font-display)', fontSize: '1.1rem', fontWeight: 700, color: meta.color }}>{meta.label}</span>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--fg-muted)', letterSpacing: '0.05em' }}>{range} · {meta.desc}</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: '1rem' }}>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.8rem', color: 'var(--fg-secondary)' }}>avg ₹{Number(tier.avg_value).toLocaleString('en-IN', {maximumFractionDigits:0})}</span>
                  <span style={{ fontFamily: 'var(--font-display)', fontSize: '1.5rem', fontWeight: 700, color: meta.color, minWidth: '3rem', textAlign: 'right' }}>{tier.count}</span>
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.85rem', color: 'var(--fg-muted)', minWidth: '3.5rem', textAlign: 'right' }}>{pct.toFixed(1)}%</span>
                </div>
              </div>
              <div style={{ height: '8px', background: 'var(--bg-base)', overflow: 'hidden' }}>
                <div style={{ width: `${barWidth}%`, height: '100%', background: meta.color, transition: 'width 400ms ease-out' }} />
              </div>
            </div>
          )
        })}
      </div>

      <h2 style={{ fontFamily: 'var(--font-display)', fontSize: '1.4rem', fontWeight: 600, marginBottom: '0.25rem', color: 'var(--fg-primary)' }}>Financial impact</h2>
      <p style={{ color: 'var(--fg-muted)', fontSize: '0.85rem', marginBottom: '1.5rem', fontStyle: 'italic' }}>
        Baseline = expected bad outcomes if model takes no action. Model cost = what actually happens with tier actions applied. Difference = business savings.
      </p>

      <div style={{ border: '1px solid var(--signal-paper-dim)', background: 'linear-gradient(180deg, var(--bg-card) 0%, var(--bg-base) 100%)', padding: '2rem', marginBottom: '2rem', display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '2rem' }}>
        <div>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', letterSpacing: '0.15em', color: 'var(--fg-muted)', marginBottom: '0.5rem' }}>BASELINE COST · NO MODEL</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '2rem', fontWeight: 700, color: 'var(--signal-red)' }}>{formatINR(summary.baseline_cost)}</div>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.72rem', color: 'var(--fg-muted)', marginTop: '0.4rem', lineHeight: '1.5' }}>
            fraud: {formatINR(summary.baseline_fraud)}<br/>RTO: {formatINR(summary.baseline_rto)}
          </div>
        </div>
        <div>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', letterSpacing: '0.15em', color: 'var(--fg-muted)', marginBottom: '0.5rem' }}>MODEL COST · ACTUAL</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '2rem', fontWeight: 700, color: 'var(--signal-amber)' }}>{formatINR(summary.model_cost)}</div>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.72rem', color: 'var(--fg-muted)', marginTop: '0.4rem', lineHeight: '1.5' }}>
            leakage: {formatINR(summary.model_fraud_leak + summary.model_rto_leak)}<br/>
            reviewer: {formatINR(summary.model_reviewer_cost)}<br/>
            false blocks: {formatINR(summary.model_false_blocks)}<br/>
            conversion loss: {formatINR(summary.model_conversion_loss)}
          </div>
        </div>
        <div>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', letterSpacing: '0.15em', color: 'var(--signal-paper)', marginBottom: '0.5rem' }}>{savingsPositive ? 'NET SAVINGS' : 'NET LOSS'}</div>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: '2rem', fontWeight: 700, color: savingsPositive ? 'var(--signal-green)' : 'var(--signal-red)' }}>
            {formatINR(savings)}
          </div>
          <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.72rem', color: 'var(--fg-muted)', marginTop: '0.4rem', lineHeight: '1.5' }}>
            on {total.toLocaleString('en-IN')} orders<br/>{total > 0 ? formatINR(savings / total) : '—'} per order
          </div>
        </div>
      </div>

      <div style={{ border: '1px solid var(--border-subtle)', background: 'var(--bg-card)', marginBottom: '2rem' }}>
        <div style={{ padding: '0.75rem 1.5rem', borderBottom: '1px solid var(--border-subtle)', display: 'grid', gridTemplateColumns: '1.4fr 1fr 1fr 1fr 1.2fr', gap: '0.75rem', fontFamily: 'var(--font-mono)', fontSize: '0.65rem', letterSpacing: '0.1em', color: 'var(--fg-muted)' }}>
          <div>TIER</div>
          <div style={{ textAlign: 'right' }}>EXPECTED BAD</div>
          <div style={{ textAlign: 'right' }}>ACTUAL COST</div>
          <div style={{ textAlign: 'right' }}>NET</div>
          <div style={{ textAlign: 'right' }}>BREAKDOWN</div>
        </div>
        {TIER_ORDER.map((tierKey, i) => {
          const meta = TIER_META[tierKey]
          const f = financial[tierKey] || {}
          const tier = tiers[tierKey] || {}
          const positive = (f.tier_saving || 0) >= 0
          const otherBreakdown = []
          if (f.reviewer_cost > 0) otherBreakdown.push(`reviewer ${formatINR(f.reviewer_cost)}`)
          if (f.false_block_cost > 0) otherBreakdown.push(`false blocks ${formatINR(f.false_block_cost)}`)
          if (f.conversion_loss > 0) otherBreakdown.push(`conv loss ${formatINR(f.conversion_loss)}`)
          const leakageStr = `leak ${formatINR(f.fraud_cost + f.rto_cost)}`
          return (
            <div key={tierKey} style={{ padding: '1rem 1.5rem', borderBottom: i < TIER_ORDER.length - 1 ? '1px solid var(--border-subtle)' : 'none', display: 'grid', gridTemplateColumns: '1.4fr 1fr 1fr 1fr 1.2fr', gap: '0.75rem', alignItems: 'center', fontSize: '0.85rem' }}>
              <div>
                <div style={{ fontFamily: 'var(--font-display)', fontWeight: 600, color: meta.color }}>{meta.label}</div>
                <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.65rem', color: 'var(--fg-muted)', marginTop: '0.15rem' }}>
                  {tier.count || 0} orders · {tier.cod_count || 0} CoD
                </div>
              </div>
              <div style={{ textAlign: 'right', fontFamily: 'var(--font-mono)', color: 'var(--signal-red-dim)' }}>{formatINR(f.expected_bad)}</div>
              <div style={{ textAlign: 'right', fontFamily: 'var(--font-mono)', color: 'var(--signal-amber)' }}>{formatINR(f.tier_cost)}</div>
              <div style={{ textAlign: 'right', fontFamily: 'var(--font-display)', fontSize: '1rem', fontWeight: 700, color: positive ? 'var(--signal-green)' : 'var(--signal-red)' }}>
                {positive && f.tier_saving > 0 ? '+' : ''}{formatINR(f.tier_saving)}
              </div>
              <div style={{ textAlign: 'right', fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--fg-muted)', lineHeight: '1.4' }}>
                {leakageStr}<br/>
                {otherBreakdown.length > 0 ? otherBreakdown.join(' · ') : '—'}
              </div>
            </div>
          )
        })}
      </div>

      <div style={{ border: '1px solid var(--border-subtle)', background: 'var(--bg-card)', padding: '1rem 1.5rem', marginBottom: '2.5rem', fontSize: '0.78rem', color: 'var(--fg-muted)', lineHeight: '1.6' }}>
        <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', letterSpacing: '0.1em', color: 'var(--signal-paper)', marginBottom: '0.5rem' }}>METHODOLOGY</div>
        Score-band bad rates measured from 100K test orders. Auto-Approve = no action (full expected cost). Soft Intervention = friction reduces fraud by {(SOFT_FRAUD_REDUCTION*100).toFixed(0)}%, RTO by {(SOFT_RTO_REDUCTION*100).toFixed(0)}%, with {(COD_DROPOFF_SOFT*100).toFixed(0)}% CoD customer dropoff. Manual Review = reviewer catches {(REVIEWER_CATCH_RATE*100).toFixed(0)}% of bad outcomes, with {(COD_DROPOFF_REVIEW*100).toFixed(0)}% SLA dropoff. Auto-Block = blocks all; false blocks cost order value + ₹{COST_LTV.toLocaleString('en-IN')} LTV. Drop-offs include current order revenue + LTV loss.
      </div>

      <h2 style={{ fontFamily: 'var(--font-display)', fontSize: '1.4rem', fontWeight: 600, marginBottom: '1.5rem', color: 'var(--fg-primary)' }}>Risk score distribution</h2>
      <div style={{ border: '1px solid var(--border-subtle)', background: 'var(--bg-card)', padding: '2rem 1.5rem 1.5rem', marginBottom: '2.5rem', display: 'flex', alignItems: 'flex-end', gap: '0.75rem', height: '260px' }}>
        {analytics.histogram.map((h) => {
          const heightPct = (h.count / maxHist) * 100
          return (
            <div key={h.bucket} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', height: '100%', justifyContent: 'flex-end' }}>
              <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.7rem', color: 'var(--fg-secondary)', marginBottom: '0.4rem' }}>{h.count}</span>
              <div style={{ width: '100%', height: `${heightPct}%`, minHeight: h.count > 0 ? '3px' : '0', background: histColor(h.bucket), transition: 'height 400ms ease-out' }} />
              <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.65rem', color: 'var(--fg-muted)', marginTop: '0.5rem', letterSpacing: '0.02em' }}>{h.range}</span>
            </div>
          )
        })}
      </div>
        <h2 style={{ fontFamily: 'var(--font-display)', fontSize: '1.4rem', fontWeight: 600, marginBottom: '0.25rem', color: 'var(--fg-primary)', marginTop: '2.5rem' }}>Fraud patterns</h2>
      <p style={{ color: 'var(--fg-muted)', fontSize: '0.85rem', marginBottom: '1.5rem', fontStyle: 'italic' }}>
        High-risk orders (score ≥ 65) grouped by primary fraud signal. Helps reviewer team prioritize investigations and identify systemic patterns.
      </p>
      <FraudPatterns />
      <h2 style={{ fontFamily: 'var(--font-display)', fontSize: '1.4rem', fontWeight: 600, marginBottom: '1.5rem', color: 'var(--fg-primary)' }}>Payment method mix</h2>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1px', background: 'var(--border-subtle)', border: '1px solid var(--border-subtle)', marginBottom: '2rem' }}>
        {Object.entries(analytics.payment_split).sort((a,b) => b[1]-a[1]).map(([method, count]) => (
          <div key={method} style={{ flex: '1 1 140px', background: 'var(--bg-card)', padding: '1rem 1.25rem' }}>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.65rem', letterSpacing: '0.15em', textTransform: 'uppercase', color: method === 'COD' ? 'var(--signal-red)' : 'var(--fg-muted)', marginBottom: '0.4rem' }}>{method}</div>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: '1.6rem', fontWeight: 600, color: 'var(--fg-primary)' }}>{count}</div>
            <div style={{ fontFamily: 'var(--font-mono)', fontSize: '0.75rem', color: 'var(--fg-muted)' }}>{((count / total) * 100).toFixed(1)}%</div>
          </div>
        ))}
      </div>

        <h2 style={{ fontFamily: 'var(--font-display)', fontSize: '1.4rem', fontWeight: 600, marginBottom: '0.25rem', color: 'var(--fg-primary)', marginTop: '2.5rem' }}>Top risky pincodes</h2>
      <p style={{ color: 'var(--fg-muted)', fontSize: '0.85rem', marginBottom: '1.5rem', fontStyle: 'italic' }}>
        Highest fraud-rate pincodes from training data (30-day rolling). Tier indicates city classification: T1 = metros, T4 = remote.
      </p>
      <PincodeTable />
    </div>
  )
}
