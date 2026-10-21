import { useEffect } from 'react'
import type { Page } from '../types'
import { useSlide, type SlideRef } from './useSlide'

export type { SlideRef }

export function SlideContent({ page, error }: { page: Page | null; error: string | null }) {
  if (error) return <p className="error-text">{error}</p>
  if (!page) return <p className="muted small">Loading…</p>
  return (
    <>
      <img className="slide-img" src={page.image_url} alt={page.label} />
      {page.figure_description && (
        <p className="muted small">
          <strong>Figure (as the tutor sees it):</strong> {page.figure_description}
        </p>
      )}
    </>
  )
}

export function SlideViewer({ slide, onClose }: { slide: SlideRef | null; onClose: () => void }) {
  const { page, error } = useSlide(slide)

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
        <SlideContent page={page} error={error} />
      </div>
    </div>
  )
}
