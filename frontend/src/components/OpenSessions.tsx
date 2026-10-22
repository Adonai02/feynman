import { Link } from 'react-router-dom'
import { timeAgo } from '../api'
import type { SessionSummary } from '../types'

function describe(s: SessionSummary): string {
  const name = s.concepts[Math.min(s.current_index, s.concepts.length - 1)] ?? 'Session'
  const of = s.concepts.length > 1 ? ` · concept ${s.current_index + 1} of ${s.concepts.length}` : ''
  return `${name}${of}`
}

/** "Pick up where you left off": every open session with a Resume link. */
export function OpenSessions({ sessions, note }: { sessions: SessionSummary[]; note?: string }) {
  if (!sessions.length) return null
  return (
    <div className="card stack">
      <div>
        <h3>Pick up where you left off</h3>
        {note && <p className="muted small">{note}</p>}
      </div>
      <ul className="plan-list">
        {sessions.map((s) => (
          <li key={s.id} className="plan-item">
            <span className="grow">
              <strong>{describe(s)}</strong>
              <span className="muted small">
                {' '}
                · {s.mode === 'have_to' ? 'have to' : 'want to'} · last active {timeAgo(s.last_event_at ?? s.started_at)}
              </span>
            </span>
            <Link to={`/sessions/${s.id}`} className="btn primary small">
              Resume
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}
