// Import Routes

import { rootRoute } from './routes/__root'
import { DominioIndexRoute } from './routes/$dominio/index'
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
    DominioSettingsEmpresaRoute            // /$dominio/empresa/settings
    ])
])

/* prettier-ignore-end */
