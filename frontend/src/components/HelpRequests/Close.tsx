// components/HelpRequests/Close.tsx
import { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Button,
  Text,
  HStack,
  Icon,
  Badge,
} from "@chakra-ui/react"
import {
  DialogActionTrigger,
  DialogBody,
  DialogCloseTrigger,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { FaLock } from "react-icons/fa"
import type { HelpRequestOut, HelpRequestUpdate } from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import { HelpRequestsService } from "@/client/services/HelpRequestsService"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import useAuth from "@/hooks/useAuth"

interface CloseHelpRequestProps {
  helpRequest: HelpRequestOut
}

const CloseHelpRequest = ({ helpRequest }: CloseHelpRequestProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()
  const { user } = useAuth()

  const isClosed = (helpRequest as any).status === "closed"

  const mutation = useMutation({
    mutationFn: async () => {
      const body: HelpRequestUpdate = {
        status: "closed",
        last_updated_at: new Date().toISOString(),
        ...(user?.id ? { updated_by_id: user.id } : {}),
      }
      return HelpRequestsService.helpRequestsUpdateHelpRequest(helpRequest.id, body)
    },
    onSuccess: () => {
      showSuccessToast("Solicitud cerrada correctamente.")
      queryClient.invalidateQueries({ queryKey: ["helpRequests"] })
      queryClient.invalidateQueries({ queryKey: ["helpRequest", helpRequest.id] })
      setIsOpen(false)
    },
    onError: (err: ApiError) => handleError(err),
  })

  return (
    <DialogRoot
      size={{ base: "xs", md: "sm" }}
      placement="center"
      open={isOpen}
      onOpenChange={({ open }) => setIsOpen(open)}
    >
      {/* MISMO PATRÓN QUE EditHelpRequest: DialogTrigger asChild + Button */}
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          disabled={isClosed}
          title={isClosed ? "Ya está cerrada" : "Cerrar solicitud"}
        >
          <HStack gap={2}>
            <Icon as={FaLock} aria-hidden />
            <Text>{isClosed ? "Cerrada" : "Cerrar solicitud"}</Text>
            {isClosed && <Badge colorPalette="gray">closed</Badge>}
          </HStack>
        </Button>
      </DialogTrigger>

      <DialogContent>
        <DialogHeader>
          <DialogTitle>Cerrar solicitud</DialogTitle>
        </DialogHeader>

        <DialogBody>
          <Text mb={2}>
            ¿Seguro que quieres marcar esta solicitud como <b>cerrada</b>?
          </Text>
          <Text color="gray.600" fontSize="sm">
            Se actualizarán el <i>estado</i> a <b>closed</b>, la <i>fecha de actualización</i> y el <i>usuario</i>.
          </Text>
        </DialogBody>

        <DialogFooter gap={2}>
          <DialogActionTrigger asChild>
            <Button variant="subtle" colorPalette="gray" disabled={mutation.isPending}>
              Cancelar
            </Button>
          </DialogActionTrigger>
          <Button
            variant="solid"
            colorPalette="red"
            onClick={() => mutation.mutate()}
            loading={mutation.isPending}
          >
            Confirmar cierre
          </Button>
        </DialogFooter>

        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

export default CloseHelpRequest

