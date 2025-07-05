import { useMatches } from '@tanstack/react-router'

export const useDominio = () => {
  const matches = useMatches()
  return matches.find(m => m.params?.dominio)?.params?.dominio
}