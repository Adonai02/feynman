import { motion } from 'motion/react'
import { SimulationCard, type SimAction } from '../components/SimulationCard'
import { SlideContent } from '../components/SlideViewer'
import { useSlide } from '../components/useSlide'
import { layoutSpring } from '../motion'
import { Close, Expand } from './icons'
import type { SimItem } from './lesson'

export type WorkbenchItem =
  | { key: string; kind: 'sim'; sim: SimItem }
  | { key: string; kind: 'slide'; shortName: string; pageNo: number }

interface Props {
  courseId: number
  items: WorkbenchItem[]
  active: string | null
  open: boolean
  wide: boolean
  /** The newest simulation reports what the learner does; a simulation stays locked until they predict. */
  activeSimId: number | null
  isSimLocked: (sim: SimItem) => boolean
  onSimAction: (a: SimAction) => void
  onSelect: (key: string) => void
  onCloseItem: (key: string) => void
  onClose: () => void
  onToggleWide: () => void
}

/**
 * Right-hand panel for simulations and cited slides. Every item stays mounted so a
 * simulation keeps its state when you switch tabs; only the visible one is shown.
 */
export function Workbench({ courseId, items, active, open, wide, activeSimId, isSimLocked, onSimAction, onSelect, onCloseItem, onClose, onToggleWide }: Props) {
  return (
    <aside className={`workbench ${open ? '' : 'closed'} ${wide ? 'wide' : ''}`} aria-label="Workbench" inert={!open}>
      <div className="wb-inner">
        <div className="wb-card">
          <div className="wb-bar">
            <div className="wb-tabs" role="tablist">
              {items.map((it) => {
                const on = it.key === active
                return (
                  <button key={it.key} role="tab" aria-selected={on} className={`wb-tab ${on ? 'on' : ''}`} onClick={() => onSelect(it.key)}>
                    {on && <motion.span layoutId="wb-tab-pill" className="wb-tab-pill" transition={layoutSpring} />}
                    <span>{it.kind === 'sim' ? it.sim.title : `${it.shortName} p.${it.pageNo}`}</span>
                    {it.kind === 'slide' && (
                      <span
                        className="wb-tab-close"
                        role="button"
                        aria-label="Close slide"
                        onClick={(e) => {
                          e.stopPropagation()
                          onCloseItem(it.key)
                        }}
                      >
                        <Close size={10} />
                      </span>
                    )}
                  </button>
                )
              })}
            </div>
            <span className="grow" />
            <button className="icon-btn" aria-label={wide ? 'Make narrower' : 'Make wider'} onClick={onToggleWide}>
              <Expand />
            </button>
            <button className="icon-btn" aria-label="Close workbench" onClick={onClose}>
              <Close />
            </button>
          </div>
          {items.map((it) => (
            <div key={it.key} className={`wb-pane ${it.key === active ? 'on' : ''}`} role="tabpanel">
              {it.kind === 'sim' ? (
                <>
                  <div className="wb-pane-head">
                    <h2>{it.sim.title}</h2>
                    <p className="muted small">What you try here goes to the tutor with your next message.</p>
                  </div>
                  <SimulationCard
                    simId={it.sim.simId}
                    title={it.sim.title}
                    prediction={it.sim.prediction}
                    locked={isSimLocked(it.sim)}
                    active={it.sim.simId === activeSimId}
                    onAction={onSimAction}
                  />
                </>
              ) : (
                <SlidePane courseId={courseId} shortName={it.shortName} pageNo={it.pageNo} />
              )}
            </div>
          ))}
        </div>
      </div>
    </aside>
  )
}

function SlidePane({ courseId, shortName, pageNo }: { courseId: number; shortName: string; pageNo: number }) {
  const { page, error } = useSlide({ courseId, shortName, pageNo })
  return (
    <>
      <div className="wb-pane-head">
        <h2>{page?.label ?? `${shortName} p.${pageNo}`}</h2>
        <p className="muted small">Cited by the tutor</p>
      </div>
      <div className="wb-scroll">
        <SlideContent page={page} error={error} />
      </div>
    </>
  )
}
