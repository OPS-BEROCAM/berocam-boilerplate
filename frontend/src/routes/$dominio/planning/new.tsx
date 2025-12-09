import { createRoute, useNavigate, redirect } from "@tanstack/react-router"
import {
  useDisclosure,
} from "@chakra-ui/react"
import { useEffect, useRef } from "react"
import AssignmentModal from "./AssignmentModal"
import { DominioLayoutRoute } from "../_layout"
import { RouteTemplate, isRouteAllowedForRole, mapRawRole, getHomeRouteForRole, } from "@/security/rolePermissions"
import type { UserPublic } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { useTranslation } from "react-i18next"


export const DominioPlanningNewRoute = createRoute({
  path: "planning/new",
  getParentRoute: () => DominioLayoutRoute,
   beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const role = mapRawRole(currentUser?.role_name)
    if (!isRouteAllowedForRole(role, RouteTemplate.PLANNING_NEW_ASSIGNMENT)) {
      const to = getHomeRouteForRole(role)
      throw redirect({
        to,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
  component: NewAssignmentEntry,
})

function NewAssignmentEntry() {
  const { t } = useTranslation("$dominio")
  const navigate = useNavigate()
  const { dominio } = DominioPlanningNewRoute.useParams()
  const search = DominioPlanningNewRoute.useSearch() as {
    fecha?: string
    hora?: string
    asignacionId?: string
    zonaId?: string
    tipoServicioId?: string
    orderId?: string
  }

  const modal = useDisclosure()
  const wasOpen = useRef(false)
  const { showErrorToast } = useCustomToast()

  useEffect(() => {
    // Si intento CREAR (sin asignacionId) y no hay orderId, bloqueo
    if (!search.asignacionId && !search.orderId) {
      showErrorToast(
        t("planningNewAssignment.errors.mustSelectOrderFirst"),
      )
      navigate({
        to: "/$dominio/planning/calendar",
        params: { dominio },
        replace: true,
      })
      return
    }
    modal.onOpen()
  }, [search.asignacionId, search.orderId, showErrorToast, navigate, dominio, modal])

  useEffect(() => {
    if (modal.open) {
      wasOpen.current = true
    } else if (wasOpen.current) {
      navigate({
        to: "/$dominio/planning/calendar",
        params: { dominio },
        replace: true,
      })
    }
  }, [modal.open, navigate, dominio])

  const goBack = () =>
    navigate({
      to: "/$dominio/planning/calendar",
      params: { dominio },
      replace: true,
    })

  return (
    <AssignmentModal
      isOpen={modal.open}
      onClose={goBack}
      asignacionId={search.asignacionId} // modo edición si viene
      initialDate={search.fecha} // precarga en creación
      initialTime={search.hora} // precarga en creación
      initialZonaId={search.zonaId} // precarga en creación
      initialTipoServicioId={search.tipoServicioId} // precarga en creación
      onSuccess={goBack} // volver al calendario al terminar
      orderId={search.orderId} // si viene, es modo edición
    />
  )
}

export default NewAssignmentEntry
