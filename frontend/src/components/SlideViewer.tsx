import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Page } from '../types'

export type SlideRef = { pageId: number } | { courseId: number; shortName: string; pageNo: number }

export function SlideViewer({ slide, onClose }: { slide: SlideRef | null; onClose: () => void }) {
  const [page, setPage] = useState<Page | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!slide) return
    setPage(null)
    setError(null)
    const path =
      'pageId' in slide
        ? `/pages/${slide.pageId}`
        : `/courses/${slide.courseId}/pages/lookup?short_name=${encodeURIComponent(slide.shortName)}&page_no=${slide.pageNo}`
    api<Page>(path).then(setPage, (e) => setError(e.message))
  }, [slide])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  if (!slide) return null
  return (
    <div className="overlay" onClick={onClose}>
      <div className="slide-viewer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Slide">
        <div className="slide-viewer-head">
          <strong>{page?.label ?? 'Slide'}</strong>
          <button className="btn ghost" onClick={onClose}>
            Close
          </button>
        </div>
        {error && <p className="error-text">{error}</p>}
        {page && (
          <>
            <img src={page.image_url} alt={page.label} />
            {page.figure_description && (
              <p className="muted small">
                <strong>Figure (as the tutor sees it):</strong> {page.figure_description}
              </p>
            )}
          </>
        )}
      </div>
    </div>
  )
}
