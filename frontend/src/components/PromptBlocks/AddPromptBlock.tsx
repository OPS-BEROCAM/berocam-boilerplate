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
  Flex,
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
import { useTranslation } from "react-i18next"

/* Kinds permitidos */
const KIND_IDS = [
  "system_core",
  "tools_catalog",
  "knowledge",
  "style",
  "tactical",
] as const

const AGENT_OPTIONS = [
  { id: "orchestrator", label: "Orquestador" },
  { id: "knowledge", label: "Conocimiento" },
  { id: "tools", label: "Agente de tools" },
  { id: "summary", label: "Resumen" },
] as const

type KindId = (typeof KIND_IDS)[number]
type KindEnum = PromptBlockCreate["kind"]

const isKindId = (v: unknown): v is KindId =>
  typeof v === "string" && KIND_IDS.includes(v as KindId)

type FormValues = {
  kind: string
  agent: string
  pattern: string
  version_name?: string | null
  version_comment?: string | null
  content: string
}

const AddPromptBlock = () => {
  // usamos el namespace $dominio (promptBlocks va por debajo)
  const { t } = useTranslation("promptBlocks")

  const [isOpen, setIsOpen] = useState(false)
  const [isApproved, setIsApproved] = useState(false)

  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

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
      agent: "",
      pattern: "default",
      version_name: "",
      version_comment: "",
      content: "",
    },
  })

  const mutation = useMutation({
    mutationFn: (payload: PromptBlockCreate) =>
      PromptBlocksService.promptBlocksCreatePromptBlock(payload, true),
    onSuccess: () => {
      showSuccessToast(t("Bloque creado correctamente."))
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      reset()
      setIsApproved(false)
      setIsOpen(false)
    },
    onError: (err: ApiError) => {
      handleError(err)
    },
  })

  const onSubmit: SubmitHandler<FormValues> = async (data) => {
    const rawKind = (data.kind ?? "").trim()
    const agent = (data.agent ?? "").trim()
    const pattern = (data.pattern ?? "").trim()
    const version_name = (data.version_name ?? "").toString().trim()
    const version_comment = (data.version_comment ?? "").toString().trim()

    if (!agent) {
      showErrorToast(t("El agente es obligatorio."))
      return
    }

    if (!pattern) {
      showErrorToast(t("pattern.required", "El pattern es obligatorio."))
      return
    }

    const kind = (isKindId(rawKind) ? rawKind : "system_core") as KindEnum

    // --- Comprobación de duplicado kind+agent en la empresa actual ---
    try {
      const existing = await PromptBlocksService.promptBlocksListPromptBlocks(
        undefined, // empresaId → backend lo resuelve
        kind, // kind
        agent, // agent
        pattern, // pattern
        null, // locale (no usamos)
        null, // isActive
        null, // isApproved
        200,
        0,
      )

      const alreadyExists = (existing as any[]).some((pb) => {
        const pbKind = (pb as any).kind
        const pbAgent = (pb as any).agent ?? ""
        const pbPattern = (pb as any).pattern ?? "default"
        return pbKind === kind && pbAgent === agent && pbPattern === pattern
      })

      if (alreadyExists) {
        showErrorToast(
          t(
            "pattern.duplicate",
            "Ya existe un bloque para esta combinación de pattern, bloque y agente (pattern + kind + agent).",
          )
        )
        return
      }
    } catch (e) {
      handleError(e as ApiError)
      return
    }

    const payload: PromptBlockCreate = {
      empresa_id: null, // la empresa la resuelve el backend
      kind,
      agent,
      pattern: pattern || "default",
      locale: null as any, // si el schema lo mantiene, lo dejamos a null
      version_name: version_name || null,
      version_comment: version_comment || null,
      content: data.content,
      is_approved: isApproved,
      // La activación se hace fuera (activar aprobados / versiones)
      is_active: false,
    } as PromptBlockCreate

    mutation.mutate(payload)
  }

  const contentLen = (watch("content") ?? "").length

  return (
    <DialogRoot
      size="full"
      placement="center"
      open={isOpen}
      onOpenChange={({ open }) => setIsOpen(open)}
    >
      <DialogActionTrigger asChild>
        <Button
          alignSelf="flex-start"
          size="sm"
          variant="solid"
          h="32px"
          onClick={() => setIsOpen(true)}
        >
          {t("Nuevo bloque")}
        </Button>
      </DialogActionTrigger>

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
          noValidate
          style={{ display: "flex", flexDirection: "column", height: "100%" }}
        >
          <DialogHeader>
            <DialogTitle>{t("Crear bloque")}</DialogTitle>
          </DialogHeader>

          <DialogBody
            flex="1"
            overflow="hidden"
            display="flex"
            flexDirection="column"
          >

            <VStack gap={4} align="stretch" flex="1" minH={0}>
              <Flex gap={4} wrap="wrap">
                {/* PATTERN */}
                <Field
                  required
                  invalid={!!errors.pattern}
                  errorText={errors.pattern?.toString()}
                  label={t("pattern.label")}
                  style={{ flex: "1 1 260px" }}
                >
                  <Input
                    size="sm"
                    placeholder={t("pattern.placeholder", "Ej. default, multiagent_v1...")}
                    {...register("pattern", {
                      required: t("pattern.required", "El pattern es obligatorio"),
                      validate: (v) =>
                        (v?.trim()?.length ?? 0) > 0 ||
                        t("pattern.empty", "El pattern no puede estar vacío"),
                    })}
                  />
                </Field>

                {/* AGENTE */}
                <Field
                  required
                  invalid={!!errors.agent}
                  errorText={errors.agent?.toString()}
                  label={t("Agente")}
                  style={{ flex: "1 1 260px" }}
                >
                  <Box
                    as="select"
                    {...register("agent", {
                      required: t("El agente es obligatorio."),
                      validate: (v) =>
                        (v?.trim()?.length ?? 0) > 0 ||
                        t("El agente no puede estar vacío"),
                    })}
                    style={{
                      width: "100%",
                      padding: "6px 8px",
                      borderRadius: "4px",
                      border: "1px solid var(--chakra-colors-gray-200)",
                      fontSize: "0.875rem",
                    }}
                  >
                    <option value="">{t("Selecciona agente")}</option>
                    {AGENT_OPTIONS.map((opt) => (
                      <option key={opt.id} value={opt.id}>
                        {t(opt.label)}
                      </option>
                    ))}
                  </Box>
                </Field>

                {/* KIND → select cerrado, legible */}
                <Field
                  required
                  invalid={!!errors.kind}
                  errorText={errors.kind?.toString()}
                  label={t("Tipo")}
                  style={{ flex: "1 1 260px" }}
                >
                  <Box
                    as="select"
                    {...register("kind", {
                      required: t("El bloque es obligatorio"),
                      validate: (v) =>
                        isKindId(v) ||
                        t(
                          "Debe ser uno de: system_core, tools_catalog, knowledge, style, tactical"
                        ),
                    })}
                    style={{
                      width: "100%",
                      padding: "6px 8px",
                      borderRadius: "4px",
                      border: "1px solid var(--chakra-colors-gray-200)",
                      fontSize: "0.875rem",
                    }}
                  >
                    <option value="system_core">
                      {t("system_core · Instrucciones base (system)")}
                    </option>
                    <option value="tools_catalog">
                      {t("tools_catalog · Catálogo de herramientas")}
                    </option>
                    <option value="knowledge">
                      {t("knowledge · Contexto / RAG")}
                    </option>
                    <option value="style">
                      {t("style · Tono y estilo")}
                    </option>
                    <option value="tactical">
                      {t("tactical · Tácticas de orquestación")}
                    </option>
                  </Box>
                </Field>
              </Flex>

              <Field
                label={t("Nombre de versión")}
                invalid={!!errors.version_name}
                errorText={errors.version_name?.toString()}
              >
                <Input
                  size="sm"
                  placeholder={t("Ej. 'Baseline', 'Ajuste enero 2026'...")}
                  {...register("version_name")}
                />
              </Field>

              <Field
                label={t("Comentario de versión")}
                invalid={!!errors.version_comment}
                errorText={errors.version_comment?.toString()}
              >
                <Textarea
                  rows={2}
                  placeholder={t(
                    "Describe el cambio respecto a la versión anterior (opcional)",
                  )}
                  {...register("version_comment")}
                />
              </Field>

              <Field
                required
                label={t("Contenido del bloque ({{count}} caracteres)", {
                  count: contentLen,
                })}
                invalid={!!errors.content}
                errorText={errors.content?.message}
              >
                <Box
                  w="100%"
                  h="100%"
                  maxH="100%"
                  borderWidth="1px"
                  borderRadius="md"
                  overflowY="auto"
                  bg="gray.50"
                  p={2}
                >
                  <Textarea
                    {...register("content", {
                      required: t("El contenido es obligatorio"),
                      validate: (v) =>
                        (v?.trim()?.length ?? 0) > 0 ||
                        t("El contenido no puede estar vacío"),
                    })}
                    w="100%"
                    minH="40vh"
                    resize="none"
                    border="none"
                    bg="transparent"
                    fontFamily="monospace"
                    fontSize="sm"
                    spellCheck={false}
                    placeholder={t(
                      "promptBlocks.add.fields.contentPlaceholder",
                      "Texto del prompt o JSON (tools_catalog)...",
                    )}
                  />
                </Box>
              </Field>

              <Checkbox
                checked={isApproved}
                onCheckedChange={({ checked }) =>
                  setIsApproved(checked === true)
                }
              >
                {t("Marcar como aprobado")}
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
                {t("Cancelar")}
              </Button>
            </DialogActionTrigger>
            <Button
              variant="solid"
              type="submit"
              disabled={!isValid || isSubmitting}
              loading={isSubmitting || mutation.isPending}
            >
              {t("Guardar")}
            </Button>
          </DialogFooter>
        </form>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

export default AddPromptBlock
