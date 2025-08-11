"use client"

import { ChakraProvider } from "@chakra-ui/react"
import   { type PropsWithChildren, useMemo } from "react"

 
import { ColorModeProvider } from "./color-mode"
import { Toaster } from "./toaster"
import { buildSystem } from "@/dynamicTheme"
import { EmpresaPublicaRead } from "@/client" // o schema generado


interface CustomProviderProps extends PropsWithChildren {
  empresa: EmpresaPublicaRead
}

export function CustomProvider({ empresa, children }: CustomProviderProps) {
const system = useMemo(() => {
  return buildSystem(empresa.color_primario ?? "#0081FF")
}, [empresa.color_primario])
  return (
    <ChakraProvider value={system}>
      <ColorModeProvider defaultTheme="light">
        {children}
      </ColorModeProvider>
      <Toaster />
    </ChakraProvider>
  )
}
