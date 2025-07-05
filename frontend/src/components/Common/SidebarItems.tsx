import { Box, Flex, Icon, Text } from "@chakra-ui/react"
import { useQueryClient } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import { FiBriefcase, FiHome, FiSettings, FiUsers } from "react-icons/fi"
import type { IconType } from "react-icons/lib"



import type { UserPublic } from "@/client"
import { useMatches } from "@tanstack/react-router"



const items = [
  { icon: FiHome, title: "Agente IA", path: "/" },
  { icon: FiBriefcase, title: "Solicitudes", path: "/items" },
  { icon: FiSettings, title: "Mi perfil", path: "/settings" },
]

interface SidebarItemsProps {
  onClose?: () => void
}

interface Item {
  icon: IconType
  title: string
  path: string
}

const SidebarItems = ({ onClose }: SidebarItemsProps) => {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])


  const matches = useMatches()
  const dominioMatch = matches.find(m => m.params?.dominio)
  const dominio = dominioMatch?.params?.dominio
 
  const baseItems = currentUser?.role_name === "admin"
    ? [...items, { icon: FiUsers, title: "Gestión de Usuarios", path: "/admin" }]
    : items

  const finalItems: Item[] = baseItems.map(item => ({
    ...item,
    path: `/${dominio}${item.path}` // 👈 multitenant
  }))

  const listItems = finalItems.map(({ icon, title, path }) => (
    
    <RouterLink key={title} to={path} onClick={onClose}>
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
      <Text fontSize="xs" px={3} py={2} fontWeight="bold">
        Opciones
      </Text>
      <Box>{listItems}</Box>
    </>
  )
}

export default SidebarItems
