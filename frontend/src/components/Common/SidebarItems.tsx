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
  FiShield,
  FiCreditCard,
  FiSliders,
  FiMap,
} from "react-icons/fi"
import type { IconType } from "react-icons"
import { useTranslation } from "react-i18next"
import { useEmpresaFunctionCodes } from "@/hooks/useEmpresaFunctions"
import { useDominio } from "@/hooks/useDominio"
import type { UserPublic } from "@/client"
import {
  AppRole,
  RouteTemplate,
  mapRawRole,
  isRouteAllowedForRole,
} from "@/security/rolePermissions"

export interface SidebarItemsProps {
  /** Modo colapsado: oculta títulos y textos; muestra iconos con tooltip */
  collapsed?: boolean
  /** Para cerrar el contenedor (Drawer móvil) al hacer click */
  onClose?: () => void
}

interface Item {
  icon: IconType
  titleKey: string
  to: RouteTemplate
}

const SidebarItems: React.FC<SidebarItemsProps> = ({ collapsed = false, onClose }) => {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])
  const dominio = useDominio()
  const [bgHover, bgActive] = useToken("colors", ["gray.100", "gray.200"])
  const { t } = useTranslation("common")

  const {
    data: functionsConfig,
    isLoading: isLoadingFunctionConfig,
    isError: isErrorFunctionConfig,
  } = useEmpresaFunctionCodes()

  const menuEntries = functionsConfig?.menuEntries ?? []

  const hasMenuEntry = (entryId: string): boolean => {
    if (!menuEntries.length) return false
    return menuEntries.includes(entryId)
  }

  if (!dominio) {
    return (
      <Text color="red.600" fontSize="sm" px={3} py={2}>
        {t("errors.noDomain", "No se encontró el dominio en la URL.")}
      </Text>
    )
  }

  const rawRole = currentUser?.role_name
  const appRole = mapRawRole(rawRole)

  const isOperatorOrAdmin =
    appRole === AppRole.OPERADOR ||
    appRole === AppRole.ADMIN ||
    appRole === AppRole.PLATFORM_ADMIN

  // Siempre visibles (solo cliente)
  const baseItems: Item[] =
    appRole === AppRole.CLIENTE
      ? [{ icon: FiMessageSquare, titleKey: "items.agent", to: RouteTemplate.AGENT_HOME }]
      : []

  // Items de planning que NO dependen de funcionalidades (pero sí de rol)
  const planningBaseItems: Item[] = isOperatorOrAdmin
    ? [
        {
          icon: FiBarChart2,
          titleKey: "items.dashboard",
          to: RouteTemplate.PLANNING_DASHBOARD,
        },
        {
          icon: FiMessageSquare,
          titleKey: "items.helpRequests",
          to: RouteTemplate.HELP_REQUESTS,
        },
        {
          icon: FiActivity,
          titleKey: "items.chatMonitor",
          to: RouteTemplate.CHAT_MONITOR,
        },
        {
          icon: FiCalendar,
          titleKey: "items.calendar",
          to: RouteTemplate.PLANNING_CALENDAR,
        },
        {
          icon: FiClock,
          titleKey: "items.availability",
          to: RouteTemplate.PLANNING_AVAILABILITY,
        },
      ]
    : []

  // Items de planning que dependen de funcionalidades (menu_entries)
  const planningFunctionItems: Item[] =
    isOperatorOrAdmin && !isLoadingFunctionConfig && !isErrorFunctionConfig
      ? [
          // Órdenes (ORDENES_MAIN / ORDENES_NEW)
          ...(hasMenuEntry("menu.ordenes.main")
            ? ([
                {
                  icon: FiShoppingCart,
                  titleKey: "items.orders",
                  to: RouteTemplate.PLANNING_ORDERS,
                },
              ] as Item[])
            : []),
          ...(hasMenuEntry("menu.ordenes.new")
            ? ([
                {
                  icon: FiFilePlus,
                  titleKey: "items.newOrder",
                  to: RouteTemplate.PLANNING_ORDERS_NEW,
                },
              ] as Item[])
            : []),

          // Accesos
          ...(hasMenuEntry("menu.accesos.main")
            ? ([
                {
                  icon: FiShield,
                  titleKey: "items.accesses",
                  to: RouteTemplate.ACCESOS,
                },
              ] as Item[])
            : []),

          // Cuotas
          ...(hasMenuEntry("menu.cuotas.main")
            ? ([
                {
                  icon: FiCreditCard,
                  titleKey: "items.fees",
                  to: RouteTemplate.CUOTAS,
                },
              ] as Item[])
            : []),
        ]
      : []

  const planningItems: Item[] = [...planningBaseItems, ...planningFunctionItems]

  const service_items: Item[] = isOperatorOrAdmin
    ? [
        {
          icon: FiTool,
          titleKey: "items.resources",
          to: RouteTemplate.PLANNING_RESOURCES,
        },
        {
          icon: FiMap,
          titleKey: "items.zonesSettings",
          to: RouteTemplate.PLANNING_ZONES_SETTINGS,
        },
      ]
    : []

  // ADMIN y PLATFORM_ADMIN comparten items de admin; platform_admin añade Global Settings
  const isAdmin = appRole === AppRole.ADMIN || appRole === AppRole.PLATFORM_ADMIN
  const adminItems: Item[] = isAdmin
    ? [
        { icon: FiUsers, titleKey: "items.users", to: RouteTemplate.ADMIN_USERS },
        { icon: FiUser, titleKey: "items.profile", to: RouteTemplate.PROFILE },
        {
          icon: FiSettings,
          titleKey: "items.companySettings",
          to: RouteTemplate.COMPANY_SETTINGS,
        },
        ...(appRole === AppRole.PLATFORM_ADMIN
          ? [
              {
                icon: FiSliders,
                titleKey: "items.globalSettings",
                to: RouteTemplate.GLOBAL_SETTINGS,
              },
            ]
          : []),
      ]
    : [{ icon: FiUser, titleKey: "items.profile", to: RouteTemplate.PROFILE }]

  const ItemRow: React.FC<{ icon: IconType; title: string; to: RouteTemplate }> = ({
    icon,
    title,
    to,
  }) => {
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
      {!collapsed && appRole === AppRole.CLIENTE && (
        <Text
          fontSize="xs"
          px={3}
          py={2}
          fontWeight="bold"
          color="gray.600"
          textTransform="uppercase"
          truncate
        >
          {t("sections.options")}
        </Text>
      )}
      <Box>
        {baseItems
          .filter((it) => isRouteAllowedForRole(appRole, it.to))
          .map((it) => {
            const title = t(it.titleKey)
            return (
              <ItemRow
                key={`${it.to}-${it.titleKey}`}
                icon={it.icon}
                title={title}
                to={it.to}
              />
            )
          })}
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
              {t("sections.operation")}
            </Text>
          )}
          <Box>
            {planningItems
              .filter((it) => isRouteAllowedForRole(appRole, it.to))
              .map((it) => {
                const title = t(it.titleKey)
                return (
                  <ItemRow
                    key={`${it.to}-${it.titleKey}`}
                    icon={it.icon}
                    title={title}
                    to={it.to}
                  />
                )
              })}
          </Box>
        </>
      )}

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
            {t("sections.administration")}
          </Text>
        )}
        <Box>
          {service_items
            .filter((it) => isRouteAllowedForRole(appRole, it.to))
            .map((it) => {
              const title = t(it.titleKey)
              return (
                <ItemRow
                  key={`${it.to}-${it.titleKey}`}
                  icon={it.icon}
                  title={title}
                  to={it.to}
                />
              )
            })}
          {adminItems
            .filter((it) => isRouteAllowedForRole(appRole, it.to))
            .map((it) => {
              const title = t(it.titleKey)
              return (
                <ItemRow
                  key={`${it.to}-${it.titleKey}`}
                  icon={it.icon}
                  title={title}
                  to={it.to}
                />
              )
            })}
        </Box>
      </>
    </>
  )
}

export default SidebarItems
