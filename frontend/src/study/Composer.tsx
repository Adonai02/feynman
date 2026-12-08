import { AnimatePresence, motion } from 'motion/react'
import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { CONFIDENCE_LABEL } from '../api'
import { collapse, fadeThrough } from '../motion'
import type { Confidence } from '../types'
import { Close, Send, Trend } from './icons'
import type { OpenCheck } from './lesson'

interface Props {
  check: OpenCheck | null
  busy: boolean
  disabled: boolean
  needsRetry: boolean
  simActions: number
  /** `confidence` is set only for an answer to an open check. */
  onSend: (text: string, confidence?: Confidence) => void
  onShareSim: () => void
  onClearSim: () => void
  onSide: (text: string) => void
  onNotice: (text: string) => void
}

/** The main input. While a check is open it turns into a graded answer box. */
export function Composer({ check, busy, disabled, needsRetry, simActions, onSend, onShareSim, onClearSim, onSide, onNotice }: Props) {
  const [text, setText] = useState('')
  // How sure the learner is, asked before the grade is shown; picked again for every answer.
  const [confidence, setConfidence] = useState<Confidence | null>(null)
  const graded = Boolean(check)
  const needsConfidence = graded && confidence === null

  function submit(e?: FormEvent) {
    e?.preventDefault()
    const t = text.trim()
    if (!t || busy || disabled) return
    const side = /^\/side\b\s*/.exec(t)
    if (side) {
      if (graded) return onNotice('Side chat is paused until you answer the check.')
      const question = t.slice(side[0].length)
      setText('')
      onSide(question)
      return
    }
    if (needsConfidence) return onNotice('How sure are you? Pick one before you submit.')
    setText('')
    setConfidence(null)
    onSend(t, graded ? (confidence ?? undefined) : undefined)
  }

  function onKey(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      submit()
    }
  }

  const placeholder = busy
    ? 'Waiting for the tutor…'
    : needsRetry
      ? 'Retry the last turn first'
      : graded
        ? check?.kind === 'explain_back'
          ? 'Explain it in your own words…'
          : 'Your answer, from memory…'
        : 'Your answer…'

  return (
    <>
      <AnimatePresence initial={false}>
        {graded && (
          <motion.div key="graded" className="graded-label" variants={collapse} initial="hidden" animate="shown" exit="gone">
            <span>Graded answer · attempt {check?.attempt} of 2 · this counts toward mastery</span>
          </motion.div>
        )}
      </AnimatePresence>
      <form className={`composer ${graded ? 'graded' : ''}`} onSubmit={submit}>
        <label className="composer-field">
          <span className="sr-only">{graded ? 'Graded answer' : 'Message to the tutor'}</span>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKey}
            placeholder={placeholder}
            rows={2}
            disabled={disabled}
          />
          {graded && (
            <span className="confidence" role="group" aria-label="How sure are you?">
              <span className={`confidence-hint ${needsConfidence ? 'ask' : ''}`}>How sure are you?</span>
              <span className="segmented">
                {(['low', 'medium', 'high'] as Confidence[]).map((c) => (
                  <button
                    key={c}
                    type="button"
                    className={confidence === c ? 'on' : ''}
                    aria-pressed={confidence === c}
                    disabled={disabled}
                    onClick={() => setConfidence(c)}
                  >
                    {CONFIDENCE_LABEL[c]}
                  </button>
                ))}
              </span>
            </span>
          )}
          <span className="composer-meta">
            <AnimatePresence initial={false} mode="popLayout">
              {simActions > 0 && (
                <motion.span key="sim" className="sim-chip" variants={fadeThrough} initial="hidden" animate="shown" exit="gone">
                  <Trend size={12} />
                  {simActions} simulation {simActions === 1 ? 'action' : 'actions'} attached
                  <button type="button" className="btn link small" disabled={busy || disabled} onClick={onShareSim}>
                    Share now
                  </button>
                  <button type="button" className="icon-btn" aria-label="Clear simulation actions" onClick={onClearSim} style={{ width: 22, height: 22 }}>
                    <Close size={10} />
                  </button>
                </motion.span>
              )}
            </AnimatePresence>
            <span>
              {graded ? 'Enter to submit for grading · Shift+Enter for a new line' : 'Enter to send · /side to ask something off the record'}
            </span>
          </span>
        </label>
        <button
          className="send-btn"
          aria-label={graded ? 'Submit answer' : 'Send'}
          title={needsConfidence ? 'How sure are you?' : undefined}
          disabled={busy || disabled || !text.trim() || needsConfidence}
        >
          <Send />
        </button>
      </form>
    </>
  )
}
