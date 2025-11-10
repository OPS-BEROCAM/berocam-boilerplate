// src/components/Common/PhoneDisplay.tsx
import { Flex, Text } from "@chakra-ui/react"
import { parsePhoneNumberFromString } from "libphonenumber-js"
import { FlagImage } from "react-international-phone"

type PhoneDisplayProps = {
  value?: string | null
  emptyLabel?: string
}

export function PhoneDisplay({ value, emptyLabel = "N/D" }: PhoneDisplayProps) {
  if (!value) {
    return <Text color="gray.400">{emptyLabel}</Text>
  }

  const digits = value.replace(/\D/g, "")
  if (!digits) {
    return <Text color="gray.400">{emptyLabel}</Text>
  }

  const rawE164 = "+" + digits

  let formatted = rawE164
  let iso2: string | undefined

  try {
    const phone = parsePhoneNumberFromString(rawE164)
    if (phone) {
      // 👇 AQUÍ LA CLAVE: imitamos el formato del input
      const national = phone.formatNational()              // "(829) 333-4455"
      const callingCode = phone.countryCallingCode ?? ""   // "1"
      formatted = callingCode ? `+${callingCode} ${national}` : national

      iso2 = phone.country?.toLowerCase() ?? undefined     // "do", "es", ...
    }
  } catch {
    // dejamos formatted = rawE164
  }

  return (
    <Flex align="center" gap={2} minW={0}>
      {iso2 && (
        <FlagImage
          iso2={iso2}
          size="20px"
        />
      )}
      <Text
        as="span"
        fontSize="sm"
        style={{
          whiteSpace: "nowrap",
          overflow: "hidden",
          textOverflow: "ellipsis",
        }}
      >
        {formatted}
      </Text>
    </Flex>
  )
}
