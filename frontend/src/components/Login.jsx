import React, { useState } from 'react'
import { login } from '../api.js'

export default function Login({ onLogin }) {
  const [u, setU] = useState('guard')
  const [p, setP] = useState('guard123')
  const [err, setErr] = useState('')

  async function submit(e) {
    e.preventDefault()
    setErr('')
    try { await login(u, p); onLogin() }
    catch (e) { setErr('Invalid credentials') }
  }

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={submit}>
        <h1>SCS-RG</h1>
        <p className="sub">Multi-Hazard Smart Campus Safety &amp; Response Grid</p>
        <input value={u} onChange={e => setU(e.target.value)} placeholder="username" />
        <input type="password" value={p} onChange={e => setP(e.target.value)} placeholder="password" />
        {err && <div className="err">{err}</div>}
        <button type="submit">Sign in</button>
        <div className="hint">
          staff: <code>guard / guard123</code> &nbsp;·&nbsp; admin: <code>admin / admin123</code>
        </div>
      </form>
    </div>
  )
}
