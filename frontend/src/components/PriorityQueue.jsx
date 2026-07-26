import React from 'react'

// The priority queue: when several zones are CRITICAL at once it ranks them so
// staff know which to check FIRST, and shows the reason for each rank (TC12b/c).
// #1 is visually dominant so the most urgent zone is identifiable in ~2s (TC12d).
export default function PriorityQueue({ queue }) {
  if (!queue || queue.length === 0) {
    return <div className="pq empty">No critical zones. All clear.</div>
  }
  return (
    <div className="pq">
      <h2>⚠ Respond in this order</h2>
      {queue.map((q, i) => (
        <div key={q.zone_key} className={'pq-item' + (i === 0 ? ' pq-first' : '')}>
          <div className="pq-rank">#{q.rank}</div>
          <div className="pq-body">
            <div className="pq-name">{q.name}</div>
            <div className="pq-reason">{q.reason}</div>
          </div>
        </div>
      ))}
    </div>
  )
}
