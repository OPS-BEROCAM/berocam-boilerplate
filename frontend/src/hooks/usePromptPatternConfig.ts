// hooks/usePromptPatternConfig.ts
import { useQuery } from "@tanstack/react-query"

export type PatternConfigResponse = {
  patrones: string[]
  agentes: string[]
  bloques: string[]
  relaciones: {
    patron_agentes: Record<string, string[]>
    agente_bloques: Record<string, string[]>
  }
}

export function usePromptPatternConfig() {
  return useQuery({
    queryKey: ["promptPatternConfig"],
    queryFn: async () => {
      const res = await fetch("/api/v1/prompt-blocks/config/patterns")
      if (!res.ok) {
        throw new Error("Error cargando configuración de patrones")
      }
      return (await res.json()) as PatternConfigResponse
    },
  })
}
