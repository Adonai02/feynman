import { useState, type ReactNode } from 'react'

interface Props {
  /** The quiet first button. */
  label: string
  /** The button that actually does it; say what happens ("Delete course for good"). */
  confirmLabel: string
  /** What will be removed and what is kept. */
  note: ReactNode
  disabled?: boolean
  title?: string
  onConfirm: () => Promise<void> | void
}

/** A destructive action that needs a second, clearly labeled click instead of a browser dialog. */
export function ConfirmButton({ label, confirmLabel, note, disabled, title, onConfirm }: Props) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)

  async function run() {
    setBusy(true)
    try {
      await onConfirm()
    } finally {
      setBusy(false)
      setAsking(false)
    }
  }

  if (!asking) {
    return (
      <button type="button" className="btn link small quiet" disabled={disabled} title={title} onClick={() => setAsking(true)}>
        {label}
      </button>
    )
  }
  return (
    <span className="confirm-inline" role="group" aria-label={label}>
      <span className="muted small">{note}</span>
      <button type="button" className="btn small danger" disabled={busy} onClick={run}>
        {busy ? 'Working…' : confirmLabel}
      </button>
      <button type="button" className="btn ghost small" disabled={busy} onClick={() => setAsking(false)}>
        Cancel
      </button>
    </span>
  )
}
