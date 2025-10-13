import { Container, Heading, Tabs } from "@chakra-ui/react"
import { createRoute } from "@tanstack/react-router"
 
import ChangePassword from "@/components/UserSettings/ChangePassword"
 
import UserInformation from "@/components/UserSettings/UserInformation"
import { ClientesPage } from "@/components/UserSettings/ClientePage" 
import useAuth from "@/hooks/useAuth"
import { DominioLayoutRoute} from "../$dominio/_layout"

const tabsConfig = [
  { value: "my-profile", title: "Mis datos personales", component: UserInformation, roles:"all" ,},
  { value: "client-zone", title: "Mis cuentas", component: ClientesPage, roles:["cliente"] ,},
  { value: "password", title: "Cambio de Contraseña", component: ChangePassword, roles:"all" ,},
 
  
]

 

export const DominioSettingsRoute = createRoute({
  path: "/settings",
  getParentRoute: () => DominioLayoutRoute,
  component: UserSettings,
})

function UserSettings() {
  const { user: currentUser } = useAuth()
   

  if (!currentUser) {
    return null
  }

  const roleName = currentUser.role_name ?? ""

  const finalTabs =  tabsConfig.filter(t =>
    !t.roles || t.roles === "all" || (Array.isArray(t.roles) && t.roles.includes(roleName  ))
  );

  return (  
    <Container maxW="full">
      <Heading size="lg" textAlign={{ base: "center", md: "left" }} pb={4}>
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
