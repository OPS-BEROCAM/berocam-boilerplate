import { useQuery, useQueryClient } from "@tanstack/react-query"
import { ClientesService, UserPublic, } from "@/client"

function useClientesUsuario() {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData(["currentUser"]) as UserPublic | undefined

  return useQuery({
    queryKey: ["clientes", currentUser?.id],
    queryFn: async () => {
      if (!currentUser) throw new Error("No hay usuario")
      const cliente = await ClientesService.clientesObtenerClientePorUsuario(currentUser.id)
      return cliente
    },
    enabled: !!currentUser,
  })
}


export {useClientesUsuario};