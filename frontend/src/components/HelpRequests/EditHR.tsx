import { useEffect, useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { FormProvider, useForm, type SubmitHandler } from "react-hook-form"
import {
  Button,
  Input,
  Text,
  VStack,
  Textarea,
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
import { Field } from "@/components/ui/field"
import { ComboBox } from "@/components/ui/combobox"
import { FaExchangeAlt } from "react-icons/fa"

import type { ApiError } from "@/client/core/ApiError"
import { HelpRequestsService } from "@/client/services/HelpRequestsService"
import type { HelpRequestOut, HelpRequestUpdate } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

/* -------------------------------------------------------------
   Props
------------------------------------------------------------- */
interface EditHelpRequestProps {
  helpRequest: HelpRequestOut
}

/* -------------------------------------------------------------
   Opciones (se muestran en español; se guardan ids oficiales)
------------------------------------------------------------- */
const KIND_OPTIONS = [
  { id: "user_request", descripcion: "Solicitud de usuario" },
  { id: "bot_issue", descripcion: "Incidencia del bot" },
  { id: "notification", descripcion: "Notificación" },
] as const

const STATUS_OPTIONS = [
  { id: "pending", descripcion: "Pendiente" },
  { id: "in_progress", descripcion: "En curso" },
  { id: "closed", descripcion: "Cerrada" },
] as const

/* Derivar literales a partir de las opciones */
type KindId = typeof KIND_OPTIONS[number]["id"]           // "user_request" | "bot_issue" | "notification"
type StatusId = typeof STATUS_OPTIONS[number]["id"]       // "pending" | "in_progress" | "closed"

/* Type guards */
function isKindId(v: unknown): v is KindId {
  return KIND_OPTIONS.some(o => o.id === v)
}
function isStatusId(v: unknown): v is StatusId {
  return STATUS_OPTIONS.some(o => o.id === v)
}

/* -------------------------------------------------------------
   Form
------------------------------------------------------------- */
type FormValues = {
  summary: string
  comments?: string
  kind_id?: KindId | "" | null
  status_id?: StatusId | "" | null
}

/* -------------------------------------------------------------
   Componente
------------------------------------------------------------- */
const EditHelpRequest = ({ helpRequest }: EditHelpRequestProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const methods = useForm<FormValues>({
    mode: "onChange",
    criteriaMode: "all",
    defaultValues: {
      summary: "",
      comments: "",
      kind_id: "",
      status_id: "",
    },
  })

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors, isSubmitting, isValid, isDirty },
  } = methods

  useEffect(() => {
    if (isOpen) {
      const k = (helpRequest as any).kind
      const s = (helpRequest as any).status
      reset({
        summary: helpRequest.summary ?? "",
        comments: helpRequest.comments ?? "",
        kind_id: isKindId(k) ? k : "",
        status_id: isStatusId(s) ? s : "",
      })
    }
  }, [isOpen, helpRequest, reset])

  const mutation = useMutation({
    mutationFn: (payload: HelpRequestUpdate) =>
      HelpRequestsService.helpRequestsUpdateHelpRequest(helpRequest.id, payload),
    onSuccess: () => {
      showSuccessToast("Solicitud actualizada correctamente.")
      queryClient.invalidateQueries({ queryKey: ["helpRequests"] })
      setIsOpen(false)
    },
    onError: (err: ApiError) => handleError(err),
  })

  const onSubmit: SubmitHandler<FormValues> = (data) => {
    const summary = (data.summary ?? "").trim()
    const comments = (data.comments ?? "").trim()

    const kind = isKindId(data.kind_id) ? data.kind_id : null
    const status = isStatusId(data.status_id) ? data.status_id : null

    const body: HelpRequestUpdate = {
      summary,
      comments: comments || null,
      kind,
      status,
    }
    mutation.mutate(body)
  }

  const canSave =
    isValid && isDirty && !isSubmitting && (watch("summary")?.trim()?.length ?? 0) > 0

  return (
    <DialogRoot
      size={{ base: "xs", md: "md" }}
      placement="center"
      open={isOpen}
      onOpenChange={({ open }) => setIsOpen(open)}
    >
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm">
          <FaExchangeAlt fontSize="16px" />
          Editar solicitud
        </Button>
      </DialogTrigger>

      <DialogContent>
        <FormProvider {...methods}>
          <form onSubmit={handleSubmit(onSubmit)} noValidate>
            <DialogHeader>
              <DialogTitle>Editar solicitud</DialogTitle>
            </DialogHeader>

            <DialogBody>
              <Text mb={4}>Actualiza los datos de la solicitud de ayuda.</Text>
              <VStack gap={4}>
                <Field
                  required
                  invalid={!!errors.summary}
                  errorText={errors.summary?.message}
                  label="Resumen"
                >
                  <Input
                    id="summary"
                    placeholder="Resumen (obligatorio)"
                    type="text"
                    {...register("summary", {
                      required: "El resumen es obligatorio",
                      validate: (v) =>
                        (v?.trim()?.length ?? 0) > 0 || "El resumen no puede estar vacío",
                    })}
                  />
                </Field>

                <Field label="Comentarios" invalid={!!errors.comments} errorText={errors.comments?.message}>
                  <Textarea
                    id="comments"
                    placeholder="Comentarios (opcional)"
                    {...register("comments")}
                  />
                </Field>

                {/* KIND */}
                <ComboBox
                  name="kind_id"
                  label="Tipo de solicitud"
                  placeholder="Selecciona tipo..."
                  options={KIND_OPTIONS as unknown as { id: string; descripcion: string }[]}
                />

                {/* STATUS */}
                <ComboBox
                  name="status_id"
                  label="Estado"
                  placeholder="Selecciona estado..."
                  options={STATUS_OPTIONS as unknown as { id: string; descripcion: string }[]}
                />
              </VStack>
            </DialogBody>

            <DialogFooter gap={2}>
              <DialogActionTrigger asChild>
                <Button variant="subtle" colorPalette="gray" disabled={isSubmitting}>
                  Cancelar
                </Button>
              </DialogActionTrigger>
              <Button variant="solid" type="submit" disabled={!canSave} loading={isSubmitting}>
                Guardar
              </Button>
            </DialogFooter>
            <DialogCloseTrigger />
          </form>
        </FormProvider>
      </DialogContent>
    </DialogRoot>
  )
}

export default EditHelpRequest



