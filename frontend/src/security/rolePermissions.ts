// src/security/rolePermissions.ts
export enum AppRole {
  CLIENTE = "cliente",
  OPERADOR = "operador",
  ADMIN = "admin",
  PLATFORM_ADMIN = "platform_admin",
}

/**
 * Rutas lógicas (plantillas) usadas como clave de permisos.
 * OJO: deben coincidir con los `path` de tus rutas y con los `to` del sidebar.
 */
export enum RouteTemplate {
  // Área cliente
  AGENT_HOME = "/$dominio",

  // Operación / planificación
  PLANNING_DASHBOARD = "/$dominio/planning/dashboard",
  HELP_REQUESTS = "/$dominio/help_request",
  CHAT_MONITOR = "/$dominio/chat/monitor",
  ACTIONS_RESULT = "/$dominio/acciones/resultado",
  PLANNING_CALENDAR = "/$dominio/planning/calendar",
  PLANNING_ORDERS = "/$dominio/planning/orders",
  PLANNING_ORDERS_ID = "/$dominio/planning/orders/$orderId",
  PLANNING_ORDERS_NEW = "/$dominio/planning/orders/new",
  PLANNING_AVAILABILITY = "/$dominio/planning/availability",
  PLANNING_NEW_ASSIGNMENT = "/$dominio/planning/new", 

  ACCESOS = "/$dominio/accesos",
  ACCESOS_ASSIGNMENT_ID = "/$dominio/acceso/$asignacionId",

  CUOTAS = "/$dominio/cuotas",

  // Servicios / configuración de servicio
  PLANNING_RESOURCES = "/$dominio/planning/resources",
  PLANNING_ZONES_SETTINGS = "/$dominio/planning/settings",

  // Administración
  ADMIN_USERS = "/$dominio/admin",
  PROFILE = "/$dominio/settings",
  COMPANY_SETTINGS = "/$dominio/empresa/settings",
  GLOBAL_SETTINGS = "/$dominio/global/settings",
}

/**
 * Ruta principal por rol (a dónde redirigimos si intenta ir a algo no permitido).
 */
export const ROLE_HOME_ROUTE: Record<AppRole, RouteTemplate> = {
  [AppRole.CLIENTE]: RouteTemplate.AGENT_HOME,
  [AppRole.OPERADOR]: RouteTemplate.PLANNING_DASHBOARD,
  [AppRole.ADMIN]: RouteTemplate.PLANNING_DASHBOARD,
  [AppRole.PLATFORM_ADMIN]: RouteTemplate.GLOBAL_SETTINGS,
}

/**
 * Máximo de rutas a las que puede acceder cada rol.
 * Luego se intersecta con:
 *   - funcionalidades de empresa (menu_entries)
 *   - otras reglas que tengas
 */
