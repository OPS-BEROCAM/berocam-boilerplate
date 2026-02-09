// components/PromptBlocks/EditPromptBlock.tsx
import { useEffect, useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Box,
  Button,
  HStack,
  Input,
  Text,
  Textarea,
  VStack,
  Checkbox,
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

export interface EditPromptBlockProps {
  block: PromptBlockOut
  externalOpen?: boolean
  onExternalClose?: () => void
  hideTrigger?: boolean
}

type FormValues = {
  version_name: string
  version_comment: string
  content: string
  is_approved: boolean
}

const EditPromptBlock = ({
  block,
  externalOpen,
  onExternalClose,
  hideTrigger = false,
}: EditPromptBlockProps) => {
  const { t } = useTranslation("promptBlocks")
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const isControlled = externalOpen !== undefined
  const [openInternal, setOpenInternal] = useState(false)
  const isOpen = isControlled ? externalOpen! : openInternal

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
    },
  })

  const isActive = !!block.is_active
  const approvedValue = watch("is_approved")
  const isApprovedCurrent =
    approvedValue === undefined ? !!block.is_approved : !!approvedValue

  // Si quieres que otros campos se congelen al aprobar:
  const canEditFields = !isActive && !isApprovedCurrent

  // Aprobado solo NO es editable cuando la versión está activa
  const canEditApproved = !isActive

  useEffect(() => {
    if (isOpen) {
      reset({
        version_name: block.version_name ?? "",
        version_comment: block.version_comment ?? "",
        content: block.content ?? "",
        is_approved: !!block.is_approved,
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
      queryClient.invalidateQueries({ queryKey: ["promptBlocksNestor"] })
      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.pattern ?? "default",
          block.procedimiento ?? "base",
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
      queryClient.invalidateQueries({ queryKey: ["promptBlocksNestor"] })
      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.pattern ?? "default",
          block.procedimiento ?? "base",
          block.locale ?? "",
        ],
      })
    },
    onError: (err: ApiError) => handleError(err),
  })

  const contentValue = watch("content") ?? ""
  const patternValue = block.pattern ?? "default"
  const procedimientoValue = block.procedimiento ?? "base"

  const [tokenCount, setTokenCount] = useState<number | null>(null)
  const [tokenError, setTokenError] = useState<string | null>(null)
  const [isCountingTokens, setIsCountingTokens] = useState(false)

  const onSubmit: SubmitHandler<FormValues> = (data) => {
    const payload: PromptBlockUpdate = {
      version_name: data.version_name.trim() || null,
      version_comment: data.version_comment.trim() || null,
      content: data.content,
      is_approved: data.is_approved,
      pattern: patternValue.trim() || undefined,
      procedimiento: procedimientoValue.trim() || undefined,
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

  const hasApprovalChange =
    approvedValue !== undefined &&
    !!approvedValue !== !!block.is_approved

  const canModify = canEditFields || canEditApproved || hasApprovalChange

  const canSave =
    canModify &&
    contentValue.trim().length > 0 &&
    patternValue.trim().length > 0 &&
    procedimientoValue.trim().length > 0 &&
    !isSubmitting

  useEffect(() => {
    setTokenCount(null)
    setTokenError(null)
  }, [contentValue])

  const handleCalculateTokens = async () => {
    setIsCountingTokens(true)
    setTokenError(null)
    try {
      const { encodingForModel, getEncoding } = await import("js-tiktoken")
      let encoder
      try {
        encoder = encodingForModel("gpt-4o-mini")
      } catch {
        try {
          encoder = getEncoding("o200k_base")
        } catch {
          encoder = getEncoding("cl100k_base")
        }
      }

      const count = encoder.encode(contentValue).length
      const freeFn = (encoder as any)?.free
      if (typeof freeFn === "function") {
        freeFn.call(encoder)
      }
      setTokenCount(count)
    } catch (err) {
      setTokenError(t("No se pudo calcular tokens."))
    } finally {
      setIsCountingTokens(false)
    }
  }

  return (
    <DialogRoot
      size="full"
      placement="center"
      open={isOpen}
      onOpenChange={onOpenChange}
    >
      {!hideTrigger && !isControlled && (
        <Button
          variant="ghost"
          size="sm"
          aria-label={t("Editar")}
          title={t("Editar")}
          _hover={{ color: "blue.600", bg: "blue.50" }}
          color="gray.600"
          onClick={() => setOpenInternal(true)}
        >
          <FaEdit fontSize="15px" />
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
            <DialogTitle>{t("edit.title", "Editar bloque")}</DialogTitle>
          </DialogHeader>

          <DialogBody flex="1" overflow="hidden">
            <VStack gap={4} align="stretch" flex="1" minH={0}>
              <HStack gap={4}>
                <Field label={t("pattern.short", "Patrón")}>
                  <Input
                    size="sm"
                    disabled
                    value={block.pattern ?? "default"}
                  />
                </Field>

                <Field label={t("Agente")}>
                  <Input value={block.agent ?? ""} disabled size="sm" />
                </Field>

                <Field label={t("Tipo")}>
                  <Input value={block.kind} disabled size="sm" />
                </Field>

                <Field label={t("promptBlocks.procedimiento", "Procedimiento")}>
                  <Input
                    size="sm"
                    disabled
                    value={block.procedimiento ?? "base"}
                  />
                </Field>

                <Field label={t("Versión")}>
                  <Input value={`v${block.version ?? ""}`} disabled size="sm" />
                </Field>

<Field label={t("Estado")}>
  <VStack align="flex-start" gap={1}>
    {/* Activo: solo lectura */}
    <Checkbox.Root checked={isActive} disabled>
      <Checkbox.Control />
      <Checkbox.Label>{t("Activo")}</Checkbox.Label>
    </Checkbox.Root>

    {/* Aprobado: editable */}
    <Controller
      name="is_approved"
      control={control}
      render={({ field }) => {
        const checked = !!field.value;
        return (
          <Checkbox.Root
            defaultChecked={checked}
            checked={checked}
            disabled={!canEditApproved}
          >
            <Checkbox.HiddenInput
              checked={checked}
              onChange={(e) => field.onChange(e.target.checked)}
              ref={field.ref}
              name={field.name}
              onBlur={field.onBlur}
            />
            <Checkbox.Control />
            <Checkbox.Label>{t("Aprobado")}</Checkbox.Label>
          </Checkbox.Root>
        );
      }}
    />
  </VStack>
</Field>
              </HStack>

              <Field label={t("Nombre de versión")}>
                <Input
                  size="sm"
                  placeholder={t("v1 inicial, ajuste X...")}
                  readOnly={!canEditFields}
                  {...register("version_name")}
                />
              </Field>

              <Field label={t("Comentario de versión")}>
                <Textarea
                  rows={2}
                  placeholder={t("Describe los cambios...")}
                  readOnly={!canEditFields}
                  {...register("version_comment")}
                />
              </Field>

              <Box flex="1" minH={0}>
                <HStack justify="space-between" w="100%" align="center" mb={1}>
                  <Text fontWeight="medium">
                    {t("Contenido del bloque ({{count}} caracteres)", {
                      count: contentValue.length,
                    })}
                  </Text>
                  <HStack gap={2}>
                    {tokenCount !== null && (
                      <Text fontSize="xs" color="gray.600">
                        {t("Tokens: {{count}}", { count: tokenCount })}
                      </Text>
                    )}
                    <Button
                      size="xs"
                      variant="outline"
                      loading={isCountingTokens}
                      disabled={contentValue.trim().length === 0}
                      onClick={(e) => {
                        e.preventDefault()
                        handleCalculateTokens()
                      }}
                    >
                      {t("Calcular tokens")}
                    </Button>
                  </HStack>
                </HStack>
                <Field
                  invalid={!!errors.content}
                  errorText={errors.content?.message || tokenError || undefined}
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
                      readOnly={!canEditFields}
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
