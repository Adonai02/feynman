import type { Transition, Variants } from 'motion/react'

/** Material 3 easing; the same values are CSS variables in index.css (--ease-*, --dur-*). */
export const EASE = {
  standard: [0.2, 0, 0, 1],
  decel: [0.05, 0.7, 0.1, 1],
  accel: [0.3, 0, 0.8, 0.15],
} as const

export const DUR = { short: 0.2, medium: 0.4, long: 0.55 }

/** Delay for the i-th item of a group that appears together. */
export const stagger = (i: number) => Math.min(i, 4) * 0.11

/** New content: slides up a little and fades in. */
export const rise: Variants = {
  hidden: { opacity: 0, y: 14 },
  shown: (delay: number = 0) => ({
    opacity: 1,
    y: 0,
    transition: { duration: 0.45, ease: EASE.decel, delay },
  }),
  gone: { opacity: 0, transition: { duration: DUR.short, ease: EASE.accel } },
}

/** Swapping one thing for another in the same place (tab content, a label). */
export const fadeThrough: Variants = {
  hidden: { opacity: 0, scale: 0.985 },
  shown: { opacity: 1, scale: 1, transition: { duration: 0.32, ease: EASE.decel } },
  gone: { opacity: 0, transition: { duration: 0.12, ease: EASE.accel } },
}

/** A container growing from or shrinking to nothing (finished phases, the side chat stack). */
export const collapse: Variants = {
  hidden: { height: 0, opacity: 0 },
  shown: {
    height: 'auto',
    opacity: 1,
    transition: { height: { duration: DUR.long, ease: EASE.standard }, opacity: { duration: DUR.medium, delay: 0.08 } },
  },
  gone: {
    height: 0,
    opacity: 0,
    transition: { height: { duration: DUR.long, ease: EASE.standard }, opacity: { duration: DUR.short } },
  },
}

export const layoutSpring: Transition = { type: 'spring', bounce: 0.15, duration: DUR.medium }
