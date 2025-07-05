// src/hooks/useRoles.ts
import { useQuery } from "@tanstack/react-query"
import { RolesService } from "@/client" // ajústalo a tu estructura

export const useRoles = () => {
  return useQuery({
    queryKey: ["roles"],
    queryFn: () => RolesService.rolesGetRoles(), // o listarRoles(), según tu client
    staleTime: 5 * 60 * 1000, // opcional: 5 minutos
  })
}
