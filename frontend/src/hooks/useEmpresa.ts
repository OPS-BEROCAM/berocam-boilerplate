import { useQuery } from "@tanstack/react-query"
import { EmpresasService } from "@/client"
import { obtenerDominio } from "@/utils"

export const useEmpresa = () => {
  const dominio = obtenerDominio()

  return useQuery({
    queryKey: ["empresa", dominio],
    queryFn: () => EmpresasService.empresasObtenerEmpresaPorDominio(dominio),
    staleTime: 1000 * 60 * 10, // 10 minutos
  })

}

