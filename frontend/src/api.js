// Thin API client for the SCS-RG backend. Token is kept in localStorage so a
// browser refresh/reconnect keeps the session (and re-fetches fresh state).

let token = localStorage.getItem('scsrg_token') || null
let role = localStorage.getItem('scsrg_role') || null
let username = localStorage.getItem('scsrg_user') || null

export function getAuth() { return { token, role, username } }

export async function login(u, p) {
  const r = await fetch('/api/auth/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: u, password: p }),
  })
  if (!r.ok) throw new Error('Invalid credentials')
  const d = await r.json()
  token = d.access_token; role = d.role; username = d.username
  localStorage.setItem('scsrg_token', token)
  localStorage.setItem('scsrg_role', role)
  localStorage.setItem('scsrg_user', username)
  return d
}

export function logout() {
  token = role = username = null
  localStorage.removeItem('scsrg_token')
  localStorage.removeItem('scsrg_role')
  localStorage.removeItem('scsrg_user')
}

async function req(path, opts = {}) {
  const headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) }
  if (token) headers['Authorization'] = `Bearer ${token}`
  const r = await fetch(path, { ...opts, headers })
  if (r.status === 401) { logout(); throw new Error('unauthorized') }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText)
  return r.json()
}

export const api = {
  zones: () => req('/api/zones'),
  incidents: (q = '') => req('/api/incidents' + (q ? `?${q}` : '')),
  incident: (id) => req(`/api/incidents/${id}`),
  ack: (id) => req(`/api/incidents/${id}/ack`, { method: 'POST' }),
  override: (zone_key, action, reason) =>
    req('/api/admin/override', { method: 'POST', body: JSON.stringify({ zone_key, action, reason }) }),
  health: () => req('/api/admin/health'),
  report: (text) => req('/api/report', { method: 'POST', body: JSON.stringify({ text }) }),
}

// WebSocket for live pushes (TC12a). Auto-reconnects; onMessage gets snapshots.
export function connectWS(onSnapshot, onStatus) {
  let ws, closed = false
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  function open() {
    // token travels as a query param — WebSockets can't carry an auth header
    const qs = token ? `?token=${encodeURIComponent(token)}` : ''
    ws = new WebSocket(`${proto}://${location.host}/ws${qs}`)
    ws.onopen = () => onStatus && onStatus(true)
    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data)
      if (msg.type === 'snapshot') onSnapshot(msg.data)
    }
    ws.onclose = () => { onStatus && onStatus(false); if (!closed) setTimeout(open, 1500) }
    ws.onerror = () => ws.close()
  }
  open()
  return () => { closed = true; ws && ws.close() }
}
