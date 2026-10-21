import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Page } from '../types'

export type SlideRef = { pageId: number } | { courseId: number; shortName: string; pageNo: number }

/** Loads one page (by id, or by deck short name + page number as cited by the tutor). */
export function useSlide(slide: SlideRef | null): { page: Page | null; error: string | null } {
  const path = !slide
    ? null
    : 'pageId' in slide
      ? `/pages/${slide.pageId}`
      : `/courses/${slide.courseId}/pages/lookup?short_name=${encodeURIComponent(slide.shortName)}&page_no=${slide.pageNo}`
  const [loaded, setLoaded] = useState<{ path: string; page: Page | null; error: string | null } | null>(null)

  useEffect(() => {
    if (!path) return
    let live = true
    api<Page>(path).then(
      (page) => live && setLoaded({ path, page, error: null }),
      (e) => live && setLoaded({ path, page: null, error: e.message }),
    )
    return () => {
      live = false
    }
  }, [path])

  return loaded && loaded.path === path ? loaded : { page: null, error: null }
}
