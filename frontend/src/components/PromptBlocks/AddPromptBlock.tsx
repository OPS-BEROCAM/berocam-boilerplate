// components/PromptBlocks/AddPromptBlock.tsx
import { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { type SubmitHandler, useForm } from "react-hook-form"

import {
  Button,
  DialogActionTrigger,
  DialogTitle,
  Input,
  Text,
  Textarea,
  VStack,
  Box,
} from "@chakra-ui/react"

import { PromptBlocksService } from "@/client"
import type { PromptBlockCreate } from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import {
  DialogBody,
  DialogCloseTrigger,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
} from "@/components/ui/dialog"
import { Field } from "@/components/ui/field"
import { Checkbox } from "@/components/ui/checkbox"


/* Kinds permitidos */
const KIND_IDS = [
  "system_core",
  "style",
  "tactical",
  "service_catalog",
  "tools_catalog",
  "system_extra",
] as const

type KindId = (typeof KIND_IDS)[number]
type KindEnum = PromptBlockCreate["kind"]

const isKindId = (v: unknown): v is KindId =>
  typeof v === "string" && KIND_IDS.includes(v as KindId)

type FormValues = {
  kind: string
  locale?: string | null
  version_name?: string | null
  version_comment?: string | null
  content: string
}

const AddPromptBlock = () => {
  const [isOpen, setIsOpen] = useState(false)
  const [isActive, setIsActive] = useState(true)

  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors, isValid, isSubmitting },
  } = useForm<FormValues>({
    mode: "onChange",
    criteriaMode: "all",
    defaultValues: {
      kind: "system_core",
      locale: "",
      version_name: "",
      version_comment: "",
      content: "",
    },
  })

  const mutation = useMutation({
    mutationFn: (payload: PromptBlockCreate) =>
      PromptBlocksService.promptBlocksCreatePromptBlock(payload, true),
    onSuccess: () => {
      showSuccessToast("Bloque creado correctamente.")
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      reset()
      setIsActive(true)
      setIsOpen(false)
    },
    onError: (err: ApiError) => {
      handleError(err)
    },
  })

  const onSubmit: SubmitHandler<FormValues> = (data) => {
    const rawKind = (data.kind ?? "").trim()
    const locale = (data.locale ?? "").toString().trim()
    const version_name = (data.version_name ?? "").toString().trim()
    const version_comment = (data.version_comment ?? "").toString().trim()

    const kind = (isKindId(rawKind) ? rawKind : "system_core") as KindEnum

    const payload: PromptBlockCreate = {
      empresa_id: null,
      kind,
      locale: locale || null,
      version_name: version_name || null,
      version_comment: version_comment || null,
      content: data.content,
      is_active: isActive,
    }

    mutation.mutate(payload)
  }

  const contentLen = (watch("content") ?? "").length

  return (
    <DialogRoot
      size={{ base: "xs", md: "lg" }}
      placement="center"
      open={isOpen}
      onOpenChange={({ open }) => setIsOpen(open)}
    >
      <DialogActionTrigger asChild>
        <Button
          alignSelf="flex-start"
          size="sm"
          variant="solid"
          onClick={() => setIsOpen(true)}
        >
          Nuevo bloque
        </Button>
      </DialogActionTrigger>

      <DialogContent>
        <form onSubmit={handleSubmit(onSubmit)} noValidate>
          <DialogHeader>
            <DialogTitle>Crear nuevo bloque de prompt</DialogTitle>
          </DialogHeader>

          <DialogBody>
            <Text mb={3} fontSize="sm" color="gray.600">
              Define el tipo, locale y contenido del bloque. Si se marca como
              activo, desactivará versiones previas de la misma combinación
              (empresa, kind, locale).
            </Text>

            <VStack gap={4} align="stretch">
              {/* KIND → select cerrado */}
              <Field
                required
                invalid={!!errors.kind}
                errorText={errors.kind?.toString()}
                label="Kind"
              >
                <Box
                  as="select"
                  {...register("kind", {
                    required: "El kind es obligatorio",
                    validate: (v) =>
                      isKindId(v) ||
                      "Debe ser uno de: system_core, style, tactical, service_catalog, tools_catalog, system_extra",
                  })}
                  style={{
                    width: "100%",
                    padding: "6px 8px",
                    borderRadius: "4px",
                    border: "1px solid var(--chakra-colors-gray-200)",
                    fontSize: "0.875rem",
                  }}
                >
                  <option value="system_core">System Core</option>
                  <option value="style">Style</option>
                  <option value="tactical">Tactical</option>
                  <option value="service_catalog">Service Catalog</option>
                  <option value="tools_catalog">Tools Catalog</option>
                  <option value="system_extra">System Extra</option>
                </Box>
              </Field>

              <Field label="Locale" invalid={!!errors.locale}>
                <Input
                  size="sm"
                  placeholder="es-DO, es, en-US... (opcional)"
                  {...register("locale")}
                />
              </Field>

              <Field
                label="Nombre de versión"
                invalid={!!errors.version_name}
                errorText={errors.version_name?.toString()}
              >
                <Input
                  size="sm"
                  placeholder="Ej. 'Baseline', 'Tono neutro v2'..."
                  {...register("version_name")}
                />
              </Field>

              <Field
                label="Comentario de versión"
                invalid={!!errors.version_comment}
                errorText={errors.version_comment?.toString()}
              >
                <Textarea
                  rows={2}
                  placeholder="Describe el cambio respecto a la versión anterior (opcional)"
                  {...register("version_comment")}
                />
              </Field>

              <Field
                required
                label={`Contenido (${contentLen} caracteres)`}
                invalid={!!errors.content}
                errorText={errors.content?.message}
              >
                <Textarea
                  rows={10}
                  placeholder="Texto del prompt o JSON (tools_catalog)..."
                  {...register("content", {
                    required: "El contenido es obligatorio",
                    validate: (v) =>
                      (v?.trim()?.length ?? 0) > 0 ||
                      "El contenido no puede estar vacío",
                  })}
                />
              </Field>


        
          <Checkbox
            checked={isActive}
            onCheckedChange={(checked) => setIsActive(!!checked)}
          >
            Marcar como activo
          </Checkbox>
            </VStack>
          </DialogBody>

          <DialogFooter gap={2}>
            <DialogActionTrigger asChild>
              <Button
                variant="subtle"
                colorPalette="gray"
                disabled={isSubmitting}
              >
                Cancelar
              </Button>
            </DialogActionTrigger>
            <Button
              variant="solid"
              type="submit"
              disabled={!isValid || isSubmitting}
              loading={isSubmitting || mutation.isPending}
            >
              Guardar
            </Button>
          </DialogFooter>
        </form>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

export default AddPromptBlock
