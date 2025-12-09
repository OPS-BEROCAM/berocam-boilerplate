import { Box, Container, Heading, Tabs } from "@chakra-ui/react"
import { createRoute, redirect } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import ChangePassword from "@/components/UserSettings/ChangePassword"
import UserInformation from "@/components/UserSettings/UserInformation"
import { ClientesPage } from "@/components/UserSettings/ClientePage"
import LanguageSelector from "@/components/UserSettings/LanguageSelector"
import useAuth from "@/hooks/useAuth"
import { DominioLayoutRoute } from "../$dominio/_layout"
import { RouteTemplate, isRouteAllowedForRole, mapRawRole, getHomeRouteForRole, } from "@/security/rolePermissions"
import type { UserPublic } from "@/client"


// Tab solo para el selector de idioma
const LanguageTab = () => {
  return (
    <Box maxW="lg" py={4}>
      <LanguageSelector />
    </Box>
  )
}

const tabsConfig = [
  {
    value: "my-profile",
    titleKey: "profile.tabs.myProfile",
    component: UserInformation,
    roles: "all",
  },
  {
    value: "client-zone",
    titleKey: "profile.tabs.clientZone",
    component: ClientesPage,
    roles: ["cliente"],
  },
  {
    value: "password",
    titleKey: "profile.tabs.password",
    component: ChangePassword,
    roles: "all",
  },
  {
    value: "language",
    titleKey: "profile.languageLabel",
    component: LanguageTab,
    roles: "all",
  },
] as const

export const DominioSettingsRoute = createRoute({
  path: "/settings",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
          const qc = context.queryClient
          const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
          const role = mapRawRole(currentUser?.role_name)
          if (!isRouteAllowedForRole(role, RouteTemplate.PROFILE)) {
            const to = getHomeRouteForRole(role)
            throw redirect({
              to,
              params: { dominio: params.dominio },
              replace: true,
            })
          }
        },
  component: UserSettings,
})

function UserSettings() {
  const { user: currentUser } = useAuth()
  const { t } = useTranslation("$dominio")

  if (!currentUser) {
    return null
  }

  const roleName = currentUser.role_name ?? ""

  const finalTabs = tabsConfig.filter(
    (tab) =>
      !tab.roles ||
      tab.roles === "all" ||
      (Array.isArray(tab.roles) && tab.roles.includes(roleName))
  )

  return (
    <Container maxW="full">
      <Heading size="lg" textAlign={{ base: "center", md: "left" }} pb={4}>
        {t("profile.userSettingsTitle")}
      </Heading>

      <Tabs.Root defaultValue="my-profile" variant="subtle">
        <Tabs.List>
          {finalTabs.map((tab) => (
            <Tabs.Trigger key={tab.value} value={tab.value}>
              {t(tab.titleKey)}
            </Tabs.Trigger>
          ))}
        </Tabs.List>

        {finalTabs.map((tab) => (
          <Tabs.Content key={tab.value} value={tab.value}>
            <tab.component />
          </Tabs.Content>
        ))}
      </Tabs.Root>
    </Container>
  )
}

export default UserSettings
