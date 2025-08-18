// Import Routes

import { rootRoute } from './routes/__root'
import { DominioIndexRoute } from './routes/$dominio/index'
import { DominioSignupRoute } from './routes/$dominio/signup'
import { DominioSettingsRoute } from './routes/$dominio/settings'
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

export const routeTree = rootRoute.addChildren([
  DominioLayoutRoute.addChildren([
	  DominioLoginRoute,            // /$dominio/login
 	  DominioSignupRoute,            // /$dominio/signup
   	DominioRecoverPasswordRoute,   // /$dominio/recover-password
    DominioResetPasswordRoute,     // /$dominio/reset-password
	  DominioIndexRoute,             // /$dominio/
    DominioSettingsRoute,          // /$dominio/settings
    DominioAdminRoute,             // /$dominio/admin
    DominioItemsRoute,            // /$dominio/items
    DominioPlanningNewRoute,       // /$dominio/planning/new
    DominioPlanningCalendarRoute,  // /$dominio/planning/calendar
    DominioPlanningAvailabilityRoute, // /$dominio/planning/disponibilidad
    DominioPlanningSettingsRoute,  // /$dominio/planning/settings
    DominioPlanningResourcesRoute, // /$dominio/planning/resources
    DominioPlanningDashboardRoute, // /$dominio/planning/dashboard
    ])
])

/* prettier-ignore-end */
