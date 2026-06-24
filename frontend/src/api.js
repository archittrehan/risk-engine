// Single API client. Uses Vite proxy in dev, real URL in production.
const BASE = import.meta.env.PROD ? 'http://localhost:8000' : '/api'

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })
  if (!res.ok) {
    const text = await res.text().catch(() => '')
    throw new Error(`API ${res.status}: ${text}`)
  }
  return res.json()
}

export const api = {
  health: () => request('/health'),
  queue: (limit = 100) => request(`/orders/queue?limit=${limit}`),
  allOrders: (filters = {}) => {
    const params = new URLSearchParams()
    if (filters.decision && filters.decision !== 'all') params.set('decision', filters.decision)
    if (filters.status && filters.status !== 'all') params.set('status', filters.status)
    if (filters.pattern && filters.pattern !== 'all') params.set('pattern', filters.pattern)
    if (filters.minScore != null) params.set('min_score', filters.minScore)
    if (filters.maxScore != null) params.set('max_score', filters.maxScore)
    if (filters.limit) params.set('limit', filters.limit)
    const qs = params.toString()
    return request(`/audit/orders${qs ? '?' + qs : ''}`)
  },
  analytics: () => request('/analytics'),
  rawOrders: () => request('/orders/raw'),
  pincodeRisk: (limit = 20) => request(`/analytics/pincodes?limit=${limit}`),
  fraudPatterns: () => request('/analytics/patterns'),
  orderDetail: (id) => request(`/orders/${id}`),
  decide: (id, body) => request(`/orders/${id}/decision`, { method: 'POST', body: JSON.stringify(body) }),
  stats: () => request('/stats'),
  simulate: (scenario) =>
    request(`/simulate/order${scenario ? `?scenario=${scenario}` : ''}`, { method: 'POST' }),
  scenarios: () => request('/simulate/scenarios'),
}