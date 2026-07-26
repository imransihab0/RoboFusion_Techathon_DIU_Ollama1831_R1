import React, { useEffect, useState } from 'react'
import { api } from '../api.js'
import { meta, HAZARD_ICON } from '../state.js'

// Searchable / filterable incident log + full timeline drill-down (TC14),
// plus acknowledge (TC7b). Filters map to the backend query params (TC8b).
export default function Incidents() {
  const [rows, setRows] = useState([])
  const [status, setStatus] = useState('')
  const [hazard, setHazard] = useState('')
  const [since, setSince] = useState('')
  const [detail, setDetail] = useState(null)
  const [msg, setMsg] = useState('')

  async function load() {
    const q = new URLSearchParams()
    if (status) q.set('status', status)
    if (hazard) q.set('hazard', hazard)
    if (since) q.set('since', new Date(since).toISOString())
    setRows(await api.incidents(q.toString()))
  }
  useEffect(() => { load() }, [status, hazard, since])

  async function openDetail(id) { setDetail(await api.incident(id)) }
  async function ack(id) {
    const r = await api.ack(id)
    setMsg(r.winner ? `You acknowledged #${id}.` : `Already acknowledged by ${r.by}.`)
    load(); if (detail && detail.id === id) openDetail(id)
  }

  return (
    <div className="incidents">
      <div className="filters">
        <select value={status} onChange={e => setStatus(e.target.value)}>
          <option value="">all statuses</option>
          <option>OPEN</option><option>ACKNOWLEDGED</option><option>RESOLVED</option>
        </select>
        <select value={hazard} onChange={e => setHazard(e.target.value)}>
          <option value="">all hazards</option>
          <option>fire</option><option>gas</option><option>water</option><option>manual</option>
        </select>
        <label>since <input type="datetime-local" value={since} onChange={e => setSince(e.target.value)} /></label>
        <button onClick={load}>refresh</button>
      </div>
      {msg && <div className="banner">{msg}</div>}

      <div className="inc-layout">
        <table className="inc-table">
          <thead><tr>
            <th>#</th><th>Zone</th><th>Hazards</th><th>Status</th>
            <th>Peak</th><th>Dur</th><th>Source</th><th></th>
          </tr></thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.id} className={detail && detail.id === r.id ? 'sel' : ''}
                  onClick={() => openDetail(r.id)}>
                <td>{r.id}</td>
                <td>{r.zone}</td>
                <td>{r.hazard_types.map(h => HAZARD_ICON[h] || h).join(' ')}</td>
                <td>
                  <span className="pill" style={{ background: meta(r.peak_state).color }}>{r.status}</span>
                  {r.escalated && <span className="pill escalated-pill">ESCALATED</span>}
                </td>
                <td>{r.peak_score.toFixed(0)}</td>
                <td>{Math.round(r.duration_s)}s</td>
                <td>{r.source}</td>
                <td>{r.status !== 'RESOLVED' && !r.acknowledged_at &&
                  <button onClick={e => { e.stopPropagation(); ack(r.id) }}>ack</button>}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan="8" className="muted">no incidents match</td></tr>}
          </tbody>
        </table>

        {detail && (
          <div className="timeline">
            <h3>Incident #{detail.id} — {detail.zone}</h3>
            <div className="muted">{detail.status} · peak {detail.peak_score.toFixed(0)} · {detail.source}</div>
            <ol>
              {detail.timeline.map((e, i) => (
                <li key={i}>
                  <b>{e.event_type}</b> <span className="muted">{new Date(e.at).toLocaleTimeString()}</span>
                  <div>{e.state} · score {e.risk_score} — {e.note}</div>
                </li>
              ))}
            </ol>
            {detail.status !== 'RESOLVED' && !detail.acknowledged_at &&
              <button onClick={() => ack(detail.id)}>Acknowledge this incident</button>}
          </div>
        )}
      </div>
    </div>
  )
}
