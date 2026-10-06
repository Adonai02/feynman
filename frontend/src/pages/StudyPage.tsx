import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { api, MASTERY_LABEL, PHASE_LABEL, PHASE_ORDER, relativeDue, stream } from '../api'
import { Markdown } from '../components/Markdown'
import { SlideViewer, type SlideRef } from '../components/SlideViewer'
import type { Mode, Session, StudyEvent } from '../types'
import { FAILURE_LABEL } from './ProgressTab'

interface StartRequest {
  concept_ids: number[]
  mode: Mode
}

export function StudyPage() {
  const { sessionId } = useParams()
  const sid = Number(sessionId)
  const location = useLocation()
  const startRequest = (location.state as { start?: StartRequest } | null)?.start

  const [session, setSession] = useState<Session | null>(null)
  const [main, setMain] = useState<StudyEvent[]>([])
  const [side, setSide] = useState<StudyEvent[]>([])
  const [busy, setBusy] = useState(false)
  const [sideBusy, setSideBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [sideText, setSideText] = useState('')
  const [sideOpen, setSideOpen] = useState(false)
  const [slide, setSlide] = useState<SlideRef | null>(null)
  const [overrides, setOverrides] = useState<Record<number, string>>({})
  const started = useRef(false)
  const bottom = useRef<HTMLDivElement>(null)
  const sideBottom = useRef<HTMLDivElement>(null)

  const runStream = useCallback(async (path: string, body: unknown) => {
    setBusy(true)
    setError(null)
    try {
      await stream(path, body, (e) => {
        if (e.type === 'end' || e.type === 'awaiting_learner') return
        setMain((m) => [...m, e])
      })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
      api<Session>(`/sessions/${sid}`).then(setSession, () => {})
    }
  }, [sid])

  useEffect(() => {
    api<Session>(`/sessions/${sid}`).then(
      (s) => {
        setSession(s)
        setMain(s.events.filter((e) => e.channel === 'main').map((e) => e.payload))
        setSide(s.events.filter((e) => e.channel === 'side').map((e) => e.payload))
        if (!s.started_at && startRequest && !started.current) {
          started.current = true
          runStream(`/sessions/${sid}/start`, startRequest)
        }
      },
      (e) => setError(e.message),
    )
  }, [sid, startRequest, runStream])

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [main, busy])
  useEffect(() => {
    sideBottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [side, sideOpen])

  const ended = Boolean(session?.ended_at) || main.some((e) => e.type === 'session_done')
  const lastError = main.length > 0 && main[main.length - 1].type === 'error' ? main[main.length - 1] : null

  // Current concept and phase, derived from the event log.
  let concept: StudyEvent | null = null
  let phase: string | null = session?.tutor?.phase ?? null
  for (const e of main) {
    if (e.type === 'concept_started') {
      concept = e
      phase = e.phase
    }
    if (e.type === 'phase') phase = e.phase
    if (e.type === 'concept_done') phase = 'DONE'
  }

  function send(e?: FormEvent) {
    e?.preventDefault()
    const t = text.trim()
    if (!t || busy || ended) return
    setText('')
    runStream(`/sessions/${sid}/messages`, { text: t })
  }

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send()
    }
  }

  async function sendSide(e: FormEvent) {
    e.preventDefault()
    const t = sideText.trim()
    if (!t || sideBusy) return
    setSideText('')
    setSideBusy(true)
    try {
      await stream(`/sessions/${sid}/sidechat`, { text: t }, (ev) => {
        if (ev.type !== 'end') setSide((s) => [...s, ev])
      })
    } catch (err) {
      setSide((s) => [...s, { type: 'error', message: (err as Error).message }])
    } finally {
      setSideBusy(false)
    }
  }

  async function override(checkId: number, passed: boolean) {
    const reason = window.prompt(passed ? 'Why should this count as a pass?' : 'Why should this count as a fail?')
    if (!reason) return
    try {
      const r = await api<{ mastery: string }>(`/checks/${checkId}/override`, { method: 'POST', json: { passed, reason } })
      setOverrides((o) => ({ ...o, [checkId]: `${passed ? 'Counted as passed' : 'Counted as failed'} · now ${MASTERY_LABEL[r.mastery]}` }))
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function endSession() {
    if (!window.confirm('End this session? Unfinished concepts stay as they are.')) return
    await api(`/sessions/${sid}/end`, { method: 'POST' })
    setSession(await api<Session>(`/sessions/${sid}`))
  }

  const onCite = (shortName: string, pageNo: number) =>
    session && setSlide({ courseId: session.course_id, shortName, pageNo })

  if (!session) return error ? <p className="error-text">{error}</p> : <p className="muted">Loading…</p>

  return (
    <div className={`study ${sideOpen ? 'with-side' : ''}`}>
      <div className="study-main">
        <div className="study-head">
          <div>
            <Link to={`/courses/${session.course_id}`} className="muted small">
              ← Course
            </Link>
            <h2>{concept ? concept.name : 'Starting…'}</h2>
            {concept && (
              <p className="muted small">
                Concept {concept.index + 1} of {concept.total} · {session.mode === 'have_to' ? 'Have to study' : 'Want to study'}
              </p>
            )}
          </div>
          <div className="study-actions">
            <button className="btn" onClick={() => setSideOpen((o) => !o)}>
              {sideOpen ? 'Hide side chat' : 'Side chat'}
            </button>
            {!ended && (
              <button className="btn ghost" onClick={endSession}>
                End session
              </button>
            )}
          </div>
        </div>

        {phase && <PhaseBar phase={phase} />}

        <div className="transcript" aria-live="polite">
          {main.map((e, i) => (
            <EventView key={i} e={e} onCite={onCite} onOverride={override} overrideNote={overrides[e.check_id]} />
          ))}
          {busy && (
            <div className="typing" aria-label="Tutor is thinking">
              <span />
              <span />
              <span />
            </div>
          )}
          {lastError && !busy && (
            <div className="retry-row">
              <button className="btn" onClick={() => runStream(`/sessions/${sid}/retry`, undefined)}>
                Retry last turn
              </button>
            </div>
          )}
          {error && <p className="error-text">{error}</p>}
          <div ref={bottom} />
        </div>

        {ended ? (
          <div className="session-end card">
            <strong>Session finished.</strong>{' '}
            <Link to={`/courses/${session.course_id}?tab=progress`}>See your progress</Link>
          </div>
        ) : (
          <form className="composer" onSubmit={send}>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={onKey}
              placeholder={busy ? 'Waiting for the tutor…' : 'Your answer… (Enter to send, Shift+Enter for a new line)'}
              rows={3}
              disabled={!session.started_at && !busy}
            />
            <button className="btn primary" disabled={busy || !text.trim()}>
              Send
            </button>
          </form>
        )}
      </div>

      {sideOpen && (
        <aside className="side-chat">
          <div className="side-head">
            <strong>Side chat</strong>
            <span className="muted small">Quick questions. Doesn't affect the lesson.</span>
          </div>
          <div className="side-log">
            {side.length === 0 && <p className="muted small">Ask anything without derailing the main thread.</p>}
            {side.map((e, i) =>
              e.type === 'message' ? (
                <div key={i} className={`bubble ${e.role === 'learner' ? 'learner' : 'tutor'} small`}>
                  <Markdown text={e.text} onCite={onCite} />
                </div>
              ) : e.type === 'tangent' ? (
                <p key={i} className="note small">Saved for later: {e.text}</p>
              ) : e.type === 'sources' ? (
                <Sources key={i} sources={e.sources} />
              ) : e.type === 'error' ? (
                <p key={i} className="error-text small">{e.message}</p>
              ) : null,
            )}
            {sideBusy && <p className="muted small">Thinking…</p>}
            <div ref={sideBottom} />
          </div>
          <form className="side-composer" onSubmit={sendSide}>
            <input value={sideText} onChange={(e) => setSideText(e.target.value)} placeholder="Quick question…" />
            <button className="btn" disabled={sideBusy || !sideText.trim()}>
              Ask
            </button>
          </form>
        </aside>
      )}

      <SlideViewer slide={slide} onClose={() => setSlide(null)} />
    </div>
  )
}

function PhaseBar({ phase }: { phase: string }) {
  const special = phase === 'PREREQ_CHECK' || phase === 'DIAGNOSE' || phase === 'MAKE_SOMETHING'
  return (
    <ol className="phase-bar" aria-label="Lesson progress">
      {special && <li className="on special">{PHASE_LABEL[phase]}</li>}
      {PHASE_ORDER.map((p) => (
        <li key={p} className={p === phase ? 'on' : ''}>
          {PHASE_LABEL[p]}
        </li>
      ))}
    </ol>
  )
}

function Sources({ sources }: { sources: { url: string; title: string | null }[] }) {
  return (
    <div className="sources small">
      Sources:{' '}
      {sources.map((s, i) => (
        <span key={s.url}>
          {i > 0 && ' · '}
          <a href={s.url} target="_blank" rel="noreferrer">
            {s.title || new URL(s.url).hostname}
          </a>
        </span>
      ))}
    </div>
  )
}

function EventView({
  e,
  onCite,
  onOverride,
  overrideNote,
}: {
  e: StudyEvent
  onCite: (s: string, p: number) => void
  onOverride: (checkId: number, passed: boolean) => void
  overrideNote?: string
}) {
  switch (e.type) {
    case 'concept_started':
      return (
        <div className="divider">
          <span>
            {e.name}
            {e.style === 'worked_example' && ' · worked examples first'}
            {e.style === 'diagnose_prereqs_first' && ' · quick background check first'}
          </span>
        </div>
      )
    case 'message':
      return (
        <div className={`bubble ${e.role === 'learner' ? 'learner' : 'tutor'}`}>
          {e.role === 'learner' ? <p className="pre">{e.text}</p> : <Markdown text={e.text} onCite={onCite} />}
        </div>
      )
    case 'check_started':
      return (
        <div className="check-card">
          <span className="label">{e.kind === 'diagnostic' ? `Background check · ${e.concept}` : e.kind === 'quiz' ? 'Check' : 'Explain it back'}</span>
          <Markdown text={e.question} />
        </div>
      )
    case 'check_result': {
      const cls = e.passed ? 'pass' : e.final ? 'fail' : 'retry'
      return (
        <div className={`result-card ${cls}`}>
          <div>
            <strong>{e.passed ? 'Passed' : e.final ? 'Not yet' : 'Not quite — one more try'}</strong>
            <span className="muted small"> · score {Math.round(e.score * 100)}%</span>
            {e.failure_type && <span className="muted small"> · {FAILURE_LABEL[e.failure_type] ?? e.failure_type}</span>}
          </div>
          {e.final && (
            <div className="small">
              {e.concept}: <strong>{MASTERY_LABEL[e.mastery]}</strong>
              {e.due_at && <span className="muted"> · review {relativeDue(e.due_at)}</span>}{' '}
              {overrideNote ? (
                <span className="muted">· {overrideNote}</span>
              ) : (
                <button className="btn link small" onClick={() => onOverride(e.check_id, !e.passed)}>
                  Disagree? Count as {e.passed ? 'failed' : 'passed'}
                </button>
              )}
            </div>
          )}
        </div>
      )
    }
    case 'phase':
      return <p className="phase-note">→ {PHASE_LABEL[e.phase] ?? e.phase}</p>
    case 'tangent':
      return <p className="note small">Saved for later: {e.text}</p>
    case 'sources':
      return <Sources sources={e.sources} />
    case 'concept_done':
      return (
        <div className="divider done">
          <span>
            Finished · {MASTERY_LABEL[e.mastery]}
            {e.due_at ? ` · next review ${relativeDue(e.due_at)}` : ''}
          </span>
        </div>
      )
    case 'session_done':
      return null
    case 'error':
      return <p className="error-text small">Something went wrong: {e.message}</p>
    default:
      return null
  }
}
