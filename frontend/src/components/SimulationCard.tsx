import { useEffect, useRef, useState } from 'react'

export interface SimAction {
  name: string
  data: unknown
}

const MAX_NAME = 64
const MAX_DATA_CHARS = 500

interface Props {
  simId: number
  title: string
  prediction: string
  /** Locked until the learner has answered the prediction in the chat. */
  locked: boolean
  /** Only the newest simulation reports what the learner does. */
  active: boolean
  onAction: (a: SimAction) => void
}

/**
 * A generated simulation in a sandboxed iframe: scripts only, no same-origin access, and the
 * server's CSP blocks the network. It talks to us through postMessage; only messages that
 * come from this iframe's own window are read.
 */
export function SimulationCard({ simId, title, prediction, locked, active, onAction }: Props) {
  const frame = useRef<HTMLIFrameElement>(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    function onMessage(e: MessageEvent) {
      if (e.source !== frame.current?.contentWindow || !e.data || typeof e.data !== 'object') return
      if (e.data.feynman === 'ready') setReady(true)
      if (e.data.feynman !== 'event' || !active || locked) return
      const name = typeof e.data.name === 'string' ? e.data.name.slice(0, MAX_NAME) : ''
      if (!name) return
      let data: unknown = null
      try {
        const json = JSON.stringify(e.data.data ?? null)
        if (json.length <= MAX_DATA_CHARS) data = JSON.parse(json)
      } catch {
        /* unserializable data: keep the name only */
      }
      onAction({ name, data })
    }
    window.addEventListener('message', onMessage)
    return () => window.removeEventListener('message', onMessage)
  }, [active, locked, onAction])

  return (
    <div className="sim-stage">
      {/* inert: a locked simulation cannot be reached with the keyboard either */}
      <iframe ref={frame} title={title} src={`/api/simulations/${simId}/html`} sandbox="allow-scripts" inert={locked} />
      {!ready && !locked && <p className="sim-loading muted small">Loading…</p>}
      {locked && (
        <div className="sim-lock">
          <span className="label">Predict first</span>
          <p className="prediction">{prediction}</p>
          <p className="muted small">Answer in the chat to unlock the simulation.</p>
        </div>
      )}
    </div>
  )
}
