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
import { Controller, type SubmitHandler, useForm } from "react-hook-form"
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
import { useTranslation } from "react-i18next"

// ------------------------------------------------------------
// 🔥 Props ampliadas para permitir control externo 🔥
// ------------------------------------------------------------
export interface EditPromptBlockProps {
  block: PromptBlockOut

  /** Si quieres abrir el modal desde fuera */
  externalOpen?: boolean

  /** Se llama cuando el modal se cierra desde fuera */
  onExternalClose?: () => void

  /** Oculta el botón Editar (cuando lo usas como editor interno) */
  hideTrigger?: boolean
}

type FormValues = {
  version_name: string
  version_comment: string
  content: string
  is_approved: boolean
  pattern: string
}

const EditPromptBlock = ({
  block,
  externalOpen,
  onExternalClose,
  hideTrigger = false,
}: EditPromptBlockProps) => {
  // Namespace promptBlocks
  const { t } = useTranslation("promptBlocks")
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const isControlled = externalOpen !== undefined
  const [openInternal, setOpenInternal] = useState(false)
  const isOpen = isControlled ? externalOpen! : openInternal

  const isActive = !!block.is_active

  const {
    register,
    control,
    handleSubmit,
    watch,
    reset,
    getValues,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    mode: "onChange",
    defaultValues: {
      version_name: block.version_name ?? "",
      version_comment: block.version_comment ?? "",
      content: block.content ?? "",
      is_approved: !!block.is_approved,
      pattern: block.pattern ?? "default",
    },
  })

  useEffect(() => {
    if (isOpen) {
      reset({
        version_name: block.version_name ?? "",
        version_comment: block.version_comment ?? "",
        content: block.content ?? "",
        is_approved: !!block.is_approved,
        pattern: block.pattern ?? "default",
      })
    }
  }, [isOpen, block, reset])

  const onOpenChange = ({ open }: { open: boolean }) => {
    if (isControlled) {
      if (!open) onExternalClose?.()
    } else {
      setOpenInternal(open)
    }
  }

  // ------ PATCH existing version ------
  const updateMutation = useMutation({
    mutationFn: (payload: PromptBlockUpdate) =>
      PromptBlocksService.promptBlocksUpdatePromptBlock(block.id, payload),
    onSuccess: () => {
      showSuccessToast(t("Versión actualizada correctamente."))
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.pattern ?? "default",
          block.locale ?? "",
        ],
      })

      if (isControlled) onExternalClose?.()
      else setOpenInternal(false)
    },
    onError: (err: ApiError) => handleError(err),
  })

  // ------ POST new version from this one ------
  const newVersionMutation = useMutation({
    mutationFn: (payload: PromptBlockNewVersionRequest) =>
      PromptBlocksService.promptBlocksCreateNewVersionFromPrompt(
        block.id,
        payload,
      ),
    onSuccess: () => {
      showSuccessToast(t("Nueva versión creada correctamente."))
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.pattern ?? "default",
          block.locale ?? "",
        ],
      })
    },
    onError: (err: ApiError) => handleError(err),
  })

  const onSubmit: SubmitHandler<FormValues> = (data) => {
    const payload: PromptBlockUpdate = {
      version_name: data.version_name.trim() || null,
      version_comment: data.version_comment.trim() || null,
      content: data.content,
      is_approved: data.is_approved,
      pattern: (data.pattern ?? "").trim() || undefined,
    }

    updateMutation.mutate(payload)
  }

  const handleSaveAsNewVersion = () => {
    const values = getValues()

    const payload: PromptBlockNewVersionRequest = {
      content: values.content,
      version_name: values.version_name.trim() || null,
      version_comment: values.version_comment.trim() || null,
      activate: false,
    }

    newVersionMutation.mutate(payload)
  }

  const contentValue = watch("content") ?? ""
  const patternValue = watch("pattern") ?? ""
  const canSave =
    contentValue.trim().length > 0 &&
    patternValue.trim().length > 0 &&
    !isSubmitting

  // Etiqueta legible del kind (usa promptBlocks.kind.*, con fallback)
  const kindLabel =
    t(`kind.${block.kind}`, { defaultValue: block.kind }) ?? block.kind

  return (
    <DialogRoot
      size="full"
      placement="center"
      open={isOpen}
      onOpenChange={onOpenChange}
    >
      {/* Trigger solo cuando no es editor interno */}
      {!hideTrigger && !isControlled && (
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setOpenInternal(true)}
        >
          <HStack gap={1}>
            <FaEdit fontSize="14px" />
            <Text>{t("Editar")}</Text>

            {block.is_active && (
              <Badge colorPalette="green" variant="subtle">
                {t("activo")}
              </Badge>
            )}

            {block.is_approved && !block.is_active && (
              <Badge colorPalette="blue" variant="subtle">
                {t("Aprobado")}
              </Badge>
            )}
          </HStack>
        </Button>
      )}

      <DialogContent
        maxW="6xl"
        w="100%"
        h="90vh"
        display="flex"
        flexDirection="column"
        overflow="hidden"
      >
        <form
          onSubmit={handleSubmit(onSubmit)}
          style={{ display: "flex", flexDirection: "column", height: "100%" }}
          noValidate
        >
          <DialogHeader>
            <DialogTitle>
              {t("Editar bloque", "Editar bloque")}
            </DialogTitle>
          </DialogHeader>

          <DialogBody flex="1" overflow="hidden">
            <VStack gap={4} align="stretch" flex="1" minH={0}>
              <HStack gap={4}>
                <Field
                  label={t("pattern.short", "Patrón")}
                  invalid={!!errors.pattern}
                  errorText={errors.pattern?.toString()}
                >
                  <Input
                    size="sm"
                    {...register("pattern", {
                      required: t("pattern.required", "El pattern es obligatorio"),
                      validate: (v) =>
                        (v?.trim()?.length ?? 0) > 0 ||
                        t("pattern.empty", "El pattern no puede estar vacío"),
                    })}
                  />
                </Field>

                <Field label={t("Agente")}>
                  <Input value={block.agent ?? ""} disabled size="sm" />
                </Field>

                <Field label={t("Tipo")}>
                  <Input value={block.kind} disabled size="sm" />
                </Field>

                <Field label={t("Versión")}>
                  <Input value={`v${block.version ?? ""}`} disabled size="sm" />
                </Field>

                <Field label={t("Estado")}>
                  <VStack align="flex-start" gap={1}>
                    <Checkbox checked={isActive} disabled>
                      {t("Activo")}
                    </Checkbox>

                    <Controller
                      name="is_approved"
                      control={control}
                      render={({ field }) => (
                        <Checkbox
                          checked={field.value}
                          onCheckedChange={({ checked }) =>
                            field.onChange(checked === true)
                          }
                        >
                          {t("Aprobado")}
                        </Checkbox>
                      )}
                    />
                  </VStack>
                </Field>
              </HStack>

              <Field label={t("Nombre de versión")}>
                <Input
                  size="sm"
                  placeholder={t("v1 inicial, ajuste X...")}
                  {...register("version_name")}
                />
              </Field>

              <Field label={t("Comentario de versión")}>
                <Textarea
                  rows={2}
                  placeholder={t("Describe los cambios...")}
                  {...register("version_comment")}
                />
              </Field>

              <Box flex="1" minH={0}>
                <Field
                  label={t("Contenido del bloque ({{count}} caracteres)", {
                    count: contentValue.length,
                  })}
                  invalid={!!errors.content}
                  errorText={errors.content?.message}
                >
                  <Box
                    w="100%"
                    h="100%"
                    borderWidth="1px"
                    borderRadius="md"
                    overflowY="auto"
                    bg="gray.50"
                    p={2}
                  >
                    <Textarea
                      {...register("content", {
                        required: t("El contenido del prompt es obligatorio"),
                        validate: (v) =>
                          (v?.trim()?.length ?? 0) > 0 ||
                          t("El contenido no puede estar vacío"),
                      })}
                      w="100%"
                      minH="45vh"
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

          <DialogFooter gap={3}>
            <Button
              variant="subtle"
              colorPalette="gray"
              onClick={() =>
                isControlled ? onExternalClose?.() : setOpenInternal(false)
              }
            >
              {t("Cancelar")}
            </Button>

            <Button
              variant="outline"
              size="sm"
              disabled={!canSave || newVersionMutation.isPending}
              loading={newVersionMutation.isPending}
              onClick={(e) => {
                e.preventDefault()
                handleSaveAsNewVersion()
              }}
            >
              {t("Guardar como nueva versión")}
            </Button>

            <Button
              variant="solid"
              size="sm"
              type="submit"
              disabled={!canSave || updateMutation.isPending}
              loading={isSubmitting || updateMutation.isPending}
            >
              {t("Guardar cambios")}
            </Button>
          </DialogFooter>

          <DialogCloseTrigger />
        </form>
      </DialogContent>
    </DialogRoot>
  )
}

export default EditPromptBlock
