// components/PromptBlocks/EditPromptBlock.tsx
import { useEffect, useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Badge,
  Box,
  Button,
  HStack,
  Input,
  Text,
  Textarea,
  VStack,
} from "@chakra-ui/react"
import {
  DialogBody,
  DialogCloseTrigger,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
  DialogTitle,
} from "@/components/ui/dialog"
import { Field } from "@/components/ui/field"
import { Checkbox } from "@/components/ui/checkbox"
import { Controller, useForm, type SubmitHandler } from "react-hook-form"
import { FaEdit } from "react-icons/fa"

import type {
  PromptBlockOut,
  PromptBlockUpdate,
  PromptBlockNewVersionRequest,
} from "@/client"
import { PromptBlocksService } from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import PromptBlockVersions from "@/components/PromptBlocks/PromptBlockVersions"

interface EditPromptBlockProps {
  block: PromptBlockOut
}

type FormValues = {
  locale: string
  version_name: string
  version_comment: string
  content: string
  is_active: boolean
}

const KIND_LABELS: Record<string, string> = {
  system_core: "System Core",
  style: "Style",
  tactical: "Tactical",
  service_catalog: "Service Catalog",
  tools_catalog: "Tools Catalog",
  system_extra: "System Extra",
}

const EditPromptBlock = ({ block }: EditPromptBlockProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const {
    register,
    control,
    handleSubmit,
    reset,
    watch,
    getValues,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    mode: "onChange",
    criteriaMode: "all",
    defaultValues: {
      locale: block.locale ?? "",
      version_name: block.version_name ?? "",
      version_comment: block.version_comment ?? "",
      content: block.content ?? "",
      is_active: !!block.is_active,
    },
  })

  useEffect(() => {
    if (isOpen) {
      reset({
        locale: block.locale ?? "",
        version_name: block.version_name ?? "",
        version_comment: block.version_comment ?? "",
        content: block.content ?? "",
        is_active: !!block.is_active,
      })
    }
  }, [isOpen, block, reset])

  // PATCH (actualizar versión existente)
  const updateMutation = useMutation({
    mutationFn: (payload: PromptBlockUpdate) =>
      PromptBlocksService.promptBlocksUpdatePromptBlock(block.id, payload),
    onSuccess: () => {
      showSuccessToast("Bloque de prompt actualizado correctamente.")
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.locale ?? "",
        ],
      })
      setIsOpen(false)
    },
    onError: (err: ApiError) => handleError(err),
  })

  // POST /{id}/new-version (crear nueva versión desde este prompt)
  const newVersionMutation = useMutation({
    mutationFn: (payload: PromptBlockNewVersionRequest) =>
      PromptBlocksService.promptBlocksCreateNewVersionFromPrompt(
        block.id,
        payload
      ),
    onSuccess: () => {
      showSuccessToast("Nueva versión creada correctamente.")
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.locale ?? "",
        ],
      })
      // No cierro el modal: así puedes seguir viendo/ajustando
    },
    onError: (err: ApiError) => handleError(err),
  })

  const onSubmit: SubmitHandler<FormValues> = (data) => {
    const body: PromptBlockUpdate = {
      locale: data.locale.trim() || null,
      version_name: data.version_name.trim() || null,
      version_comment: data.version_comment.trim() || null,
      content: data.content,
      is_active: data.is_active,
    }
    updateMutation.mutate(body)
  }

  const handleSaveAsNewVersion = () => {
    const values = getValues()
    const payload: PromptBlockNewVersionRequest = {
      content: values.content,
      version_name: values.version_name.trim() || null,
      version_comment: values.version_comment.trim() || null,
      // Si marcas "activo", esta nueva versión se activa
      activate: values.is_active ?? false,
    }
    newVersionMutation.mutate(payload)
  }

  const contentValue = watch("content") ?? ""
  const canSave = !isSubmitting && contentValue.trim().length > 0

  const kindLabel = KIND_LABELS[block.kind] ?? block.kind

  return (
    <DialogRoot
      size="full"
      placement="center"
      open={isOpen}
      onOpenChange={({ open }) => setIsOpen(open)}
    >
      {/* Botón que abre el modal */}
      <Button
        variant="ghost"
        size="sm"
        onClick={() => setIsOpen(true)}
      >
        <HStack gap={1}>
          <FaEdit fontSize="14px" />
          <Text>Editar</Text>
          {block.is_active && (
            <Badge colorPalette="green" variant="subtle">
              activo
            </Badge>
          )}
        </HStack>
      </Button>

      <DialogContent
        maxW="6xl"
        w="100%"
        h="90vh"
        display="flex"
        flexDirection="column"
        overflow="hidden" // evitamos scroll externo
      >
        <form
          onSubmit={handleSubmit(onSubmit)}
          style={{ display: "flex", flexDirection: "column", height: "100%" }}
          noValidate
        >
          <DialogHeader>
            <HStack justify="space-between" align="flex-start">
              <Box>
                <DialogTitle>
                  Editar bloque de prompt – {kindLabel}{" "}
                  {block.locale ? `(${block.locale})` : ""}
                </DialogTitle>
                <Text fontSize="sm" color="gray.600">
                  Versión actual: v{block.version ?? "?"}
                </Text>
              </Box>
              {/* Historial / gestión de versiones (incluido crear nueva desde ahí) */}
              <PromptBlockVersions block={block} />
            </HStack>
          </DialogHeader>

          <DialogBody
            flex="1"
            overflow="hidden" // sin scroll aquí; solo en el contenido
            display="flex"
            flexDirection="column"
          >
            <VStack align="stretch" gap={4} flex="1" minH={0}>
              {/* Fila 1: Kind (select cerrado, no editable) + Locale + Activo */}
              <HStack gap={3} align="flex-end">
                <Field label="Kind">
                  <select
                    value={block.kind}
                    disabled
                    style={{
                      width: "100%",
                      padding: "6px 8px",
                      borderRadius: "4px",
                      border: "1px solid var(--chakra-colors-gray-200)",
                      fontSize: "0.875rem",
                      backgroundColor: "var(--chakra-colors-gray-100)",
                    }}
                  >
                    <option value="system_core">System Core</option>
                    <option value="style">Style</option>
                    <option value="tactical">Tactical</option>
                    <option value="service_catalog">Service Catalog</option>
                    <option value="tools_catalog">Tools Catalog</option>
                    <option value="system_extra">System Extra</option>
                  </select>
                </Field>

                <Field label="Locale" invalid={!!errors.locale}>
                  <Input
                    placeholder="es-DO, es, en-US..."
                    {...register("locale")}
                  />
                </Field>

                <Controller
                  name="is_active"
                  control={control}
                  render={({ field }) => (
                    <Field>
                      <Checkbox
                        checked={field.value}
                        onCheckedChange={({ checked }) =>
                          field.onChange(checked)
                        }
                      >
                        ¿Está activo?
                      </Checkbox>
                    </Field>
                  )}
                />
              </HStack>

              {/* Fila 2: Nombre de versión (fila única) */}
              <Field
                label="Nombre de versión"
                invalid={!!errors.version_name}
              >
                <Input
                  placeholder="v1 inicial, versión test A, ..."
                  {...register("version_name")}
                />
              </Field>

              {/* Fila 3: Comentario de versión */}
              <Field
                label="Comentario de versión"
                invalid={!!errors.version_comment}
              >
                <Textarea
                  rows={2}
                  placeholder="Describe cambios relevantes respecto a versiones anteriores."
                  {...register("version_comment")}
                />
              </Field>

              {/* Fila 4: Contenido (prompt) ocupando todo el espacio restante, con un solo scroll */}
              <Box flex="1" minH={0}>
                <Field
                  required
                  invalid={!!errors.content}
                  errorText={errors.content?.message}
                  label={`Contenido del prompt (${contentValue.length} caracteres)`}
                >
                  <Box
                    w="100%"
                    h="100%"
                    maxH="100%"
                    borderWidth="1px"
                    borderRadius="md"
                    overflowY="auto" // único scroll
                    bg="gray.50"
                    p={2}
                  >
                    <Textarea
                      {...register("content", {
                        required: "El contenido del prompt es obligatorio",
                        validate: (v) =>
                          (v?.trim()?.length ?? 0) > 0 ||
                          "El contenido no puede estar vacío",
                      })}
                      w="100%"
                      minH="50vh"
                      resize="none"
                      border="none"
                      bg="transparent"
                      fontFamily="monospace"
                      fontSize="sm"
                      spellCheck={false}
                    />
                  </Box>
                </Field>
              </Box>
            </VStack>
          </DialogBody>

          <DialogFooter gap={2}>
            <Button
              variant="subtle"
              colorPalette="gray"
              onClick={() => setIsOpen(false)}
              disabled={isSubmitting || updateMutation.isPending}
            >
              Cancelar
            </Button>

            {/* Botón guardar como nueva versión */}
            <Button
              type="button"
              variant="outline"
              disabled={!canSave || newVersionMutation.isPending}
              loading={newVersionMutation.isPending}
              onClick={(e) => {
                e.preventDefault()
                handleSaveAsNewVersion()
              }}
            >
              Guardar como nueva versión
            </Button>

            {/* Guardar cambios en esta versión */}
            <Button
              type="submit"
              variant="solid"
              disabled={!canSave || updateMutation.isPending}
              loading={isSubmitting || updateMutation.isPending}
            >
              Guardar cambios
            </Button>
          </DialogFooter>

          <DialogCloseTrigger />
        </form>
      </DialogContent>
    </DialogRoot>
  )
}

export default EditPromptBlock
