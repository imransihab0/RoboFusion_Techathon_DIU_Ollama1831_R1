import React, { useState } from 'react'
import { api } from '../api.js'

// Bonus 4: free-text incident note -> structured signal via the backend, which
// runs it through the SAME validation gate as any input before it can affect the
// ranking. The reply confirms exactly what the system understood.
export default function NLReport() {
  const [text, setText] = useState('')
  const [res, setRes] = useState(null)
  const examples = [
    'emergency! heavy smoke and fire near the IoT Lab bench',
    'slight water leak under the server room AC unit',
    'something feels off somewhere',
  ]
  async function submit() {
    if (!text.trim()) return
    setRes(await api.report(text))
  }
  return (
    <div className="nlreport panel">
      <h2>💬 Report an incident (free text)</h2>
      <textarea rows="2" value={text} placeholder="e.g. smell of gas near the IoT Lab bench, not sure how bad"
        onChange={e => setText(e.target.value)} />
      <div className="row">
        <button onClick={submit}>Interpret &amp; log</button>
        {examples.map((ex, i) => <button key={i} className="ghost" onClick={() => setText(ex)}>try “{ex.slice(0, 22)}…”</button>)}
      </div>
      {res && (
        <div className={'nl-result ' + (res.understood ? 'ok' : 'bad')}>
          <div>{res.reply}</div>
          {res.understood &&
            <div className="muted">parsed → zone: <b>{res.zone_key}</b>, hazard: <b>{res.hazard_type}</b>, severity: <b>{res.severity}</b></div>}
        </div>
      )}
    </div>
  )
}
