// src/utils/phone.ts
import { parsePhoneNumberFromString } from "libphonenumber-js"

/**
 * Recibe un número "feo" almacenado (solo dígitos, con código de país, sin '+')
 * y lo devuelve en formato internacional legible, tipo:
 *
 *   "18095551234" -> "+1 809 555 1234"
 *   "34678901234" -> "+34 678 90 12 34"
 */
export function formatPhoneInternationalFromStored(
  stored?: string | null,
): string {
  if (!stored) return ""

  // Nos aseguramos de quedarnos solo con dígitos
  const digits = stored.replace(/\D/g, "")
  if (!digits) return ""

  try {
    const phone = parsePhoneNumberFromString("+" + digits)
    if (!phone) return "+" + digits
    return phone.formatInternational()
  } catch {
    // Si algo falla, devolvemos algo razonable
    return "+" + digits
  }
}
