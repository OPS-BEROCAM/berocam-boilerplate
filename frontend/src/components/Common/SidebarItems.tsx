import { Box, Flex, Icon, Text } from "@chakra-ui/react"
import { useQueryClient } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import {
  FiBriefcase,
  FiCalendar,
  FiClock,
  FiHome,
  FiSettings,
  FiUsers,
  FiPlus,
  FiMessageCircle, // <-- importado para Monitor chat
} from "react-icons/fi"
import type { IconType } from "react-icons/lib"

import { useDominio } from "@/hooks/useDominio"
import type { UserPublic } from "@/client"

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
  if (!dominio) return <p>No se encontró el dominio en la URL.</p>

  const role = currentUser?.role_name?.toLowerCase()

  // Siempre visibles
  const baseItems: Item[] = [
    { icon: FiHome, title: "Agente IA", to: "/$dominio" },
    { icon: FiBriefcase, title: "Mis solicitudes", to: "/$dominio/items" },
    { icon: FiSettings, title: "Mi perfil", to: "/$dominio/settings" },
  ]

  // Monitor chat debajo de Opciones (solo operador/admin)
  if (role === "operador" || role === "admin") {
    baseItems.splice(1, 0, { icon: FiMessageCircle, title: "Monitor chat", to: "/$dominio/chat/monitor" })
  }

  // Solo OPERADOR
  const planningItems: Item[] =
    role === "operador"
      ? [
          { icon: FiHome, title: "Dashboard", to: "/$dominio/planning/dashboard" },
          { icon: FiCalendar, title: "Calendario", to: "/$dominio/planning/calendar" },
          { icon: FiBriefcase, title: "Órdenes", to: "/$dominio/planning/orders" },
          { icon: FiPlus, title: "Nueva orden", to: "/$dominio/planning/orders/new" },
          { icon: FiClock, title: "Disponibilidad", to: "/$dominio/planning/availability" },
          { icon: FiUsers, title: "Recursos", to: "/$dominio/planning/resources" },
          { icon: FiSettings, title: "Configuración", to: "/$dominio/planning/settings" },
        ]
      : []

  // Solo ADMIN
  const adminItems: Item[] =
    role === "admin"
      ? [
          { icon: FiUsers, title: "Gestión de Usuarios", to: "/$dominio/admin" },
          { icon: FiSettings, title: "Configuración Empresa", to: "/$dominio/empresa/settings" },
        ]
      : []

  const renderItems = (items: Item[]) =>
    items.map(({ icon, title, to }) => (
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
      <Box>{renderItems(baseItems)}</Box>

      {planningItems.length > 0 && (
        <>
          <Text fontSize="xs" px={3} py={2} fontWeight="bold">
            Planificación
          </Text>
          <Box>{renderItems(planningItems)}</Box>
        </>
      )}

      {adminItems.length > 0 && (
        <>
          <Text fontSize="xs" px={3} py={2} fontWeight="bold">
            Administración
          </Text>
          <Box>{renderItems(adminItems)}</Box>
        </>
      )}
    </>
  )
}

export default SidebarItems
