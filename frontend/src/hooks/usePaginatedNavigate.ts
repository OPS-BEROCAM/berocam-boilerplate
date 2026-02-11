import { useNavigate } from "@tanstack/react-router"
import { z } from "zod"

// Definimos el esquema de búsqueda
export const searchSchema = z.object({
  page: z.number().catch(1),
  q: z.string().catch(""),
})
 
type UsersSearch  = z.infer<typeof searchSchema>

export const usePaginatedNavigate = () => {
  const navigate = useNavigate()

  const setPage = (to: string, page: number, dominio: string) => {
    navigate({
      to,
      params: { dominio },
      search: (prev: UsersSearch) => ({ ...prev, page }), // 👈 Aquí el fix
    })
  }

  return { setPage }
}
