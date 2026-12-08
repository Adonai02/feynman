import { useState, type FormEvent } from 'react'
import { api } from '../api'
import type { Health } from '../types'

/** Shown while no Gemini API key is set: paste one, it is checked and saved, and the card goes away. */
export function KeySetup({ onSaved }: { onSaved: (health: Health) => void }) {
  const [key, setKey] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function save(e: FormEvent) {
    e.preventDefault()
    if (saving) return
    setSaving(true)
    setError(null)
    try {
      onSaved(await api<Health>('/settings/gemini-key', { method: 'PUT', json: { key: key.trim() } }))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="card stack key-setup" aria-label="API key setup">
      <div>
        <h2>Add your Gemini API key</h2>
        <p className="muted">
          Feynman uses Google's Gemini models to read your slides, teach and grade, so it needs a key before anything
          else works. You can create one at{' '}
          <a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">
            aistudio.google.com/apikey
          </a>
          .
        </p>
      </div>
      <form className="row-form" onSubmit={save}>
        <label>
          API key
          <input
            type="password"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            placeholder="Paste the key here"
            autoComplete="off"
            spellCheck={false}
          />
        </label>
        <button className="btn primary" disabled={key.trim().length < 8 || saving}>
          {saving ? 'Checking…' : 'Save'}
        </button>
      </form>
      {error && <p className="error-text small">{error}</p>}
      <p className="muted small">The key is stored only on this computer.</p>
    </section>
  )
}
