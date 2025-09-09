// "@/components/ui/arrowupicon.tsx"
import * as React from "react"

export function ArrowUpIcon(
  props: React.SVGProps<SVGSVGElement>
) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="1em"         // escala con font-size
      height="1em"
      fill="none"
      stroke="currentColor"  // hereda color
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...props}
    >
      <path d="M12 19V5M12 5l-7 7M12 5l7 7" />
    </svg>
  )
}
