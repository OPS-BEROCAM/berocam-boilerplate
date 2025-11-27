// src/routes/global/settings.tsx

import { Container, Heading, Tabs, Box } from "@chakra-ui/react"
import { createRoute } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { DominioLayoutRoute } from "@/routes/$dominio/_layout"
import FunctionsCatalog from "@/components/GlobalAdmin/FunctionsCatalog"
import PromptBlocksPage from "@/routes/$dominio/promt_blocks"
import useAuth from "@/hooks/useAuth"

export const DominioGlobalSettingsRoute = createRoute({
  path: "/global/settings",
  getParentRoute: () => DominioLayoutRoute,
  component: GlobalSettings,
})

function GlobalSettings() {
  // Namespace específico para esta ruta
  const { t } = useTranslation("globalSettings")
  const { hasRole, user } = useAuth()
  const isPlatformAdmin =
    hasRole("platform_admin") || user?.role_name === "platform_admin"

  const tabsConfig = [
    {
      value: "Functions",
      // 👇 ya estás en el namespace "globalSettings"
      title: t("tabs.functions"),
      component: FunctionsCatalog,
    },
    isPlatformAdmin
      ? {
          value: "PromptBlocksNestor",
          title: t("tabs.promptBlocks"),
          component: () => <PromptBlocksPage scope="nestor" />,
        }
      : null,
  ].filter(Boolean) as Array<{
    value: string
    title: string
    component: () => JSX.Element
  }>

  return (
    <Container
      maxW="full"
      flex="1"
      minH={0}
      display="flex"
      flexDirection="column"
      py={2}
    >
      <Heading
        size="lg"
        textAlign={{ base: "center", md: "left" }}
        pb={4}
        flexShrink={0}
      >
        {/* idem, sin prefijo del namespace */}
        {t("title")}
      </Heading>

      <Tabs.Root
        defaultValue="Functions"
        variant="subtle"
        display="flex"
        flexDirection="column"
        flex="1"
        minH={0}
      >
        <Tabs.List flexShrink={0}>
          {tabsConfig.map((tab) => (
            <Tabs.Trigger key={tab.value} value={tab.value}>
              {tab.title}
            </Tabs.Trigger>
          ))}
        </Tabs.List>

        {/* Contenido — ocupa todo el área sin generar scroll adicional */}
        <Box flex="1" minH={0} overflow="hidden" mt={3}>
          {tabsConfig.map((tab) => (
            <Tabs.Content
              key={tab.value}
              value={tab.value}
              h="100%"
              display="flex"
              flexDirection="column"
              overflow="hidden"
            >
              <tab.component />
            </Tabs.Content>
          ))}
        </Box>
      </Tabs.Root>
    </Container>
  )
}

export default GlobalSettings
