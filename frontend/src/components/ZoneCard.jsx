import React from 'react'
import { meta, HAZARD_ICON } from '../state.js'

// A single zone tile. Shows state (colour + icon + label), risk score, the
// per-hazard "why" breakdown, occupancy, live trend and the separate predicted
// risk (bonus). Colour is always backed by an icon + label (TC16b).
export default function ZoneCard({ z }) {
  const m = meta(z.state)
  const c = z.contributions || {}
  return (
    <div className={'zone-card' + (z.escalated ? ' escalated' : '')} style={{ borderColor: m.color }}>
      {z.escalated &&
        <div className="escalate-banner">⚠ UNACKNOWLEDGED — ESCALATED · respond now</div>}
      <div className="zone-head">
        <span className="zone-name">{z.name}</span>
        <span className="state-badge" style={{ background: m.color }}>
          <span className="state-icon">{m.icon}</span> {m.label}
        </span>
      </div>

      <div className="score-row">
        <div className="score-big" style={{ color: m.color }}>{z.risk_score.toFixed(0)}</div>
        <div className="score-meta">
          <div>risk score / 100</div>
          <div className="occ">{z.occupied ? '🚶 occupied' : '— unoccupied'}</div>
          <div className={'trend trend-' + z.trend}>
            {z.trend === 'rising' ? '↗ rising toward critical' :
             z.trend === 'falling' ? '↘ easing' :
             z.trend === 'critical' ? '● critical' :
             z.trend === 'offline' ? '⚡ offline' : '→ steady'}
          </div>
        </div>
      </div>

      {/* per-hazard contribution bars — the "why" behind the score */}
      <div className="contrib">
        {['fire', 'gas', 'water', 'occupancy'].map(h => (
          <div className="contrib-row" key={h}>
            <span className="contrib-label">{HAZARD_ICON[h]} {h}</span>
            <div className="bar"><div className="bar-fill"
              style={{ width: `${Math.min(100, (c[h] || 0) / 40 * 100)}%`, background: m.color }} /></div>
            <span className="contrib-val">{(c[h] || 0).toFixed(0)}</span>
          </div>
        ))}
      </div>

      <div className="zone-foot">
        <span title="Bonus: ML predicted probability of going CRITICAL soon — advisory only, never triggers actuation">
          🔮 predicted risk: <b>{z.predicted_risk != null ? Math.round(z.predicted_risk * 100) + '%' : '—'}</b>
        </span>
      </div>
    </div>
  )
}