export const ROLE_ALLOWED_ROUTES: Record<AppRole, RouteTemplate[]> = {
  [AppRole.CLIENTE]: [
    RouteTemplate.AGENT_HOME,
    RouteTemplate.PROFILE,
  ],

  [AppRole.OPERADOR]: [
    RouteTemplate.AGENT_HOME,
    RouteTemplate.PROFILE,

    RouteTemplate.PLANNING_DASHBOARD,
    RouteTemplate.HELP_REQUESTS,
    RouteTemplate.CHAT_MONITOR,
    RouteTemplate.ACTIONS_RESULT,
    RouteTemplate.PLANNING_CALENDAR,
    RouteTemplate.PLANNING_ORDERS,
    RouteTemplate.PLANNING_ORDERS_ID,
    RouteTemplate.PLANNING_ORDERS_NEW,
    RouteTemplate.PLANNING_AVAILABILITY,
    RouteTemplate.PLANNING_NEW_ASSIGNMENT,

    RouteTemplate.ACCESOS,
    RouteTemplate.ACCESOS_ASSIGNMENT_ID,
    RouteTemplate.CUOTAS,

    RouteTemplate.PLANNING_RESOURCES,
    RouteTemplate.PLANNING_ZONES_SETTINGS,

    RouteTemplate.COMPANY_SETTINGS,
  ],

  [AppRole.ADMIN]: [
    RouteTemplate.AGENT_HOME,
    RouteTemplate.PROFILE,

    RouteTemplate.PLANNING_DASHBOARD,
    RouteTemplate.HELP_REQUESTS,
    RouteTemplate.CHAT_MONITOR,
    RouteTemplate.ACTIONS_RESULT,
    RouteTemplate.PLANNING_CALENDAR,
    RouteTemplate.PLANNING_ORDERS,
    RouteTemplate.PLANNING_ORDERS_ID,
    RouteTemplate.PLANNING_ORDERS_NEW,
    RouteTemplate.PLANNING_AVAILABILITY,
    RouteTemplate.PLANNING_NEW_ASSIGNMENT,

    RouteTemplate.ACCESOS,
    RouteTemplate.ACCESOS_ASSIGNMENT_ID,
    RouteTemplate.CUOTAS,

    RouteTemplate.PLANNING_RESOURCES,
    RouteTemplate.PLANNING_ZONES_SETTINGS,

    RouteTemplate.ADMIN_USERS,
    RouteTemplate.COMPANY_SETTINGS,
  ],

  [AppRole.PLATFORM_ADMIN]: [
    RouteTemplate.AGENT_HOME,
    RouteTemplate.PROFILE,

    RouteTemplate.PLANNING_DASHBOARD,
    RouteTemplate.HELP_REQUESTS,
    RouteTemplate.CHAT_MONITOR,
    RouteTemplate.ACTIONS_RESULT,
    RouteTemplate.PLANNING_CALENDAR,
    RouteTemplate.PLANNING_ORDERS,
    RouteTemplate.PLANNING_ORDERS_ID,
    RouteTemplate.PLANNING_ORDERS_NEW,
    RouteTemplate.PLANNING_AVAILABILITY,
    RouteTemplate.PLANNING_NEW_ASSIGNMENT,

    RouteTemplate.ACCESOS,
    RouteTemplate.ACCESOS_ASSIGNMENT_ID,
    RouteTemplate.CUOTAS,

    RouteTemplate.PLANNING_RESOURCES,
    RouteTemplate.PLANNING_ZONES_SETTINGS,

    RouteTemplate.ADMIN_USERS,
    RouteTemplate.COMPANY_SETTINGS,
    RouteTemplate.GLOBAL_SETTINGS,
  ],
}

/**
 * Normaliza el rol que viene de backend a AppRole (por si hay mayúsculas, etc.).
 */
export function mapRawRole(roleName?: string | null): AppRole | undefined {
  if (!roleName) return undefined
  const r = roleName.toLowerCase()
  switch (r) {
    case "cliente":
      return AppRole.CLIENTE
    case "operador":
      return AppRole.OPERADOR
    case "admin":
      return AppRole.ADMIN
    case "platform_admin":
      return AppRole.PLATFORM_ADMIN
    default:
      return undefined
  }
}

/**
 * Comprueba si un rol tiene permiso para una ruta (plantilla).
 * Esta función es la que usaremos tanto en el menú como en las rutas.
 */
export function isRouteAllowedForRole(
  role: AppRole | undefined,
  routeTemplate: RouteTemplate,
): boolean {
  if (!role) return false
  const allowed = ROLE_ALLOWED_ROUTES[role] ?? []
  return allowed.includes(routeTemplate)
}

/**
 * Devuelve la ruta home del rol (plantilla).
 */
export function getHomeRouteForRole(role: AppRole | undefined): RouteTemplate {
  if (!role) {
    // fallback muy conservador
    return RouteTemplate.AGENT_HOME
  }
  return ROLE_HOME_ROUTE[role]
}
