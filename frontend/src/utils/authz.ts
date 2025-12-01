// src/utils/authz.ts
import type { UserPublic } from "@/client"

/**
 * Roles que manejamos en el front.
 * Ajusta los strings si en backend usáis otros nombres.
 */
export type RoleName = "cliente" | "operador" | "admin" | "platform_admin"

/**
 * Claves lógicas de rutas protegidas.
 * Úsalas tanto en el sidebar como en las propias rutas (beforeLoad).
 */
export const ROUTE_KEYS = {
  CHAT_MONITOR: "chat.monitor",
  PLANNING_DASHBOARD: "planning.dashboard",
  PLANNING_ORDERS_LIST: "planning.orders.list",
  PLANNING_ORDERS_NEW: "planning.orders.new",
  PLANNING_AVAILABILITY: "planning.availability",
  PLANNING_CALENDAR: "planning.calendar",
  PLANNING_NEW_ASSIGNMENT: "planning.newAssignment",
} as const

export type RouteKey = (typeof ROUTE_KEYS)[keyof typeof ROUTE_KEYS]

/**
 * Ruta "home" por rol (usa el placeholder $dominio).
 * La parte de params la resuelve TanStack Router luego.
 */
const ROLE_HOME_ROUTE: Record<RoleName, string> = {
  cliente: "/$dominio",
  operador: "/$dominio/planning/dashboard",
  admin: "/$dominio/planning/dashboard",
  platform_admin: "/$dominio/planning/dashboard",
}

/**
 * Matriz de permisos rol → rutas permitidas.
 * Aquí es donde centralizamos la seguridad de navegación.
 */
const ROLE_ALLOWED_ROUTES: Record<RoleName, RouteKey[]> = {
  cliente: [
    // ahora mismo no le damos acceso a ninguna de estas rutas
    // (el cliente solo ve su home/chat agente, etc.)
  ],
  operador: [
    ROUTE_KEYS.CHAT_MONITOR,
    ROUTE_KEYS.PLANNING_DASHBOARD,
    ROUTE_KEYS.PLANNING_ORDERS_LIST,
    ROUTE_KEYS.PLANNING_ORDERS_NEW,
    ROUTE_KEYS.PLANNING_AVAILABILITY,
    ROUTE_KEYS.PLANNING_CALENDAR,
    ROUTE_KEYS.PLANNING_NEW_ASSIGNMENT,
  ],
  admin: [
    ROUTE_KEYS.CHAT_MONITOR,
    ROUTE_KEYS.PLANNING_DASHBOARD,
    ROUTE_KEYS.PLANNING_ORDERS_LIST,
    ROUTE_KEYS.PLANNING_ORDERS_NEW,
    ROUTE_KEYS.PLANNING_AVAILABILITY,
    ROUTE_KEYS.PLANNING_CALENDAR,
    ROUTE_KEYS.PLANNING_NEW_ASSIGNMENT,
  ],
  platform_admin: [
    ROUTE_KEYS.CHAT_MONITOR,
    ROUTE_KEYS.PLANNING_DASHBOARD,
    ROUTE_KEYS.PLANNING_ORDERS_LIST,
    ROUTE_KEYS.PLANNING_ORDERS_NEW,
    ROUTE_KEYS.PLANNING_AVAILABILITY,
    ROUTE_KEYS.PLANNING_CALENDAR,
    ROUTE_KEYS.PLANNING_NEW_ASSIGNMENT,
  ],
}

/**
 * Normaliza el nombre de rol que viene del backend.
 * Si llega algo raro/desconocido → undefined.
 */
export function normalizeRole(
  roleName?: string | null,
): RoleName | undefined {
  switch ((roleName ?? "").toLowerCase()) {
    case "cliente":
      return "cliente"
    case "operador":
      return "operador"
    case "admin":
      return "admin"
    case "platform_admin":
      return "platform_admin"
    default:
      return undefined
  }
}

/**
 * ¿Puede este rol acceder a la ruta lógica indicada?
 * Se usa en:
 *  - beforeLoad de las rutas (para redirigir)
 *  - render del sidebar (para ocultar items)
 */
export function isRouteAllowedForRole(
  roleName: string | null | undefined,
  routeKey: RouteKey,
): boolean {
  const role = normalizeRole(roleName)
  if (!role) return false
  return ROLE_ALLOWED_ROUTES[role].includes(routeKey)
}

/**
 * Devuelve el path "home" para un rol dado.
 * Se usa cuando redirigimos a una ruta no permitida.
 */
export function getHomePathForRole(
  roleName: string | null | undefined,
): string {
  const role = normalizeRole(roleName)
  if (!role) return "/$dominio"
  return ROLE_HOME_ROUTE[role]
}

/**
 * Helpers legacy que ya usabas, reimplementados encima
 * de normalizeRole para que todo vaya alineado.
 */
export const isOperator = (u?: UserPublic | null): boolean => {
  const role = normalizeRole(u?.role_name)
  return role === "operador" || role === "admin" || role === "platform_admin"
}

export const isCliente = (u?: UserPublic | null): boolean => {
  const role = normalizeRole(u?.role_name)
  return role === "cliente"
}
