import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Markdown } from '../components/Markdown'
import { collapse, rise } from '../motion'
import { Sources } from './Cards'
import { ChevronDown, ChevronUp, Lock } from './icons'
import type { SideThread } from './lesson'

interface Props {
  thread: SideThread | null
  open: boolean
  locked: boolean
  busy: boolean
  hasThreads: boolean
  error: string | null
  onToggle: () => void
  onSend: (text: string) => void
  onCite: (shortName: string, pageNo: number) => void
}

/**
 * The active side chat, docked above the composer. It never changes the lesson, and it is
 * paused while a graded check is open (it could hand over the answer).
 */
export function SideChatStack({ thread, open, locked, busy, hasThreads, error, onToggle, onSend, onCite }: Props) {
  const [text, setText] = useState('')
  const log = useRef<HTMLDivElement>(null)
  const count = thread?.events.length ?? 0

  useEffect(() => {
    log.current?.scrollTo({ top: log.current.scrollHeight, behavior: 'smooth' })
  }, [count, busy, open])

  function submit(e: FormEvent) {
    e.preventDefault()
    const t = text.trim()
    if (!t || busy) return
    setText('')
    onSend(t)
  }

  const title = thread?.title || 'New side chat'

  return (
    <>
      <AnimatePresence initial={false}>
        {locked && (open || hasThreads) && (
          <motion.div key="locked" className="side-chip locked" role="status" variants={rise} initial="hidden" animate="shown" exit="gone">
            <Lock /> <span>Side chat is paused until you answer the check</span>
          </motion.div>
        )}
      </AnimatePresence>
      <AnimatePresence initial={false}>
        {!locked && !open && hasThreads && (
          <motion.button key="chip" className="side-chip" onClick={onToggle} variants={rise} initial="hidden" animate="shown" exit="gone">
            <span>Side chat · {title}</span>
            <ChevronUp />
          </motion.button>
        )}
      </AnimatePresence>
      <AnimatePresence initial={false}>
        {!locked && open && (
          <motion.div key="panel" variants={collapse} initial="hidden" animate="shown" exit="gone" style={{ overflow: 'hidden', padding: 2, margin: -2 }}>
            <section className="side-stack" aria-label="Side chat">
              <div className="side-stack-head">
                <strong>Side chat</strong>
                <span className="hint">Off the record · doesn't change the lesson</span>
                <button className="icon-btn" aria-label="Collapse side chat" onClick={onToggle}>
                  <ChevronDown />
                </button>
              </div>
              <div className="side-log" ref={log}>
                {count === 0 && <p className="muted small">Ask anything without derailing the lesson.</p>}
                {thread?.events.map((e, i) =>
                  e.type === 'message' ? (
                    e.role === 'learner' ? (
                      <p key={i} className="q pre">
                        {e.text}
                      </p>
                    ) : (
                      <Markdown key={i} text={e.text} onCite={onCite} />
                    )
                  ) : e.type === 'tangent' ? (
                    <p key={i} className="note">
                      Saved for later: {e.text}
                    </p>
                  ) : e.type === 'sources' ? (
                    <Sources key={i} sources={e.sources} />
                  ) : e.type === 'error' ? (
                    <p key={i} className="error-text small">
                      {e.message}
                    </p>
                  ) : null,
                )}
                {busy && (
                  <div className="dots" aria-label="Thinking">
                    <span />
                    <span />
                    <span />
                  </div>
                )}
                {error && <p className="error-text small">{error}</p>}
              </div>
              <form className="side-form" onSubmit={submit}>
                <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Ask on the side…" aria-label="Side chat message" autoFocus />
              </form>
            </section>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}
