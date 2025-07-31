// src/hooks/useDominio.ts
import { useParams } from "@/hooks/useParams"

export const useDominio = (): string | undefined => {
  const { dominio } = useParams<{ dominio?: string }>()
  return dominio
}
