import { Container, Heading, Tabs } from "@chakra-ui/react"
import { createRoute } from "@tanstack/react-router"


import {EmpresaGeneralBrandingForm} from "@/components/EmpresaSettings/GeneralEmpresa"
import {EmpresaConfTecnicaForm} from "@/components/EmpresaSettings/EmpresaÇonfTecnica"
import PromptBlocksPage from "@/routes/$dominio/promt_blocks"
import {useEmpresa} from "@/hooks/useEmpresa"
import { DominioLayoutRoute } from "./_layout" // ✅ layout padre

const tabsConfig = [
  { value: "General", title: "General", component: EmpresaGeneralBrandingForm },
  { value: "Tecnica", title: "Técnica", component: EmpresaConfTecnicaForm},
  {value: "Prompts", title: "Prompts",component: PromptBlocksPage },

]

export const DominioSettingsEmpresaRoute = createRoute({
  path: "/empresa/settings",
  getParentRoute: () => DominioLayoutRoute,
  component: EmpresaSettings,
})

function EmpresaSettings() {

  const {data:empresa } = useEmpresa()
  if (!empresa) return null

  return (
    <Container maxW="full">
      <Heading size="lg" textAlign={{ base: "center", md: "left" }} pb={4}>
        Administración de empresa
      </Heading>

      <Tabs.Root defaultValue="General" variant="subtle">
        <Tabs.List>
          {tabsConfig && tabsConfig.map((tab) => (
            <Tabs.Trigger key={tab.value} value={tab.value}>
              {tab.title}
            </Tabs.Trigger>
          ))}
        </Tabs.List>

        {tabsConfig && tabsConfig.map((tab) => (
          <Tabs.Content key={tab.value} value={tab.value}>
            <tab.component empresa={empresa} />
          </Tabs.Content>
        ))}
      </Tabs.Root>
    </Container>
  )
}