import { useQuery, useQueryClient } from "@tanstack/react-query"
import { CuentasService, type UserPublic } from "@/client"

function useCuentasUsuario() {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData(["currentUser"]) as UserPublic | undefined

  return useQuery({
    queryKey: ["cuentas", currentUser?.id],
    queryFn: async () => {
      if (!currentUser) throw new Error("No hay usuario")
      return await CuentasService.cuentasObtenerCuentasPorUsuario(currentUser.id)
    },
    enabled: !!currentUser,
  })
}

export { useCuentasUsuario }
