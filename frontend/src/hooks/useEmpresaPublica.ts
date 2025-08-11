import { useQuery } from "@tanstack/react-query"
import { EmpresaPublicaService } from "@/client"
import { useDominio } from "./useDominio"

export function useEmpresaPublica() {
  const dominio = useDominio()
  return useQuery({
    queryKey: ["empresaPublica", dominio],
    queryFn: () => EmpresaPublicaService.empresaPublicaGetEmpresaPublica(),
    enabled: !!dominio,
  })
}
