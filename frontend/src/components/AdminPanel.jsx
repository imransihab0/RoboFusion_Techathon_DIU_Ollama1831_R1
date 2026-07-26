import React, { useEffect, useState } from 'react'
import { api } from '../api.js'

// Admin-only view: manual override + system health (TC13). The backend also
// enforces the role, so a staff token calling these endpoints is rejected even
// if this component were somehow shown (TC13b).
export default function AdminPanel({ zones }) {
  const [health, setHealth] = useState(null)
  const [zoneKey, setZoneKey] = useState('')
  const [reason, setReason] = useState('')
  const [msg, setMsg] = useState('')

  async function loadHealth() { try { setHealth(await api.health()) } catch { } }
  useEffect(() => { loadHealth(); const t = setInterval(loadHealth, 4000); return () => clearInterval(t) }, [])
  useEffect(() => { if (!zoneKey && zones.length) setZoneKey(zones[0].zone_key) }, [zones])

  async function override(action) {
    try {
      const r = await api.override(zoneKey, action, reason)
      setMsg(`Override applied: ${r.action} on ${r.zone} by ${r.by}`)
      loadHealth()
    } catch (e) { setMsg('Failed: ' + e.message) }
  }

  return (
    <div className="admin">
      <div className="panel">
        <h2>Manual Override</h2>
        <p className="muted">Logged as <code>source=manual_override</code> so the record shows the
          override caused the action, distinct from a sensor trigger (TC23c).</p>
        <div className="row">
          <select value={zoneKey} onChange={e => setZoneKey(e.target.value)}>
            {zones.map(z => <option key={z.zone_key} value={z.zone_key}>{z.name}</option>)}
          </select>
          <input placeholder="reason (optional)" value={reason} onChange={e => setReason(e.target.value)} />
        </div>
        <div className="row">
          <button className="danger" onClick={() => override('force_critical')}>Force CRITICAL</button>
          <button onClick={() => override('force_safe')}>Force SAFE / clear</button>
        </div>
        {msg && <div className="banner">{msg}</div>}
      </div>

      <div className="panel">
        <h2>System Health</h2>
        {health ? (
          <div className="health-grid">
            <div><span>status</span><b className="ok">{health.status}</b></div>
            <div><span>uptime</span><b>{health.uptime_s}s</b></div>
            <div><span>zones online</span><b>{health.zones_online}/{health.zones_total}</b></div>
            <div><span>critical</span><b>{health.zones_critical}</b></div>
            <div><span>open incidents</span><b>{health.open_incidents}</b></div>
            <div><span>dashboards</span><b>{health.ws_clients}</b></div>
            <div className="wide"><span>ML predictor</span>
              <b>acc {health.ml_metrics?.accuracy} · prec {health.ml_metrics?.precision} · rec {health.ml_metrics?.recall}</b>
            </div>
          </div>
        ) : <div className="muted">loading…</div>}
      </div>
    </div>
  )
}
