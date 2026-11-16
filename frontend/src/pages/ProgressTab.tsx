import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, formatDate, MASTERY_LABEL, PASSES_NEEDED, relativeDue } from '../api'
import { ReasonField } from '../components/ReasonField'
import type { Course, ProgressRow, SessionSummary, Tangent } from '../types'

interface Progress {
  concepts: ProgressRow[]
  router: { failure_type: string; response: string; n: number; resolved: number }[]
  passes_needed?: number
}

function cost(usd: number | null | undefined): string {
  if (usd === null || usd === undefined) return '—'
  return `$${usd.toFixed(usd < 0.1 ? 3 : 2)}`
}

export const FAILURE_LABEL: Record<string, string> = {
  wrong_model: 'Wrong mental model',
  procedural_slip: 'Procedural slip',
  missed_framing: "Missed the lecture's framing",
  forgot_fact: 'Forgot a fact',
  shaky_claim: 'Shaky claim',
}

export function ProgressTab({ course }: { course: Course }) {
  const [progress, setProgress] = useState<Progress | null>(null)
  const [tangents, setTangents] = useState<Tangent[]>([])
  const [sessions, setSessions] = useState<SessionSummary[]>([])
  const [error, setError] = useState<string | null>(null)
  // The check whose grade is being overridden: its reason field is open in the row.
  const [overriding, setOverriding] = useState<number | null>(null)

  const load = useCallback(() => {
    api<SessionSummary[]>(`/courses/${course.id}/sessions`).then(setSessions, () => {})
    api<Progress>(`/courses/${course.id}/progress`).then(setProgress, (e) => setError(e.message))
    api<Tangent[]>(`/courses/${course.id}/tangents`).then(setTangents, () => {})
  }, [course.id])
  useEffect(load, [load])

  async function override(checkId: number, passed: boolean, reason: string) {
    try {
      await api(`/checks/${checkId}/override`, { method: 'POST', json: { passed, reason } })
      setOverriding(null)
      load()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  async function setTangent(id: number, status: 'promoted' | 'dismissed') {
    await api(`/tangents/${id}`, { method: 'PATCH', json: { status } })
    load()
  }

  if (!progress) return error ? <p className="error-text">{error}</p> : <p className="muted">Loading…</p>

  const needed = progress.passes_needed ?? PASSES_NEEDED
  const newestFirst = [...sessions].sort((a, b) => b.id - a.id)

  return (
    <div className="stack-lg">
      {error && <p className="error-text">{error}</p>}
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Concept</th>
              <th>State</th>
              <th>Next review</th>
              <th>Last check</th>
              <th>Recent mistakes</th>
            </tr>
          </thead>
          <tbody>
            {progress.concepts.map((c) => {
              const lc = c.last_check
              const passed = lc ? (lc.learner_override ?? lc.passed) === 1 : null
              return (
                <tr key={c.id}>
                  <td>{c.name}</td>
                  <td>
                    <span className={`pill m-${c.mastery}`}>{MASTERY_LABEL[c.mastery]}</span>
                    {c.mastery !== 'unseen' && c.mastery !== 'mastered' && typeof c.spaced_passes === 'number' && (
                      <div className="muted small nowrap">
                        {Math.min(c.spaced_passes, needed)} of {needed} passes
                      </div>
                    )}
                  </td>
                  <td className="small">{c.mastery === 'unseen' ? '—' : relativeDue(c.due_at)}</td>
                  <td className="small">
                    {lc ? (
                      <>
                        {passed ? 'Passed' : 'Failed'} ({Math.round(lc.score * 100)}%)
                        {lc.learner_override !== null && <span className="muted"> · overridden</span>}
                        {lc.learner_override === null && Boolean(lc.uncertain) && <span className="muted"> · close call</span>}{' '}
                        {overriding === lc.id ? (
                          <ReasonField
                            prompt={passed ? 'Why should this count as a fail?' : 'Why should this count as a pass?'}
                            submitLabel={`Mark as ${passed ? 'failed' : 'passed'}`}
                            onSubmit={(reason) => override(lc.id, !passed, reason)}
                            onCancel={() => setOverriding(null)}
                          />
                        ) : (
                          <button className="btn link small" onClick={() => setOverriding(lc.id)}>
                            Mark as {passed ? 'failed' : 'passed'}
                          </button>
                        )}
                      </>
                    ) : (
                      '—'
                    )}
                  </td>
                  <td className="small muted">
                    {c.recent_errors.map((e, i) => (
                      <div key={i}>
                        <strong>{FAILURE_LABEL[e.failure_type] ?? e.failure_type}:</strong> {e.description}
                      </div>
                    ))}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="muted small">
        A concept counts as mastered after three passed checks in different sessions on different days. A failed check
        takes one pass away. Saying you understand never counts.
      </p>

      {newestFirst.length > 0 && (
        <section className="stack">
          <h3>Sessions</h3>
          <div className="table-wrap">
            <table className="table compact">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Concepts</th>
                  <th>Checks</th>
                  <th>Cost</th>
                  <th>
                    <span className="sr-only">Open</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {newestFirst.map((s) => (
                  <tr key={s.id}>
                    <td className="small nowrap">
                      {formatDate(s.started_at ?? s.created_at)} {!s.ended_at && <span className="pill busy">open</span>}
                    </td>
                    <td className="small">{s.concepts.join(', ') || '—'}</td>
                    <td className="small nowrap">{s.checks ? `${s.checks_passed ?? 0} of ${s.checks} passed` : '—'}</td>
                    <td className="small nowrap">{cost(s.cost_usd)}</td>
                    <td className="small nowrap">
                      <Link to={`/sessions/${s.id}`}>{s.ended_at ? 'Reopen' : 'Resume'}</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tangents.length > 0 && (
        <section className="card">
          <h3>Saved for later</h3>
          <ul className="plain">
            {tangents.map((t) => (
              <li key={t.id} className="tangent-row">
                <span className="grow">{t.text}</span>
                <button className="btn small" onClick={() => setTangent(t.id, 'promoted')}>
                  Add as concept
                </button>
                <button className="btn ghost small" onClick={() => setTangent(t.id, 'dismissed')}>
                  Dismiss
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {progress.router.length > 0 && (
        <section className="card">
          <h3>What fixed which mistake</h3>
          <p className="muted small">How often each repair strategy led to a pass on the next check.</p>
          <table className="table compact">
            <tbody>
              {progress.router.map((r) => (
                <tr key={`${r.failure_type}-${r.response}`}>
                  <td>{FAILURE_LABEL[r.failure_type] ?? r.failure_type}</td>
                  <td className="muted">{r.response.replaceAll('_', ' ')}</td>
                  <td>
                    {r.resolved}/{r.n}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  )
}
