import { Box, Flex, Icon, Text } from "@chakra-ui/react"
import { useQueryClient } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import { FiBriefcase, FiCalendar, FiHome, FiSettings, FiUsers } from "react-icons/fi"
import type { IconType } from "react-icons/lib"

 
import { useDominio } from "@/hooks/useDominio"
import type { UserPublic } from "@/client" 



const items = [
  { icon: FiHome, title: "Agente IA", to: "/$dominio" },
  { icon: FiBriefcase, title: "Mis solicitudes", to: "/$dominio/items" },
  { icon: FiSettings, title: "Mi perfil", to: "/$dominio/settings" },
  { icon: FiCalendar, title: "Nueva asignación", to: "/$dominio/planning/new" },

]

interface SidebarItemsProps {
  onClose?: () => void
}

interface Item {
  icon: IconType
  title: string
  to: string
}

const SidebarItems = ({ onClose }: SidebarItemsProps) => {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])

  

  const dominio = useDominio()
  if (!dominio) {
    return <p>No se encontró el dominio en la URL.</p>
  }

  
  const baseItems = currentUser?.role_name === "admin"
    ? [...items, { icon: FiUsers, title: "Gestión de Usuarios", to: "/$dominio/admin" }, { icon: FiSettings, title: "Configuración Empresa", to: "/$dominio//empresa/settings" }

    ]
    : items

  const finalItems: Item[] = baseItems 

  const listItems = finalItems.map(({ icon, title, to }) => (
    
    <RouterLink key={title} to={to} params={{ dominio }} onClick={onClose}>
      <Flex
        gap={3}
        px={3}
        py={1.5}
        _hover={{ background: "blackAlpha.100" }}
        alignItems="center"
        fontSize="sm"
      >
        <Icon as={icon} alignSelf="center" />
        <Text ml={1}>{title}</Text>
      </Flex>
    </RouterLink>
  ))

  return (
    <>
      <Text fontSize="ls" px={3} py={2} fontWeight="bold">
        Opciones
      </Text>
      <Box>{listItems}</Box>
    </>
  )
}

export default SidebarItems
