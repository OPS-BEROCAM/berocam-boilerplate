// src/hooks/useParams.ts
import { useMatches } from "@tanstack/react-router"

export const useParams = <T extends Record<string, any> = Record<string, string>>() => {
  const matches = useMatches()

  const lastMatchWithParams = [...matches]
    .reverse()
    .find(m => m.params && Object.keys(m.params).length > 0)

  // Devuelve los parámetros o un objeto vacío del tipo esperado
  return (lastMatchWithParams?.params ?? {}) as T
}
