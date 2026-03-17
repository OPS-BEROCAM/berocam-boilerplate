// Import Routes

import { rootRoute } from './routes/__root'
import { DominioIndexRoute } from './routes/$dominio/index'
import { DominioHelpRequestsRoute } from './routes/$dominio/help_request'
import { DominioAccionesResultadoRoute } from './routes/$dominio/acciones/resultado'
import { DominioChatMonitorRoute } from './routes/$dominio/chat/monitor'
import { DominioSignupRoute } from './routes/$dominio/signup'
import { DominioSettingsRoute } from './routes/$dominio/settings'
import { DominioSettingsEmpresaRoute } from './routes/$dominio/settingsEmpresa'
import { DominioResetPasswordRoute } from './routes/$dominio/reset-password'
import { DominioRecoverPasswordRoute } from './routes/$dominio/recover-password'
import { DominioLoginRoute } from './routes/$dominio/login'
import { DominioItemsRoute } from './routes/$dominio/items'
import { DominioAdminRoute  } from './routes/$dominio/admin'
import { DominioLayoutRoute } from './routes/$dominio/_layout'
import { DominioPlanningNewRoute} from './routes/$dominio/planning/new'
import { DominioPlanningCalendarRoute } from './routes/$dominio/planning/calendar'
import { DominioPlanningAvailabilityRoute } from './routes/$dominio/planning/availability'
import { DominioPlanningSettingsRoute } from './routes/$dominio/planning/settings'
import { DominioPlanningResourcesRoute } from './routes/$dominio/planning/resources'
import { DominioPlanningDashboardRoute } from './routes/$dominio/planning/dashboard'
import { DominioPlanningOrdersListRoute } from './routes/$dominio/planning/orders'
import { DominioPlanningOrderDetailRoute } from './routes/$dominio/planning/orders/$id'
import { DominioPlanningOrdersNewRoute } from './routes/$dominio/planning/orders/new' 
import { DominioQrOperadorRoute } from './routes/$dominio/qr-operador'
import { DominioAccesoAsignacionRoute } from './routes/$dominio/acceso/$asignacionId'
import { DominioAccesosLectorQrRoute } from './routes/$dominio/accesos-lector-qr'
import { DominioAccesosRoute } from './routes/$dominio/accesos'
import { DominioCuotasRoute } from './routes/$dominio/cuotas'
import { DominioGlobalSettingsRoute } from './routes/$dominio/global_settings'


export const routeTree = rootRoute.addChildren([
  DominioLayoutRoute.addChildren([
	  DominioLoginRoute,            // /$dominio/login
    DominioHelpRequestsRoute,     // /$dominio/help_requests
    DominioAccionesResultadoRoute, // /$dominio/acciones/resultado
    DominioChatMonitorRoute,      // /$dominio/chat/monitor
 	  DominioSignupRoute,            // /$dominio/signup
   	DominioRecoverPasswordRoute,   // /$dominio/recover-password
    DominioResetPasswordRoute,     // /$dominio/reset-password
	  DominioIndexRoute,             // /$dominio/
    DominioSettingsRoute,          // /$dominio/settings
    DominioAdminRoute,             // /$dominio/admin
    DominioItemsRoute,            // /$dominio/items
    DominioPlanningNewRoute,       // /$dominio/planning/new
    DominioSettingsEmpresaRoute,            // /$dominio/empresa/settings
    DominioPlanningCalendarRoute,  // /$dominio/planning/calendar
    DominioPlanningAvailabilityRoute, // /$dominio/planning/disponibilidad
    DominioPlanningSettingsRoute,  // /$dominio/planning/settings
    DominioPlanningResourcesRoute, // /$dominio/planning/resources
    DominioPlanningDashboardRoute, // /$dominio/planning/dashboard
    DominioPlanningOrdersListRoute, // /$dominio/planning/orders
    DominioPlanningOrderDetailRoute, // /$dominio/planning/orders/$id
    DominioPlanningOrdersNewRoute,  // /$dominio/planning/orders/new
    DominioQrOperadorRoute,       // /$dominio/qr-operador
    DominioAccesoAsignacionRoute, // /$dominio/acceso/$asignacionId
    DominioAccesosLectorQrRoute,  // /$dominio/accesos/lector-qr
    DominioAccesosRoute,          // /$dominio/accesos
    DominioCuotasRoute, // /$dominio/cuotas
    DominioGlobalSettingsRoute            // /$dominio/global/settings

    ])
])

/* prettier-ignore-end */
