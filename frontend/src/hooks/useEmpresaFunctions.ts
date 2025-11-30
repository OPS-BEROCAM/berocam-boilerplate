// src/hooks/useEmpresaFunctions.ts
import { useQuery } from "@tanstack/react-query"
import { EmpresasService } from "@/client"
import { useDominio } from "@/hooks/useDominio"

export interface EmpresaFunctionsConfig {
  empresaId: string
  functionCodes: string[]
  menuEntries: string[]
}

export const useEmpresaFunctionCodes = () => {
  const dominio = useDominio()

  return useQuery<EmpresaFunctionsConfig>({
    queryKey: ["empresaFunctionCodes", dominio],
    enabled: !!dominio,
    queryFn: async () => {
      if (!dominio) {
        return {
          empresaId: "",
          functionCodes: [],
          menuEntries: [],
        }
      }

      const res =
        await EmpresasService.empresasObtenerFuncionesEmpresaPorDominio(
          dominio,
        )

      return {
        empresaId: res.empresa_id,
        functionCodes: res.function_codes ?? [],
        menuEntries: res.menu_entries ?? [],
      }
    },
    staleTime: 10 * 60 * 1000,
  })
}
