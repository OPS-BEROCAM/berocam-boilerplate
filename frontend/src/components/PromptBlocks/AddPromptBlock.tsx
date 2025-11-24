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
  {
    id: "orchestrator",
    labelKey: "promptBlocks.agents.orchestrator",
    fallback: "Orquestador",
  },
  {
    id: "knowledge",
    labelKey: "promptBlocks.agents.knowledge",
    fallback: "Conocimiento",
  },
  {
    id: "tools",
    labelKey: "promptBlocks.agents.tools",
    fallback: "Agente de tools",
  },
  {
    id: "summary",
    labelKey: "promptBlocks.agents.summary",
    fallback: "Resumen",
  },
] as const

type KindId = (typeof KIND_IDS)[number]
type KindEnum = PromptBlockCreate["kind"]

const isKindId = (v: unknown): v is KindId =>
  typeof v === "string" && KIND_IDS.includes(v as KindId)

type FormValues = {
  kind: string
  agent: string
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
      version_name: "",
      version_comment: "",
      content: "",
    },
  })

  const mutation = useMutation({
    mutationFn: (payload: PromptBlockCreate) =>
      PromptBlocksService.promptBlocksCreatePromptBlock(payload, true),
    onSuccess: () => {
      showSuccessToast(t("promptBlocks.add.toastCreated"))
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
    const version_name = (data.version_name ?? "").toString().trim()
    const version_comment = (data.version_comment ?? "").toString().trim()

    if (!agent) {
      showErrorToast(
        t(
          "promptBlocks.add.validations.agentRequired",
          "El agente es obligatorio.",
        ),
      )
      return
    }

    const kind = (isKindId(rawKind) ? rawKind : "system_core") as KindEnum

    // --- Comprobación de duplicado kind+agent en la empresa actual ---
    try {
      const existing = await PromptBlocksService.promptBlocksListPromptBlocks(
        undefined, // empresaId → backend lo resuelve
        kind, // kind
        agent, // agent
        null, // locale (no usamos)
        null, // isActive
        null, // isApproved
        200,
        0,
      )

      const alreadyExists = (existing as any[]).some((pb) => {
        const pbKind = (pb as any).kind
        const pbAgent = (pb as any).agent ?? ""
        return pbKind === kind && pbAgent === agent
      })

      if (alreadyExists) {
        showErrorToast(
          t(
            "promptBlocks.add.validations.kindAgentDuplicate",
            "Ya existe un bloque para esta combinación de bloque y agente (kind + agent).",
          ),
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
          onClick={() => setIsOpen(true)}
        >
          {t("promptBlocks.add.buttonNew")}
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
            <DialogTitle>{t("promptBlocks.add.modalTitle")}</DialogTitle>
          </DialogHeader>

          <DialogBody
            flex="1"
            overflow="hidden"
            display="flex"
            flexDirection="column"
          >
            <Text mb={3} fontSize="sm" color="gray.600">
              {t(
                "promptBlocks.add.description",
                "Define el tipo (kind), locale y contenido del bloque. Si se marca como activo, desactivará versiones previas de la misma combinación (empresa, kind, locale).",
              )}
            </Text>

            <VStack gap={4} align="stretch" flex="1" minH={0}>
              {/* KIND → select cerrado, legible */}
              <Field
                required
                invalid={!!errors.kind}
                errorText={errors.kind?.toString()}
                label={t("promptBlocks.add.fields.kind", "Kind")}
              >
                <Box
                  as="select"
                  {...register("kind", {
                    required: t(
                      "promptBlocks.add.validations.kindRequired",
                      "El kind es obligatorio",
                    ),
                    validate: (v) =>
                      isKindId(v) ||
                      t(
                        "promptBlocks.add.validations.kindInvalid",
                        "Debe ser uno de: system_core, style, tactical, service_catalog, tools_catalog, system_extra",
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
                    system_core · Instrucciones base (system)
                  </option>
                  <option value="tools_catalog">
                    tools_catalog · Catálogo de herramientas
                  </option>
                  <option value="knowledge">
                    knowledge · Contexto / RAG
                  </option>
                  <option value="style">style · Tono y estilo</option>
                  <option value="tactical">
                    tactical · Tácticas de orquestación
                  </option>
                </Box>
              </Field>

              {/* AGENTE */}
              <Field
                required
                invalid={!!errors.agent}
                errorText={errors.agent?.toString()}
                label={t("promptBlocks.filters.agent", "Agente")}
              >
                <Box
                  as="select"
                  {...register("agent", {
                    required: t(
                      "promptBlocks.add.validations.agentRequired",
                      "El agente es obligatorio",
                    ),
                    validate: (v) =>
                      (v?.trim()?.length ?? 0) > 0 ||
                      t(
                        "promptBlocks.add.validations.agentEmpty",
                        "El agente no puede estar vacío",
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
                  <option value="">
                    {t(
                      "promptBlocks.add.fields.agentPlaceholder",
                      "Selecciona agente",
                    )}
                  </option>
                  {AGENT_OPTIONS.map((opt) => (
                    <option key={opt.id} value={opt.id}>
                      {t(opt.labelKey, opt.fallback)}
                    </option>
                  ))}
                </Box>
              </Field>

              <Field
                label={t(
                  "promptBlocks.add.fields.versionName",
                  "Nombre de versión",
                )}
                invalid={!!errors.version_name}
                errorText={errors.version_name?.toString()}
              >
                <Input
                  size="sm"
                  placeholder={t(
                    "promptBlocks.add.fields.versionNamePlaceholder",
                    "Ej. \"Baseline\", \"Tono neutro v2\"...",
                  )}
                  {...register("version_name")}
                />
              </Field>

              <Field
                label={t(
                  "promptBlocks.add.fields.versionComment",
                  "Comentario de versión",
                )}
                invalid={!!errors.version_comment}
                errorText={errors.version_comment?.toString()}
              >
                <Textarea
                  rows={2}
                  placeholder={t(
                    "promptBlocks.add.fields.versionCommentPlaceholder",
                    "Describe el cambio respecto a la versión anterior (opcional)",
                  )}
                  {...register("version_comment")}
                />
              </Field>

              <Field
                required
                label={t("promptBlocks.add.fields.contentWithCount", {
                  count: contentLen,
                  defaultValue: `Contenido (${contentLen} caracteres)`,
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
                      required: t(
                        "promptBlocks.add.validations.contentRequired",
                        "El contenido es obligatorio",
                      ),
                      validate: (v) =>
                        (v?.trim()?.length ?? 0) > 0 ||
                        t(
                          "promptBlocks.add.validations.contentEmpty",
                          "El contenido no puede estar vacío",
                        ),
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
                {t(
                  "promptBlocks.versions.status.approved",
                  "Aprobado",
                )}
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
                {t("promptBlocks.add.buttons.cancel")}
              </Button>
            </DialogActionTrigger>
            <Button
              variant="solid"
              type="submit"
              disabled={!isValid || isSubmitting}
              loading={isSubmitting || mutation.isPending}
            >
              {t("promptBlocks.add.buttons.save")}
            </Button>
          </DialogFooter>
        </form>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

export default AddPromptBlock
