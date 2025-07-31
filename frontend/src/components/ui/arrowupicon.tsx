import { Icon } from "@chakra-ui/react"
import type { IconProps } from "@chakra-ui/react"

export function ArrowUpIcon(props: IconProps) {
  return (
    <Icon viewBox="0 0 24 24" fill="currentColor" {...props}>
      <path
        d="M12 4L5 11h5v9h4v-9h5l-7-7z"
        fill="currentColor"
      />
    </Icon>
  )
}