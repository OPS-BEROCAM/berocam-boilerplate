import { useEffect, useState } from "react"

export function useTimezone(): string {
  const [timezone, setTimezone] = useState("")

  useEffect(() => {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone
    setTimezone(tz)
  }, [])

  return timezone
}