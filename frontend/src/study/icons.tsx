/** Small stroke icons; they take the current text color. */

type P = { size?: number; className?: string }

const base = (size: number) => ({
  width: size,
  height: size,
  viewBox: '0 0 16 16',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.6,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  'aria-hidden': true,
})

export const ChevronDown = ({ size = 14, className }: P) => (
  <svg {...base(size)} className={className}>
    <path d="M4 6l4 4 4-4" />
  </svg>
)
export const ChevronUp = ({ size = 14 }: P) => (
  <svg {...base(size)}>
    <path d="M4 10l4-4 4 4" />
  </svg>
)
export const Back = ({ size = 16 }: P) => (
  <svg {...base(size)}>
    <path d="M10 3.5L5.5 8l4.5 4.5" />
  </svg>
)
export const Lock = ({ size = 14 }: P) => (
  <svg {...base(size)} strokeWidth={1.5}>
    <rect x="3" y="7" width="10" height="7" rx="1.5" />
    <path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" />
  </svg>
)
export const Bubble = ({ size = 14 }: P) => (
  <svg {...base(size)} strokeWidth={1.4}>
    <path d="M3 3.5h10v7H7.5L4.5 13v-2.5H3z" />
  </svg>
)
export const Plus = ({ size = 14 }: P) => (
  <svg {...base(size)}>
    <path d="M8 3.5v9M3.5 8h9" />
  </svg>
)
export const Check = ({ size = 14 }: P) => (
  <svg {...base(size)} strokeWidth={2}>
    <path d="M3.5 8.5l3 3 6-7" />
  </svg>
)
export const Close = ({ size = 14 }: P) => (
  <svg {...base(size)}>
    <path d="M4 4l8 8M12 4l-8 8" />
  </svg>
)
export const Retry = ({ size = 14 }: P) => (
  <svg {...base(size)} strokeWidth={1.4}>
    <path d="M13 5.5A5.5 5.5 0 1 0 13.5 9" />
    <path d="M13.5 2.5v3.2h-3.2" />
  </svg>
)
export const Send = ({ size = 18 }: P) => (
  <svg {...base(size)} strokeWidth={1.8}>
    <path d="M8 13V3M3.5 7.5L8 3l4.5 4.5" />
  </svg>
)
export const Menu = ({ size = 18 }: P) => (
  <svg {...base(size)}>
    <path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11" />
  </svg>
)
export const Panel = ({ size = 16 }: P) => (
  <svg {...base(size)} strokeWidth={1.4}>
    <rect x="2" y="2.5" width="12" height="11" rx="2" />
    <path d="M9.5 2.5v11" />
  </svg>
)
export const Expand = ({ size = 16 }: P) => (
  <svg {...base(size)} strokeWidth={1.5}>
    <path d="M9.5 2.5h4v4M6.5 13.5h-4v-4M13.5 2.5L9 7M2.5 13.5L7 9" />
  </svg>
)
export const Trend = ({ size = 14 }: P) => (
  <svg {...base(size)}>
    <path d="M2.5 12.5l3.5-4 3 2.5 4.5-6" />
  </svg>
)
