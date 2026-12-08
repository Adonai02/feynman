import { AnimatePresence, motion } from 'motion/react'
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useParams } from 'react-router-dom'
import { api, ApiError, masteryText, stream } from '../api'
import type { SimAction } from '../components/SimulationCard'
import { fadeThrough, rise } from '../motion'
import { Composer } from '../study/Composer'
import { Menu, Panel } from '../study/icons'
import { deriveLesson, phaseLabel, sideThreads, type SimItem } from '../study/lesson'
import { LoopRail } from '../study/LoopRail'
import { SessionEnd } from '../study/SessionEnd'
import { SideChatStack } from '../study/SideChatStack'
import { Transcript } from '../study/Transcript'
import { Workbench, type WorkbenchItem } from '../study/Workbench'
import type { Confidence, Course, Mode, Session, StudyEvent } from '../types'

function useMedia(query: string): boolean {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const m = window.matchMedia(query)
    const on = () => setMatches(m.matches)
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [query])
  return matches
}

interface StartRequest {
  concept_ids: number[]
  mode: Mode
}

type SlideItem = Extract<WorkbenchItem, { kind: 'slide' }>

export function StudyPage() {
  const { sessionId } = useParams()
  const sid = Number(sessionId)
  const location = useLocation()
  const startRequest = (location.state as { start?: StartRequest } | null)?.start

  const [session, setSession] = useState<Session | null>(null)
  const [courseName, setCourseName] = useState<string | null>(null)
  const [main, setMain] = useState<StudyEvent[]>([])
  const [side, setSide] = useState<StudyEvent[]>([])
  const [busy, setBusy] = useState(false)
  const [sideBusy, setSideBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [sideError, setSideError] = useState<string | null>(null)
  const [overrides, setOverrides] = useState<Record<number, string>>({})
  const [simActions, setSimActions] = useState<SimAction[]>([])
  const [sideOpen, setSideOpen] = useState(false)
  // undefined: the newest thread; null: a new thread that has no messages yet
  const [activeThread, setActiveThread] = useState<number | null | undefined>(undefined)
  const [slides, setSlides] = useState<SlideItem[]>([])
  const [wbActive, setWbActive] = useState<string | null>(null)
  // On narrow screens the workbench is an overlay, so it only opens when asked (or for a new simulation).
  const overlay = useMedia('(max-width: 1100px)')
  const [wbWanted, setWbWanted] = useState(() => !window.matchMedia('(max-width: 1100px)').matches)
  const [wbWide, setWbWide] = useState(false)
  const [railOpen, setRailOpen] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const started = useRef(false)
  const scroller = useRef<HTMLDivElement>(null)
  const content = useRef<HTMLDivElement>(null)
  const stick = useRef(true)

  const runStream = useCallback(
    async (path: string, body: unknown) => {
      setBusy(true)
      setError(null)
      stick.current = true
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
    },
    [sid],
  )

  useEffect(() => {
    api<Session>(`/sessions/${sid}`).then(
      (s) => {
        setSession(s)
        setMain(s.events.filter((e) => e.channel === 'main').map((e) => e.payload))
        setSide(s.events.filter((e) => e.channel === 'side').map((e) => e.payload))
        api<Course>(`/courses/${s.course_id}`).then((c) => setCourseName(c.name), () => {})
        if (!s.started_at && startRequest && !started.current) {
          started.current = true
          runStream(`/sessions/${sid}/start`, startRequest)
        }
      },
      (e) => setError(e.message),
    )
  }, [sid, startRequest, runStream])

  const lesson = useMemo(() => (session ? deriveLesson(main, session) : null), [main, session])
  const threads = useMemo(() => sideThreads(side), [side])
  const locked = Boolean(lesson?.openCheck)
  const ended = lesson?.ended ?? false

  // Workbench: simulations from the lesson, plus slides the learner opened from citations.
  const sims = useMemo(() => lesson?.sims ?? [], [lesson])
  const items: WorkbenchItem[] = useMemo(
    () => [...sims.map((sim): WorkbenchItem => ({ key: `sim:${sim.simId}`, kind: 'sim', sim })), ...slides],
    [sims, slides],
  )
  const activeKey = items.some((it) => it.key === wbActive) ? wbActive : (items[items.length - 1]?.key ?? null)
  const wbOpen = wbWanted && items.length > 0 && !locked
  const activeSimId = sims.length ? sims[sims.length - 1].simId : null
  const isSimLocked = useCallback(
    (sim: SimItem) => !main.slice(sim.at + 1).some((e) => e.type === 'message' && e.role === 'learner'),
    [main],
  )
  const addSimAction = useCallback((a: SimAction) => setSimActions((acts) => [...acts.slice(-49), a]), [])

  // A newly generated simulation opens itself.
  const simCount = useRef<number | null>(null)
  useEffect(() => {
    if (!lesson) return
    if (simCount.current !== null && sims.length > simCount.current) {
      setWbActive(`sim:${sims[sims.length - 1].simId}`)
      setWbWanted(true)
    }
    simCount.current = sims.length
  }, [lesson, sims])

  const loaded = session !== null
  // Keep the newest event in view while the learner is at the bottom, including while
  // phases collapse and messages rise in.
  useLayoutEffect(() => {
    const el = scroller.current
    const inner = content.current
    if (!el || !inner) return
    el.scrollTop = el.scrollHeight
    const onScroll = () => {
      stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 120
    }
    const ro = new ResizeObserver(() => {
      if (stick.current) el.scrollTop = el.scrollHeight
    })
    el.addEventListener('scroll', onScroll, { passive: true })
    ro.observe(inner)
    return () => {
      el.removeEventListener('scroll', onScroll)
      ro.disconnect()
    }
  }, [loaded])

  // After a check, the workbench comes back by itself only where it doesn't cover the lesson.
  const wasLocked = useRef(locked)
  useEffect(() => {
    if (wasLocked.current && !locked && overlay) setWbWanted(false)
    wasLocked.current = locked
  }, [locked, overlay])

  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(null), 3200)
    return () => clearTimeout(t)
  }, [notice])

  function send(text: string, confidence?: Confidence) {
    if ((!text && !simActions.length) || busy || ended) return
    const events = simActions.length ? simActions : undefined
    setSimActions([])
    // Confidence belongs to a graded answer, so it is sent only while a check is open.
    runStream(`/sessions/${sid}/messages`, { text, sim_events: events, confidence: locked ? confidence : undefined })
  }

  async function sendSide(text: string, thread: number | null) {
    setSideOpen(true)
    if (!text) return setActiveThread(null)
    setSideBusy(true)
    setSideError(null)
    let current = thread
    try {
      await stream(`/sessions/${sid}/sidechat`, { text, thread: thread ?? undefined }, (ev) => {
        if (ev.type === 'end') return
        setSide((s) => [...s, ev])
        if (current === null && typeof ev.thread === 'number') {
          current = ev.thread
          setActiveThread(ev.thread)
        }
      })
    } catch (err) {
      setSideError(
        err instanceof ApiError && err.status === 409 ? 'Side chat is paused while a check is open.' : (err as Error).message,
      )
    } finally {
      setSideBusy(false)
    }
  }

  function openThread(thread: number | null) {
    setActiveThread(thread)
    setSideError(null)
    setSideOpen(true)
  }

  async function override(checkId: number, passed: boolean, reason: string) {
    try {
      const r = await api<{ mastery: string; spaced_passes?: number | null }>(`/checks/${checkId}/override`, {
        method: 'POST',
        json: { passed, reason },
      })
      setOverrides((o) => ({
        ...o,
        [checkId]: `Counted as ${passed ? 'passed' : 'failed'} · now ${masteryText(r.mastery, r.spaced_passes).toLowerCase()}`,
      }))
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function endSession() {
    if (!window.confirm('End this session? Unfinished concepts stay as they are.')) return
    await api(`/sessions/${sid}/end`, { method: 'POST' })
    setSession(await api<Session>(`/sessions/${sid}`))
  }

  const onCite = useCallback(
    (shortName: string, pageNo: number) => {
      if (locked) return setNotice('Slides open again after the check.')
      const key = `slide:${shortName}:${pageNo}`
      setSlides((s) => (s.some((x) => x.key === key) ? s : [...s.slice(-5), { key, kind: 'slide', shortName, pageNo }]))
      setWbActive(key)
      setWbWanted(true)
    },
    [locked],
  )

  const openSim = useCallback((simId: number) => {
    setWbActive(`sim:${simId}`)
    setWbWanted(true)
  }, [])

  if (!session || !lesson) return error ? <p className="error-text content">{error}</p> : <p className="muted content">Loading…</p>

  // A failed turn, or one cut off because the page was left mid-reply (no error event then).
  const lastError = (main.length > 0 && main[main.length - 1].type === 'error') || Boolean(session.tutor?.can_retry)
  // The backend rejects new messages until the cut-off turn is retried.
  const needsRetry = Boolean(session.tutor?.can_retry)
  const thread =
    activeThread === null
      ? null
      : (threads.find((t) => t.thread === activeThread) ?? (activeThread === undefined ? threads[threads.length - 1] : null) ?? null)
  const phase = lesson.phase
  const phaseText = phase ? (phase === 'DONE' ? 'Done' : lesson.review && phase === 'CHECK' ? 'Recall' : phaseLabel(phase, session.mode)) : 'Starting'
  const headLabel = ended ? 'Session finished' : lesson.position ? `${lesson.position} · ${phaseText}` : phaseText

  return (
    <div className="study-layout">
      <LoopRail
        session={session}
        courseName={courseName}
        lesson={lesson}
        threads={threads}
        activeThread={thread?.thread ?? null}
        sideOpen={sideOpen}
        open={railOpen}
        onClose={() => setRailOpen(false)}
        onOpenThread={openThread}
        onEnd={endSession}
      />
      {railOpen && <div className="scrim" onClick={() => setRailOpen(false)} />}
      {overlay && wbOpen && <div className="scrim wb-scrim" onClick={() => setWbWanted(false)} />}

      <main className="convo">
        <header className="convo-head">
          <button className="icon-btn menu-btn" aria-label="Show lesson steps" onClick={() => setRailOpen(true)}>
            <Menu />
          </button>
          <div className="grow">
            <AnimatePresence mode="wait" initial={false}>
              <motion.span key={headLabel} className="phase-label" variants={fadeThrough} initial="hidden" animate="shown" exit="gone">
                {headLabel}
              </motion.span>
            </AnimatePresence>
            <h1>{lesson.title ?? 'Starting…'}</h1>
          </div>
          <AnimatePresence>
            {items.length > 0 && !wbOpen && !locked && (
              <motion.button
                className="btn small"
                variants={fadeThrough}
                initial="hidden"
                animate="shown"
                exit="gone"
                onClick={() => setWbWanted(true)}
              >
                <Panel size={14} /> Workbench
              </motion.button>
            )}
          </AnimatePresence>
        </header>

        <div className="convo-scroll" ref={scroller}>
          <div ref={content}>
            <Transcript lesson={lesson} onCite={onCite} onOverride={override} onOpenSim={openSim} overrides={overrides} />
            <div className="transcript" style={{ paddingTop: 0 }}>
              <AnimatePresence>
                {busy && (
                  <motion.div key="dots" className="dots" aria-label="Tutor is thinking" variants={fadeThrough} initial="hidden" animate="shown" exit="gone">
                    <span />
                    <span />
                    <span />
                  </motion.div>
                )}
              </AnimatePresence>
              {lastError && !busy && (
                <div className="retry-row">
                  <button className="btn" onClick={() => runStream(`/sessions/${sid}/retry`, undefined)}>
                    Retry last turn
                  </button>
                </div>
              )}
              {error && <p className="error-text">{error}</p>}
              {ended && <SessionEnd blocks={lesson.blocks} courseId={session.course_id} />}
            </div>
          </div>
        </div>

        <div className="convo-foot">
          <AnimatePresence>
            {notice && (
              <motion.div key={notice} className="toast" role="status" variants={rise} initial="hidden" animate="shown" exit="gone">
                {notice}
              </motion.div>
            )}
          </AnimatePresence>
          {!ended && (
            <>
              <SideChatStack
                thread={thread}
                open={sideOpen}
                locked={locked}
                busy={sideBusy}
                hasThreads={threads.length > 0}
                error={sideError}
                onToggle={() => setSideOpen((o) => !o)}
                onSend={(text) => sendSide(text, thread?.thread ?? null)}
                onCite={onCite}
              />
              <Composer
                check={lesson.openCheck}
                busy={busy}
                disabled={(!session.started_at && !busy) || needsRetry}
                needsRetry={needsRetry}
                simActions={simActions.length}
                onSend={send}
                onShareSim={() => send('')}
                onClearSim={() => setSimActions([])}
                onSide={(text) => sendSide(text, null)}
                onNotice={setNotice}
              />
            </>
          )}
        </div>
      </main>

      <Workbench
        courseId={session.course_id}
        items={items}
        active={activeKey}
        open={wbOpen}
        wide={wbWide}
        activeSimId={activeSimId}
        isSimLocked={isSimLocked}
        onSimAction={addSimAction}
        onSelect={setWbActive}
        onCloseItem={(key) => setSlides((s) => s.filter((x) => x.key !== key))}
        onClose={() => setWbWanted(false)}
        onToggleWide={() => setWbWide((w) => !w)}
      />
    </div>
  )
}
