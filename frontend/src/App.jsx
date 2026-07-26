import React, { useEffect, useRef, useState } from 'react'
import { api, getAuth, logout, connectWS } from './api.js'
import Login from './components/Login.jsx'
import ZoneCard from './components/ZoneCard.jsx'
import PriorityQueue from './components/PriorityQueue.jsx'
import Incidents from './components/Incidents.jsx'
import AdminPanel from './components/AdminPanel.jsx'
import NLReport from './components/NLReport.jsx'
import Toasts from './components/Toasts.jsx'

// short audio cue for a new CRITICAL alert (TC15a) — Web Audio, no asset needed
function beep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)()
    const o = ctx.createOscillator(), g = ctx.createGain()
    o.type = 'square'; o.frequency.value = 880
    o.connect(g); g.connect(ctx.destination)
    g.gain.setValueAtTime(0.12, ctx.currentTime)
    o.start(); o.stop(ctx.currentTime + 0.18)
  } catch { }
}

export default function App() {
  const [authed, setAuthed] = useState(!!getAuth().token)
  const [snap, setSnap] = useState({ zones: [], priority_queue: [] })
  const [tab, setTab] = useState('live')
  const [connected, setConnected] = useState(false)
  const [toasts, setToasts] = useState([])
  const prevStates = useRef({})
  const { role, username } = getAuth()

  useEffect(() => {
    if (!authed) return
    api.zones().then(applySnapshot).catch(() => { })
    const close = connectWS(applySnapshot, setConnected)
    return close
  }, [authed])

  function applySnapshot(data) {
    // detect NEW critical transitions -> toast + audio (TC15a/b)
    let newCritical = false
    data.zones.forEach(z => {
      const prev = prevStates.current[z.zone_key]
      if (z.state === 'CRITICAL' && prev && prev !== 'CRITICAL') {
        newCritical = true
        const id = `${z.zone_key}-${Date.now()}`
        setToasts(ts => [...ts, {
          id, zone_key: z.zone_key,
          name: z.name, state: z.state, risk_score: z.risk_score, at: Date.now(),
        }])
        // auto-expire so alerts stop demanding attention over time (TC15c)
        setTimeout(() => setToasts(ts => ts.filter(t => t.id !== id)), 12000)
      }
      prevStates.current[z.zone_key] = z.state
    })
    // clear toasts for any zone that is no longer CRITICAL (recovered/acknowledged-away)
    const stillCritical = new Set(data.zones.filter(z => z.state === 'CRITICAL').map(z => z.zone_key))
    setToasts(ts => ts.filter(t => stillCritical.has(t.zone_key)))
    if (newCritical) beep()
    setSnap(data)
  }

  function dismiss(id) { setToasts(ts => ts.filter(t => t.id !== id)) }

  if (!authed) return <Login onLogin={() => setAuthed(true)} />

  const criticalCount = snap.zones.filter(z => z.state === 'CRITICAL').length

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">🛡 SCS-RG <span className="muted">Command Dashboard</span></div>
        <nav className="tabs">
          <button className={tab === 'live' ? 'on' : ''} onClick={() => setTab('live')}>
            Live Grid {criticalCount > 0 && <span className="tab-badge">{criticalCount}</span>}
          </button>
          <button className={tab === 'incidents' ? 'on' : ''} onClick={() => setTab('incidents')}>Incidents</button>
          {role === 'admin' &&
            <button className={tab === 'admin' ? 'on' : ''} onClick={() => setTab('admin')}>Admin</button>}
        </nav>
        <div className="user">
          <span className={'dot ' + (connected ? 'live' : 'down')} />
          {connected ? 'live' : 'reconnecting…'} · {username} <span className="role">{role}</span>
          <button className="ghost" onClick={() => { logout(); setAuthed(false) }}>sign out</button>
        </div>
      </header>

      <Toasts toasts={toasts} onDismiss={dismiss} />

      {tab === 'live' && (
        <main className="live">
          <section className="grid-col">
            <h2>Live Zone Grid <span className="muted">updated {new Date(snap.generated_at || Date.now()).toLocaleTimeString()}</span></h2>
            <div className="zone-grid">
              {snap.zones.map(z => <ZoneCard key={z.zone_key} z={z} />)}
            </div>
            <NLReport />
          </section>
          <aside className="side-col">
            <PriorityQueue queue={snap.priority_queue} />
          </aside>
        </main>
      )}

      {tab === 'incidents' && <main className="page"><Incidents /></main>}
      {tab === 'admin' && role === 'admin' && <main className="page"><AdminPanel zones={snap.zones} /></main>}
    </div>
  )
}
