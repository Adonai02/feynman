import { useEffect, useRef, useState, type DragEvent } from 'react'
import { api } from '../api'
import { ConfirmButton } from '../components/ConfirmButton'
import type { Course, DocumentRow } from '../types'

export function MaterialsTab({ course, onChange }: { course: Course; onChange: () => void }) {
  const [docs, setDocs] = useState<DocumentRow[]>(course.documents ?? [])
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [dragOver, setDragOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)

  const busy = docs.some((d) => d.status === 'pending' || d.status === 'processing')

  useEffect(() => {
    if (!busy) return
    const t = setInterval(async () => {
      const next = await api<DocumentRow[]>(`/courses/${course.id}/documents`)
      setDocs(next)
      if (!next.some((d) => d.status === 'pending' || d.status === 'processing')) onChange()
    }, 2000)
    return () => clearInterval(t)
  }, [busy, course.id, onChange])

  async function upload(files: FileList | File[]) {
    const pdfs = Array.from(files).filter((f) => f.name.toLowerCase().endsWith('.pdf'))
    if (!pdfs.length) {
      setError('Only PDF files are supported for now.')
      return
    }
    setError(null)
    setUploading(true)
    const form = new FormData()
    pdfs.forEach((f) => form.append('files', f))
    try {
      await api(`/courses/${course.id}/documents`, { method: 'POST', body: form })
      setDocs(await api<DocumentRow[]>(`/courses/${course.id}/documents`))
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setUploading(false)
    }
  }

  async function retry(id: number) {
    await api(`/documents/${id}/retry`, { method: 'POST' })
    setDocs(await api<DocumentRow[]>(`/courses/${course.id}/documents`))
  }

  async function remove(id: number) {
    setError(null)
    try {
      await api(`/documents/${id}`, { method: 'DELETE' })
      setDocs(await api<DocumentRow[]>(`/courses/${course.id}/documents`))
      onChange()
    } catch (e) {
      setError((e as Error).message)
    }
  }

  function onDrop(e: DragEvent) {
    e.preventDefault()
    setDragOver(false)
    upload(e.dataTransfer.files)
  }

  return (
    <div className="stack">
      <div
        className={`dropzone ${dragOver ? 'over' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          setDragOver(true)
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={onDrop}
        onClick={() => input.current?.click()}
        role="button"
        tabIndex={0}
      >
        <input
          ref={input}
          type="file"
          accept="application/pdf"
          multiple
          hidden
          onChange={(e) => e.target.files && upload(e.target.files)}
        />
        <strong>{uploading ? 'Uploading…' : 'Drop lecture PDFs here'}</strong>
        <span className="muted small">
          or click to choose files. Each slide is read, figures are described, and concepts are extracted.
        </span>
      </div>
      {error && <p className="error-text">{error}</p>}

      {docs.length > 0 && (
        <table className="table">
          <thead>
            <tr>
              <th>Deck</th>
              <th>Pages</th>
              <th>Status</th>
              <th>
                <span className="sr-only">Remove</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.id}>
                <td>
                  <strong>{d.short_name}</strong> <span className="muted small">{d.filename}</span>
                </td>
                <td>{d.page_count ?? '—'}</td>
                <td>
                  {d.status === 'ready' && <span className="pill ok">Ready</span>}
                  {(d.status === 'pending' || d.status === 'processing') && (
                    <span className="pill busy">{d.progress ?? 'Queued'}…</span>
                  )}
                  {d.status === 'failed' && (
                    <span>
                      <span className="pill bad">Failed</span> <span className="muted small">{d.error}</span>{' '}
                      <button className="btn small" onClick={() => retry(d.id)}>
                        Retry
                      </button>
                    </span>
                  )}
                </td>
                <td className="row-actions">
                  {d.status === 'pending' || d.status === 'processing' ? null : (
                    <ConfirmButton
                      label="Remove"
                      confirmLabel="Remove this deck"
                      note="The slides are removed. Concepts and progress are kept."
                      onConfirm={() => remove(d.id)}
                    />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
