import { createRoute, useNavigate } from "@tanstack/react-router"
import {
  useDisclosure,
  Container,
  Heading,
  Text,
  Button,
} from "@chakra-ui/react"
import { useEffect, useRef } from "react"
import AssignmentModal from "./AssignmentModal"
import { DominioLayoutRoute } from "../_layout"
import { isOperator } from "@/utils/authz"
import { useQueryClient } from "@tanstack/react-query"
import type { UserPublic } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { useTranslation } from "react-i18next"

export const DominioPlanningNewRoute = createRoute({
  path: "planning/new",
  getParentRoute: () => DominioLayoutRoute,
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

  // Soft-guard de rol
  const qc = useQueryClient()
  const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
  if (!currentUser) return null

  if (!isOperator(currentUser)) {
    return (
      <Container maxW="full" py={10}>
        <Heading size="md" mb={2}>
          {t("planningNewAssignment.restrictedTitle")}
        </Heading>
        <Text mb={4}>
          {t("planningNewAssignment.restrictedMessage")}
        </Text>
        <Button
          onClick={() =>
            navigate({
              to: "/$dominio/",
              params: { dominio },
              replace: true,
            })
          }
        >
          {t("planningNewAssignment.backToHome")}
        </Button>
      </Container>
    )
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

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
