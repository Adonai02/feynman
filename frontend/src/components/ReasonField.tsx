import { useState, type FormEvent } from 'react'

interface Props {
  /** The question the reason answers ("Why should this count as a pass?"). */
  prompt: string
  submitLabel: string
  onSubmit: (reason: string) => Promise<void> | void
  onCancel: () => void
}

/** One-line reason for overriding a grade, shown in place instead of a browser prompt. */
export function ReasonField({ prompt, submitLabel, onSubmit, onCancel }: Props) {
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    const r = reason.trim()
    if (!r || busy) return
    setBusy(true)
    try {
      await onSubmit(r)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="reason-field" onSubmit={submit}>
      <input
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        onKeyDown={(e) => e.key === 'Escape' && onCancel()}
        placeholder={prompt}
        aria-label={prompt}
        autoFocus
      />
      <button className="btn small" disabled={!reason.trim() || busy}>
        {submitLabel}
      </button>
      <button type="button" className="btn ghost small" onClick={onCancel}>
        Cancel
      </button>
    </form>
  )
}
