import { PropsWithChildren, useEffect, useState } from "react"
import { EmpresaPublicaService } from "@/client"
import { CustomProvider } from "./provider"
import { EmpresaPublicaRead } from "@/client" // o schema generado

export function EmpresaProvider({ children }: PropsWithChildren) {
  const [empresa, setEmpresa] = useState<EmpresaPublicaRead | null>(null)

  useEffect(() => {
    EmpresaPublicaService.empresaPublicaGetEmpresaPublica()
      .then(setEmpresa)
      .catch(() =>
        setEmpresa({ color_primario: "#0081FF", nombre: "Default", logo_url: "",dominio : "berocam" }) // Fallback en caso de error
      )
  }, [])

  if (!empresa) return null // o fallback

  return <CustomProvider empresa={empresa}>{children}</CustomProvider>
}
