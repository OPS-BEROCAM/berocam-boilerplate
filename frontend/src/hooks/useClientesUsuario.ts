import { useQuery, useQueryClient } from "@tanstack/react-query"
import { ClientesService } from "@/client"

function useClientesUsuario() {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData(["currentUser"])

  return useQuery({
    queryKey: ["clientes", currentUser?.id],
    queryFn: () =>
      currentUser
        ? ClientesService.clientesObtenerClientePorUsuario(currentUser.id)
        : Promise.reject("No hay usuario"),
    enabled: !!currentUser,
  })
}


export {useClientesUsuario}