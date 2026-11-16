import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { daysUntil } from '../api'
import { fadeThrough, rise } from '../motion'
import type { Session } from '../types'
import { Bubble, Back, Lock, Plus, Retry } from './icons'
import type { Lesson, SideThread } from './lesson'

interface Props {
  session: Session
  courseName: string | null
  lesson: Lesson
  threads: SideThread[]
  activeThread: number | null
  sideOpen: boolean
  open: boolean
  onClose: () => void
  onOpenThread: (thread: number | null) => void
  onEnd: () => void
}

function useMinutesSince(iso: string | null) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30_000)
    return () => clearInterval(t)
  }, [])
  return iso ? Math.max(0, Math.round((now - new Date(iso).getTime()) / 60_000)) : 0
}

/** Left column: the session plan, the loop for the current concept, side chat history. */
export function LoopRail({ session, courseName, lesson, threads, activeThread, sideOpen, open, onClose, onOpenThread, onEnd }: Props) {
  const minutes = useMinutesSince(session.started_at)
  const plan = session.chosen_plan ?? []
  const budget = session.proposed_plan?.budget_minutes
  const exam = daysUntil(session.proposed_plan?.exam_date ?? null)
  const locked = Boolean(lesson.openCheck)
  const steps = lesson.steps
  const progress = steps.length ? steps.filter((s) => s.state === 'done' || s.state === 'skipped').length / steps.length : 0
  const repairing = steps.some((s) => s.phase === 'DIAGNOSE')

  return (
    <aside className={`rail ${open ? 'open' : ''}`} aria-label="Session">
      <Link to={`/courses/${session.course_id}`} className="rail-back" onClick={onClose}>
        <Back /> {courseName ?? 'Course'}
      </Link>

      {plan.length > 0 && (
        <section>
          <div className="rail-caption">
            <span className="grow">Today</span>
            {/* An old session reopened later: the clock means nothing, show the plan instead. */}
            <span>{minutes <= Math.max(60, (budget ?? 60) * 2) ? `${minutes}${budget ? ` of ${budget}` : ''} min` : budget ? `${budget} min planned` : ''}</span>
          </div>
          <div className="plan-bars" aria-hidden="true">
            {plan.map((p, i) => {
              const fill = i < session.current_index || lesson.ended ? 1 : i === session.current_index ? progress : 0
              return (
                <span key={p.concept_id}>
                  <i style={{ width: `${Math.round(fill * 100)}%` }} />
                </span>
              )
            })}
          </div>
          <ol className="rail-concepts">
            {lesson.plan.map((p, i) => (
              <li key={p.conceptId} className={i === session.current_index && !lesson.ended ? 'current' : ''}>
                {p.label}
              </li>
            ))}
          </ol>
        </section>
      )}

      {steps.length > 0 && (
        <section aria-label="Lesson steps">
          <ol className="steps">
            {steps.map((s) => (
              <li key={s.phase} className={`step ${s.state} ${s.phase === 'DIAGNOSE' ? 'repair' : ''}`}>
                <div className="step-track">
                  <span className="step-dot" />
                  <span className="step-line" />
                </div>
                <div className="step-body">
                  <span className="step-label">{s.label}</span>
                  <AnimatePresence initial={false}>
                    {s.state === 'current' && s.sub && (
                      <motion.span key={s.sub} className="step-sub" variants={rise} initial="hidden" animate="shown" exit="gone">
                        {s.sub}
                      </motion.span>
                    )}
                  </AnimatePresence>
                </div>
              </li>
            ))}
          </ol>
          <p className="steps-note">
            <Retry />
            {lesson.review
              ? 'You are only re-taught what you miss.'
              : repairing
                ? 'After the repair, back to examples and a fresh check.'
                : 'Two failed checks loop back to examples.'}
          </p>
        </section>
      )}

      <section className={`rail-side ${locked ? 'locked' : ''}`} aria-label="Side chats">
        <div className="rail-side-head">
          <span className="rail-caption grow">Side chats</span>
          <AnimatePresence>
            {locked && (
              <motion.span className="paused-badge" variants={fadeThrough} initial="hidden" animate="shown" exit="gone">
                <Lock size={12} /> Paused
              </motion.span>
            )}
          </AnimatePresence>
        </div>
        <AnimatePresence initial={false}>
          {threads.map((t) => (
            <motion.button
              key={t.thread}
              layout
              variants={rise}
              initial="hidden"
              animate="shown"
              className={`thread-btn ${sideOpen && activeThread === t.thread && !locked ? 'on' : ''}`}
              disabled={locked}
              onClick={() => {
                onOpenThread(t.thread)
                onClose()
              }}
            >
              <Bubble />
              <span className="thread-title">{t.title || `Side chat ${t.thread}`}</span>
              <span className="thread-count">{t.events.filter((e) => e.type === 'message').length}</span>
            </motion.button>
          ))}
        </AnimatePresence>
        <button
          className={`thread-btn new ${sideOpen && activeThread === null && !locked ? 'on' : ''}`}
          disabled={locked}
          onClick={() => {
            onOpenThread(null)
            onClose()
          }}
        >
          <Plus />
          <span className="thread-title">New side chat</span>
          <span className="thread-count">/side</span>
        </button>
      </section>

      <footer className="rail-foot">
        <span>
          {session.mode === 'have_to' ? 'Have to study' : 'Want to study'}
          {exam !== null && ` · exam in ${exam} ${exam === 1 ? 'day' : 'days'}`}
        </span>
        {!lesson.ended && (
          <button className="btn small" onClick={onEnd}>
            End session
          </button>
        )}
      </footer>
    </aside>
  )
}
