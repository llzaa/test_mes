/**
 * MES brand mark — inline SVG so the outer hexagon inherits `currentColor`.
 *
 * Wrap in any element that sets a text color (`text-accent` for lime, the
 * canonical brand variant) and the hexagon + "MES" wordmark pick it up.
 * The "/ цех" subtitle is pinned to slate (#64748B) so it stays muted
 * regardless of wrapper color. Inner stroke + centre circle are pinned to
 * `#1c1c1c` (bg-primary) so they remain visible on a lime fill on dark
 * surfaces. Light-theme support would require lifting these to CSS vars.
 *
 * Specs match `MES Design System-handoff/assets/logo.svg` (wordmark
 * weight 600 / 15px, subtitle 11px Mono / slate-500), with the project
 * font swap Plex Sans → Inter, Plex Mono → JetBrains Mono.
 */
interface MesLogoProps {
  /** `full` = hexagon + "MES" wordmark + "/ цех" subtitle (120×28). `mark` = hexagon only (28×28). */
  variant?: 'full' | 'mark'
  /** Pixel height. Width auto-scales via viewBox. */
  size?: number
  className?: string
}

export function MesLogo({ variant = 'full', size = 22, className }: MesLogoProps) {
  if (variant === 'mark') {
    return (
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 28 28"
        fill="none"
        height={size}
        width={size}
        className={className}
        role="img"
        aria-label="MES"
      >
        <path
          d="M14 2 L23.5 7 L23.5 17 L14 22 L4.5 17 L4.5 7 Z"
          fill="currentColor"
          stroke="currentColor"
          strokeWidth="0.5"
          strokeLinejoin="round"
        />
        <path
          d="M14 5 L20.5 8.5 L20.5 15.5 L14 19 L7.5 15.5 L7.5 8.5 Z"
          fill="none"
          stroke="#1c1c1c"
          strokeWidth="1.2"
          strokeLinejoin="round"
          opacity="0.5"
        />
        <circle cx="14" cy="12" r="3.2" fill="#1c1c1c" />
      </svg>
    )
  }
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 120 28"
      fill="none"
      height={size}
      className={className}
      role="img"
      aria-label="MES"
    >
      <path
        d="M14 2 L23.5 7 L23.5 17 L14 22 L4.5 17 L4.5 7 Z"
        fill="currentColor"
        stroke="currentColor"
        strokeWidth="0.5"
        strokeLinejoin="round"
      />
      <path
        d="M14 5 L20.5 8.5 L20.5 15.5 L14 19 L7.5 15.5 L7.5 8.5 Z"
        fill="none"
        stroke="#1c1c1c"
        strokeWidth="1.2"
        strokeLinejoin="round"
        opacity="0.5"
      />
      <circle cx="14" cy="12" r="3.2" fill="#1c1c1c" />
      <text
        x="33"
        y="19"
        fontFamily="Inter, sans-serif"
        fontSize="15"
        fontWeight="600"
        fill="currentColor"
        letterSpacing="-0.01em"
      >
        MES
      </text>
      <text
        x="70"
        y="19"
        fontFamily="JetBrains Mono, monospace"
        fontSize="11"
        fontWeight="500"
        fill="#64748B"
      >
        / цех
      </text>
    </svg>
  )
}
