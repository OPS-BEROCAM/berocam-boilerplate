import * as React from "react"
import {
  Box,
  Flex,
  Icon,
  Text,
  Portal,
  useToken,
} from "@chakra-ui/react"
import {
  TooltipRoot,
  TooltipTrigger,
  TooltipPositioner,
  TooltipContent,
  TooltipArrow,
} from "@chakra-ui/react"
import { useQueryClient } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import {
  FiTool,
  FiActivity,
  FiCalendar,
  FiShoppingCart,
  FiClock,
  FiSettings,
  FiUser,
  FiUsers,
  FiFilePlus,
  FiMessageSquare,
  FiBarChart2,
  FiShield
  
} from "react-icons/fi"
import type { IconType } from "react-icons"

import { useDominio } from "@/hooks/useDominio"
import type { UserPublic } from "@/client"

export interface SidebarItemsProps {
  /** Modo colapsado: oculta títulos y textos; muestra iconos con tooltip */
  collapsed?: boolean
  /** Para cerrar el contenedor (Drawer móvil) al hacer click */
  onClose?: () => void
}

interface Item {
  icon: IconType
  title: string
  to: string
}

const SidebarItems: React.FC<SidebarItemsProps> = ({ collapsed = false, onClose }) => {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])
  const dominio = useDominio()
  const [bgHover, bgActive] = useToken("colors", ["gray.100", "gray.200"])

  if (!dominio) {
    return (
      <Text color="red.600" fontSize="sm" px={3} py={2}>
        No se encontró el dominio en la URL.
      </Text>
    )
  }

  const role = currentUser?.role_name?.toLowerCase()
   
  // Siempre visibles
  const baseItems: Item[] =  role === "cliente" ? [
    { icon: FiMessageSquare, title: "Agente IA", to: "/$dominio" },
   
  ]:[]





  // Solo OPERADOR o admin
  const planningItems: Item[] =
    role === "operador" || role === "admin"
      ? [
          { icon: FiBarChart2, title: "Dashboard", to: "/$dominio/planning/dashboard" },
          { icon: FiMessageSquare, title: "Solicitudes de ayuda", to: "/$dominio/help_request" },
          { icon: FiActivity, title: "Monitor chat", to: "/$dominio/chat/monitor" },
          { icon: FiCalendar, title: "Calendario", to: "/$dominio/planning/calendar" },
          { icon: FiShoppingCart, title: "Órdenes", to: "/$dominio/planning/orders" },
          { icon: FiFilePlus, title: "Nueva orden", to: "/$dominio/planning/orders/new" },
          { icon: FiClock, title: "Disponibilidad", to: "/$dominio/planning/availability" },
          { icon: FiShield, title: "Accesos", to: "/$dominio/accesos"},
        ]
      : []

  const service_items: Item[] =
    role === "operador" || role === "admin"
      ? [
        { icon: FiTool, title: "Recursos", to: "/$dominio/planning/resources" },
        { icon: FiSettings, title: "Zonas y Servicios", to: "/$dominio/planning/settings" },
        
        ]
      : []

  // Solo ADMIN
  const adminItems: Item[] =
    role === "admin"
      ? [
          { icon: FiUsers, title: "Gestión de Usuarios", to: "/$dominio/admin" },
          { icon: FiUser, title: "Mi perfil", to: "/$dominio/settings" },
          { icon: FiSettings, title: "Configuración Empresa", to: "/$dominio/empresa/settings" 
            
          },
        ]
      : [{ icon: FiUser, title: "Mi perfil", to: "/$dominio/settings" },]

  const ItemRow: React.FC<Item> = ({ icon, title, to }) => {
    const rowProps = collapsed
      ? { px: 0, gap: 0, justify: "center" as const }
      : { px: 3, gap: 3, justify: "flex-start" as const }

    const inner = (
      <Flex
        align="center"
        py={1.5}
        {...rowProps}
        borderRadius="md"
        _hover={{ background: bgHover }}
        _active={{ background: bgActive }}
        fontSize="sm"
      >
        <Icon as={icon} />
        {!collapsed && (
          <Text ml={1} truncate>
            {title}
          </Text>
        )}
      </Flex>
    )

    // Enlace externo (el Link recibe `to`/`params`, no el Flex)
    const linked = (
      <RouterLink
        to={to}
        params={{ dominio }}
        onClick={onClose}
        aria-label={collapsed ? title : undefined}
      >
        {inner}
      </RouterLink>
    )

    // Tooltip visible en modo colapsado
    return collapsed ? (
      <TooltipRoot openDelay={200}>
        <TooltipTrigger asChild>{linked}</TooltipTrigger>
        <Portal>
          <TooltipPositioner>
            <TooltipContent>
              {title}
              <TooltipArrow />
            </TooltipContent>
          </TooltipPositioner>
        </Portal>
      </TooltipRoot>
    ) : (
      linked
    )
  }
  
 

  return (
    <>
      {/* Sección: Opciones (oculta título si colapsado) */}
      {!collapsed && role == "cliente"  && (
        <Text
          fontSize="xs"
          px={3}
          py={2}
          fontWeight="bold"
          color="gray.600"
          textTransform="uppercase"
          truncate
        >
          Opciones
        </Text>
      )}
      <Box>
        {baseItems.map((it) => (
          <ItemRow key={`${it.to}-${it.title}`} {...it} />
        ))}
      </Box>

      {planningItems.length > 0 && (
        <>
          {!collapsed && (
            <Text
              fontSize="xs"
              px={3}
              py={2}
              fontWeight="bold"
              color="gray.600"
              textTransform="uppercase"
              truncate
            >
              Operación
            </Text>
          )}
          <Box>
            {planningItems.map((it) => (
              <ItemRow key={`${it.to}-${it.title}`} {...it} />
            ))}
          </Box>
        </>
      )}

      { (
        <>
          {!collapsed && (
            <Text
              fontSize="xs"
              px={3}
              py={2}
              fontWeight="bold"
              color="gray.600"
              textTransform="uppercase"
              truncate
            >
              Administración
            </Text>
          )}
          <Box>
            {service_items.map((it) => (
              <ItemRow key={`${it.to}-${it.title}`} {...it} />
            ))}
            {adminItems.map((it) => (
              <ItemRow key={`${it.to}-${it.title}`} {...it} />
            ))}
          </Box>
        </>
      )}
    </>
  )
}

export default SidebarItems

 

