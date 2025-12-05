// src/utils/authz.ts
import type { UserPublic } from "@/client"
import {
  AppRole,
  RouteTemplate,
  mapRawRole as mapRawAppRole,
  isRouteAllowedForRole as isRouteAllowedForTemplate,
  getHomeRouteForRole as getHomeRouteForTemplate,
} from "@/security/rolePermissions"

/**
 * Roles que manejamos en el front (alias directo de AppRole).
 */
export type RoleName = `${AppRole}` // "cliente" | "operador" | "admin" | "platform_admin"

/**
 * Claves lógicas de rutas protegidas.
 * Úsalas tanto en el sidebar como en las rutas que aún tiran de ROUTE_KEYS.
 */
export const ROUTE_KEYS = {
  CHAT_MONITOR: "chat.monitor",
  ACTIONS_RESULT: "acciones.resultado",
  ACCESOS: "accesos",
  ACCESOS_ASSIGNMENT_ID: "accesos.asignacionId",
  CUOTAS: "cuotas",
  PROFILE: "settings.profile",
  ADMIN_USERS: "admin.users",
  PLANNING_DASHBOARD: "planning.dashboard",
  PLANNING_ORDERS_LIST: "planning.orders.list",
  PLANNING_ORDERS_NEW: "planning.orders.new",
  PLANNING_ORDERS_ID: "planning.orders.id",
  PLANNING_AVAILABILITY: "planning.availability",
  PLANNING_CALENDAR: "planning.calendar",
  PLANNING_NEW_ASSIGNMENT: "planning.newAssignment",
  PLANNING_RESOURCES: "planning.resources",
  PLANNING_ZONES_SETTINGS: "planning.zonesSettings",
  GLOBAL_SETTINGS: "global.settings",
  HELP_REQUESTS: "help.requests",
  COMPANY_SETTINGS: "company.settings",
} as const

export type RouteKey = (typeof ROUTE_KEYS)[keyof typeof ROUTE_KEYS]

/**
 * Mapeo de clave lógica → plantilla de ruta del sistema nuevo.
 * IMPORTANTE: ajusta este mapa si añades nuevas rutas o cambian paths.
 */
const ROUTE_KEY_TO_TEMPLATE: Record<RouteKey, RouteTemplate> = {
  [ROUTE_KEYS.CHAT_MONITOR]: RouteTemplate.CHAT_MONITOR,
  [ROUTE_KEYS.ACTIONS_RESULT]: RouteTemplate.ACTIONS_RESULT,
  [ROUTE_KEYS.ACCESOS]: RouteTemplate.ACCESOS,
  [ROUTE_KEYS.ACCESOS_ASSIGNMENT_ID]: RouteTemplate.ACCESOS_ASSIGNMENT_ID,
  [ROUTE_KEYS.CUOTAS]: RouteTemplate.CUOTAS,
  [ROUTE_KEYS.PLANNING_DASHBOARD]: RouteTemplate.PLANNING_DASHBOARD,
  // List e ID de órdenes comparten permiso con la sección de órdenes
  [ROUTE_KEYS.PLANNING_ORDERS_LIST]: RouteTemplate.PLANNING_ORDERS,
  [ROUTE_KEYS.PLANNING_ORDERS_ID]: RouteTemplate.PLANNING_ORDERS_ID,
  [ROUTE_KEYS.PLANNING_ORDERS_NEW]: RouteTemplate.PLANNING_ORDERS_NEW,
  [ROUTE_KEYS.PLANNING_AVAILABILITY]: RouteTemplate.PLANNING_AVAILABILITY,
  [ROUTE_KEYS.PLANNING_CALENDAR]: RouteTemplate.PLANNING_CALENDAR,
  // nueva asignación: mismo permiso que crear orden
  [ROUTE_KEYS.PLANNING_NEW_ASSIGNMENT]: RouteTemplate.PLANNING_ORDERS_NEW,
  [ROUTE_KEYS.PLANNING_RESOURCES]: RouteTemplate.PLANNING_RESOURCES,
  [ROUTE_KEYS.PLANNING_ZONES_SETTINGS]: RouteTemplate.PLANNING_ZONES_SETTINGS,
  [ROUTE_KEYS.GLOBAL_SETTINGS]: RouteTemplate.GLOBAL_SETTINGS,
  [ROUTE_KEYS.PROFILE]: RouteTemplate.PROFILE,
  [ROUTE_KEYS.ADMIN_USERS]: RouteTemplate.ADMIN_USERS,
  [ROUTE_KEYS.HELP_REQUESTS]: RouteTemplate.HELP_REQUESTS,
  [ROUTE_KEYS.COMPANY_SETTINGS]: RouteTemplate.COMPANY_SETTINGS,

}

/**
 * Normaliza el nombre de rol que viene del backend apoyándonos
 * en el mapRawRole del sistema nuevo.
 */
export function normalizeRole(
  roleName?: string | null,
): RoleName | undefined {
  const appRole = mapRawAppRole(roleName)
  return appRole as RoleName | undefined
}

/**
 * ¿Puede este rol acceder a la ruta lógica indicada?
 * Ahora delega en la matriz central de rolePermissions.ts
 */
export function isRouteAllowedForRole(
  roleName: string | null | undefined,
  routeKey: RouteKey,
): boolean {
  const appRole = mapRawAppRole(roleName)
  const template = ROUTE_KEY_TO_TEMPLATE[routeKey]
  if (!appRole || !template) return false
  return isRouteAllowedForTemplate(appRole, template)
}

/**
 * Devuelve el path "home" para un rol dado.
 * Usa la ruta home central (RouteTemplate) del sistema nuevo.
 */
export function getHomePathForRole(
  roleName: string | null | undefined,
): string {
  const appRole = mapRawAppRole(roleName)
  const tpl = getHomeRouteForTemplate(appRole)
  // RouteTemplate ya es un string tipo "/$dominio/..."
  return tpl
}

/**
 * Helpers legacy que ya usabas, apoyados sobre AppRole
 * para ir todos alineados.
 */
export const isOperator = (u?: UserPublic | null): boolean => {
  const appRole = mapRawAppRole(u?.role_name)
  return (
    appRole === AppRole.OPERADOR ||
    appRole === AppRole.ADMIN ||
    appRole === AppRole.PLATFORM_ADMIN
  )
}

export const isCliente = (u?: UserPublic | null): boolean => {
  const appRole = mapRawAppRole(u?.role_name)
  return appRole === AppRole.CLIENTE
}
