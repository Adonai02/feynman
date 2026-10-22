import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, formatDate, MASTERY_LABEL, relativeDue } from '../api'
import { OpenSessions } from '../components/OpenSessions'
import { useOpenSessions } from '../components/useOpenSessions'
import type { Concept, Mode, Proposal } from '../types'

export function PlanPage() {
  const { courseId } = useParams()
  const id = Number(courseId)
  const navigate = useNavigate()
  const [minutes, setMinutes] = useState(40)
  const [sessionId, setSessionId] = useState<number | null>(null)
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [concepts, setConcepts] = useState<Concept[]>([])
  const [picked, setPicked] = useState<number[]>([])
  const [mode, setMode] = useState<Mode>('have_to')
  const [error, setError] = useState<string | null>(null)
  const openSessions = useOpenSessions(id)

  const plan = useCallback(
    async (mins: number) => {
      try {
        const r = await api<{ session_id: number; proposal: Proposal }>(`/courses/${id}/sessions`, {
          method: 'POST',
          json: { minutes: mins },
        })
        setSessionId(r.session_id)
        setProposal(r.proposal)
        setPicked(r.proposal.items.map((i) => i.concept_id))
        setMode(r.proposal.mode)
      } catch (e) {
        setError((e as Error).message)
      }
    },
    [id],
  )

  useEffect(() => {
    plan(40)
    api<Concept[]>(`/courses/${id}/concepts`).then(setConcepts, () => {})
  }, [id, plan])

  const byId = Object.fromEntries(concepts.map((c) => [c.id, c]))
  const extra = concepts.filter((c) => !picked.includes(c.id))

  function toggle(cid: number) {
    setPicked((p) => (p.includes(cid) ? p.filter((x) => x !== cid) : [...p, cid]))
  }

  function start() {
    if (!sessionId) return
    // Starting closes the open sessions (the backend treats it as moving on), so make that a choice.
    if (openSessions.length && !window.confirm('Start a new session? The one in progress will be closed (its progress is kept).'))
      return
    navigate(`/sessions/${sessionId}`, { state: { start: { concept_ids: picked, mode } } })
  }

  if (error) return <p className="error-text">{error}</p>
  if (!proposal) return <p className="muted">Planning…</p>

  const itemFor = (cid: number) => proposal.items.find((i) => i.concept_id === cid)

  return (
    <div className="stack-lg narrow">
      <div>
        <Link to={`/courses/${id}`} className="muted small">
          ← Course
        </Link>
        <h1>Today's session</h1>
        <p className="muted">
          {proposal.overdue_count > 0
            ? `${proposal.overdue_count} concept${proposal.overdue_count > 1 ? 's are' : ' is'} due for review. `
            : ''}
          {proposal.exam_date ? `Exam ${formatDate(proposal.exam_date)}. ` : ''}Pick anything you like.
        </p>
      </div>

      <OpenSessions sessions={openSessions} note="Starting a new session below closes these." />

      <div className="card stack">
        <div className="toolbar">
          <label className="inline">
            Time budget
            <select
              value={minutes}
              onChange={(e) => {
                const m = Number(e.target.value)
                setMinutes(m)
                plan(m)
              }}
            >
              {[20, 30, 40, 60, 90].map((m) => (
                <option key={m} value={m}>
                  {m} min
                </option>
              ))}
            </select>
          </label>
          <div className="grow" />
          <div className="segmented" role="group" aria-label="Mode">
            {(['have_to', 'want_to'] as Mode[]).map((m) => (
              <button key={m} className={mode === m ? 'on' : ''} onClick={() => setMode(m)}>
                {m === 'have_to' ? 'Have to study' : 'Want to study'}
              </button>
            ))}
          </div>
        </div>
        <p className="muted small">
          {mode === 'have_to'
            ? 'Exam-focused: short chunks, quick predictions, exam-style checks, and the formal version is required.'
            : 'Curiosity-driven: open problems first, deeper tangents allowed, and you finish by making something.'}
        </p>

        {proposal.items.length === 0 && picked.length === 0 && (
          <p className="muted">Nothing is due and no new concepts are ready. Add one below.</p>
        )}
        <ul className="plan-list">
          {picked.map((cid) => {
            const item = itemFor(cid)
            const c = byId[cid]
            return (
              <li key={cid}>
                <label className="plan-item">
                  <input type="checkbox" checked onChange={() => toggle(cid)} />
                  <span className="grow">
                    <strong>{item?.name ?? c?.name}</strong>
                    <span className="muted small">
                      {' '}
                      · {item ? (item.kind === 'review' ? `review, ${relativeDue(item.due_at)}` : 'new') : 'added by you'}
                    </span>
                  </span>
                  {c && <span className={`pill m-${c.state.mastery}`}>{MASTERY_LABEL[c.state.mastery]}</span>}
                  {item && <span className="muted small">~{item.minutes} min</span>}
                </label>
              </li>
            )
          })}
        </ul>

        {extra.length > 0 && (
          <label className="inline">
            Add a concept
            <select value="" onChange={(e) => e.target.value && toggle(Number(e.target.value))}>
              <option value="">Choose…</option>
              {extra.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({MASTERY_LABEL[c.state.mastery]})
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      <div className="toolbar">
        <div className="grow" />
        <button className="btn primary large" disabled={picked.length === 0} onClick={start}>
          Start session
        </button>
      </div>
    </div>
  )
}
