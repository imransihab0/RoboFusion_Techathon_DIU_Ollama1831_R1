import React from 'react'
import { meta } from '../state.js'

// Stacking toast alerts (TC15). Multiple alerts arriving together each get their
// own toast so none is lost in one generic notification (TC15b). Acknowledging
// clears it (handled by the parent removing it). A short audio cue is played by
// the parent when a new CRITICAL toast appears (TC15a).
export default function Toasts({ toasts, onDismiss }) {
  return (
    <div className="toasts">
      {toasts.map(t => {
        const m = meta(t.state)
        return (
          <div key={t.id} className="toast" style={{ borderLeftColor: m.color }}>
            <span className="toast-icon" style={{ color: m.color }}>{m.icon}</span>
            <div className="toast-body">
              <b>{t.name} — {m.label}</b>
              <div className="muted">risk {t.risk_score?.toFixed(0)} · {new Date(t.at).toLocaleTimeString()}</div>
            </div>
            <button onClick={() => onDismiss(t.id)}>dismiss</button>
          </div>
        )
      })}
    </div>
  )
}
