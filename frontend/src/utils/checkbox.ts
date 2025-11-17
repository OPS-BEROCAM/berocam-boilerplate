const normalizeChecked = (value: unknown): boolean => {
  // Caso típico: ya es un boolean
  if (typeof value === "boolean") return value

  // Caso objeto tipo { checked: ... }
  if (
    value &&
    typeof value === "object" &&
    "checked" in (value as { checked?: unknown })
  ) {
    return normalizeChecked((value as { checked?: unknown }).checked)
  }

  // Caso string estilo "indeterminate"
  if (value === "indeterminate") return false

  // Fallback genérico
  return !!value
}
