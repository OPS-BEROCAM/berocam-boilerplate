import { Container, Heading, Tabs } from "@chakra-ui/react"
import { createRoute } from "@tanstack/react-router"
 
import ChangePassword from "@/components/UserSettings/ChangePassword"
import DeleteAccount from "@/components/UserSettings/DeleteAccount"
import UserInformation from "@/components/UserSettings/UserInformation"
import { ClientesPage } from "@/components/UserSettings/ClientePage" 
import useAuth from "@/hooks/useAuth"
import { DominioLayoutRoute} from "../$dominio/_layout"

const tabsConfig = [
  { value: "my-profile", title: "Mis datos personales", component: UserInformation },
  { value: "client-zone", title: "Mis cuentas", component: ClientesPage},
  { value: "password", title: "Cambio de Contraseña", component: ChangePassword },
  { value: "danger-zone", title: "Zona peligrosa", component: DeleteAccount },
  
]


export const DominioSettingsRoute = createRoute({
  path: "/settings",
  getParentRoute: () => DominioLayoutRoute,
  component: UserSettings,
})

function UserSettings() {
  const { user: currentUser } = useAuth()
  const finalTabs = tabsConfig.slice(0,4)

  if (!currentUser) {
    return null
  }

  return (
    <Container maxW="full">
      <Heading size="lg" textAlign={{ base: "center", md: "left" }} py={12}>
        Configuración de usuario
      </Heading>

      <Tabs.Root defaultValue="my-profile" variant="subtle">
        <Tabs.List>
          {finalTabs.map((tab) => (
            <Tabs.Trigger key={tab.value} value={tab.value}>
              {tab.title}
            </Tabs.Trigger>
          ))}
        </Tabs.List>
        {finalTabs.map((tab) => (
          <Tabs.Content key={tab.value} value={tab.value}>
            <tab.component/>
          </Tabs.Content>
        ))}
      </Tabs.Root>
    </Container>
  )
}
