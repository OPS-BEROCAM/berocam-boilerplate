// components/PromptBlocks/AddPromptBlock.tsx
import { useEffect, useState } from "react"
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query"
import { type SubmitHandler, useForm } from "react-hook-form"

import {
  Button,
  DialogActionTrigger,
  DialogTitle,
  HStack,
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

/* Kinds permitidos (fallback / otros usos) */
const KIND_IDS = [
  "system_core",
  "tools_catalog",
  "knowledge",
  "style",
  "tactical",
  "rendering",
] as const

type KindId = (typeof KIND_IDS)[number]
type KindEnum = PromptBlockCreate["kind"]

const isKindId = (v: unknown): v is KindId =>
  typeof v === "string" && KIND_IDS.includes(v as KindId)

/* -----------------------------
 *  Hook: config patrones/agentes/bloques
 * ----------------------------- */

type PatternConfigResponse = {
  patrones: string[]
  agentes: string[]
  bloques: string[]
  relaciones: {
    patron_agentes: Record<string, string[]>
    agente_bloques: Record<string, string[]>
  }
}

const usePromptPatternConfig = () =>
  useQuery({
    queryKey: ["promptPatternConfig"],
    queryFn: () =>
      PromptBlocksService.promptBlocksGetPatternConfiguration() as Promise<PatternConfigResponse>,
  })

/* -----------------------------
 *  Form
 * ----------------------------- */

type FormValues = {
  kind: string
  agent: string
  pattern: string
  procedimiento: string
  version_name?: string | null
  version_comment?: string | null
  content: string
}

interface AddPromptBlockProps {
  scope?: "default" | "nestor"
  empresaId?: string | null
}

const AddPromptBlock = ({ scope = "default", empresaId }: AddPromptBlockProps) => {
  // usamos el namespace $dominio (promptBlocks va por debajo)
  const { t } = useTranslation("promptBlocks")

  const [isOpen, setIsOpen] = useState(false)
  const [isApproved, setIsApproved] = useState(false)
  const [tokenCount, setTokenCount] = useState<number | null>(null)
  const [tokenError, setTokenError] = useState<string | null>(null)
  const [isCountingTokens, setIsCountingTokens] = useState(false)

  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors, isValid, isSubmitting },
  } = useForm<FormValues>({
    mode: "onChange",
    criteriaMode: "all",
    defaultValues: {
      kind: "",
      agent: "",
      pattern: "",
      procedimiento: "base",
      version_name: "",
      version_comment: "",
      content: "",
    },
  })

  // Config de patrones / agentes / bloques desde backend
    const {
      data: patternConfig,
      isLoading: isConfigLoading,

    } = usePromptPatternConfig()

  const selectedPattern = watch("pattern")
  const selectedAgent = watch("agent")
  const procedimientoValue = watch("procedimiento")

  const patrones = patternConfig?.patrones ?? []
  const agentesForPattern =
    selectedPattern && patternConfig
      ? patternConfig.relaciones.patron_agentes[selectedPattern] ?? []
      : []

  const bloquesForAgent =
    selectedAgent && patternConfig
      ? patternConfig.relaciones.agente_bloques[selectedAgent] ?? []
      : []

  // kindOptions: si hay relación agente→bloques, usamos eso;
  // si no, caemos al listado clásico KIND_IDS.
  const kindOptions: string[] =
    bloquesForAgent.length > 0 ? bloquesForAgent : [...KIND_IDS]

  const tPattern = (p: string) =>
    t(`pattern.values.${p}`, { defaultValue: p }) ?? p
  const tAgent = (a: string) => t(`agents.${a}`, { defaultValue: a }) ?? a
  const tKind = (k: string) => t(`kind.${k}`, { defaultValue: k }) ?? k
  const tProcedimientoLabel = t("promptBlocks.procedimiento", "Procedimiento")

  // Cuando cambia pattern → reset agent y kind
  useEffect(() => {
    setValue("agent", "")
    setValue("kind", "")
  }, [selectedPattern, setValue])

  // Cuando cambia agent → reset kind
  useEffect(() => {
    setValue("kind", "")
  }, [selectedAgent, setValue])

  // Al abrir el modal, si no hay valor, pre-cargar procedimiento como "base"
  useEffect(() => {
    if (isOpen && !(procedimientoValue ?? "").trim()) {
      setValue("procedimiento", "base")
    }
  }, [isOpen, procedimientoValue, setValue])

  const mutation = useMutation({
    mutationFn: (payload: PromptBlockCreate) => {
      const payloadWithEmpresa =
        scope === "nestor"
          ? payload
          : {
              ...payload,
              empresa_id: payload.empresa_id ?? empresaId ?? null,
            }

      return scope === "nestor"
        ? PromptBlocksService.promptBlocksCreateNestorPromptBlock(payloadWithEmpresa, true)
        : PromptBlocksService.promptBlocksCreatePromptBlock(payloadWithEmpresa, true)
    },
    onSuccess: () => {
      showSuccessToast(t("Bloque creado correctamente."))
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({ queryKey: ["promptBlocksNestor"] })
      reset({
        kind: "",
        agent: "",
        pattern: "",
        procedimiento: "base",
        version_name: "",
        version_comment: "",
        content: "",
      })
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
    const procedimiento = (data.procedimiento ?? "").trim()
    const version_name = (data.version_name ?? "").toString().trim()
    const version_comment = (data.version_comment ?? "").toString().trim()

    if (!pattern) {
      showErrorToast(t("pattern.required", "El pattern es obligatorio."))
      return
    }

    if (!agent) {
      showErrorToast(t("El agente es obligatorio."))
      return
    }

    if (!procedimiento) {
      showErrorToast(tProcedimientoLabel + " " + t("es obligatorio", "es obligatorio."))
      return
    }

    const kindString = rawKind || "system_core"
    const kind = (isKindId(kindString) ? kindString : "system_core") as KindEnum

    // --- Comprobación de duplicado pattern+kind+agent en la empresa actual ---
    try {
      const existing =
        scope === "nestor"
          ? await PromptBlocksService.promptBlocksListNestorPromptBlocks(
              kind, // kind
              agent, // agent
              pattern, // pattern
              procedimiento, // procedimiento
              null, // locale (no usamos)
              null, // content_query
              null, // isActive
              null, // isApproved
              200,
              0,
            )
          : await PromptBlocksService.promptBlocksListPromptBlocks(
              empresaId ?? undefined, // filtra por empresa actual
              kind, // kind
              agent, // agent
              pattern, // pattern
              procedimiento, // procedimiento
              null, // locale (no usamos)
              null, // content_query
              null, // isActive
              null, // isApproved
              200,
              0,
            )

      const alreadyExists = (existing as any[]).some((pb) => {
        const pbKind = (pb as any).kind
        const pbAgent = (pb as any).agent ?? ""
        const pbPattern = (pb as any).pattern ?? "default"
        const pbProc = (pb as any).procedimiento ?? "base"
        return (
          pbKind === kind &&
          pbAgent === agent &&
          pbPattern === pattern &&
          pbProc === (procedimiento || "base")
        )
      })

      if (alreadyExists) {
        showErrorToast(
          t(
            "pattern.duplicate",
            "Ya existe un bloque para esta combinación de pattern, bloque y agente (pattern + kind + agent).",
          ),
        )
        return
      }
    } catch (e) {
      handleError(e as ApiError)
      return
    }

    const payload: PromptBlockCreate = {
      empresa_id: null, // backend resuelve; en modo nestor lo fija la ruta
      kind,
      agent,
      pattern: pattern || "default",
      locale: null as any, // si el schema lo mantiene, lo dejamos a null
      version_name: version_name || null,
      version_comment: version_comment || null,
      content: data.content,
      is_approved: isApproved,
      procedimiento: procedimiento || "base",
      // La activación se hace fuera (activar aprobados / versiones)
      is_active: false,
    } as PromptBlockCreate

    mutation.mutate(payload)
  }

  const contentValue = watch("content") ?? ""
  const contentLen = contentValue.length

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

  // Solo bloqueamos mientras carga; si hay error dejamos seleccionar manualmente
  const isSelectsDisabled = isConfigLoading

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
                  label={t("pattern.label", "Pattern")}
                  style={{ flex: "1 1 260px" }}
                >
                  <Box
                    as="select"
                    disabled={isSelectsDisabled}
                    {...register("pattern", {
                      required: t("pattern.required", "El pattern es obligatorio"),
                      validate: (v) =>
                        (v?.trim()?.length ?? 0) > 0 ||
                        t("pattern.empty", "El pattern no puede estar vacío"),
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
                      {isConfigLoading
                        ? t("Cargando patrones...")
                        : t("Selecciona pattern")}
                    </option>
                    {patrones.map((p) => (
                      <option key={p} value={p}>
                        {tPattern(p)}
                      </option>
                    ))}
                  </Box>
                </Field>

                {/* AGENTE (dependiente de pattern) */}
                <Field
                  required
                  invalid={!!errors.agent}
                  errorText={errors.agent?.toString()}
                  label={t("Agente")}
                  style={{ flex: "1 1 260px" }}
                >
                  <Box
                    as="select"
                    disabled={isSelectsDisabled || !selectedPattern}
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
                    <option value="">
                      {!selectedPattern
                        ? t("Selecciona primero un pattern")
                        : t("Selecciona agente")}
                    </option>
                    {agentesForPattern.map((a) => (
                      <option key={a} value={a}>
                        {tAgent(a)}
                      </option>
                    ))}
                  </Box>
                </Field>

                {/* KIND / BLOQUE (dependiente de agente; fallback KIND_IDS) */}
                <Field
                  required
                  invalid={!!errors.kind}
                  errorText={errors.kind?.toString()}
                  label={t("Tipo de bloque")}
                  style={{ flex: "1 1 260px" }}
                >
                  <Box
                    as="select"
                    disabled={isSelectsDisabled || !selectedAgent}
                    {...register("kind", {
                      required: t("El bloque es obligatorio"),
                      validate: (v) =>
                        isKindId(v) ||
                        t(
                          "Debe ser uno de: system_core, tools_catalog, knowledge, style, tactical",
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
                      {!selectedAgent
                        ? t("Selecciona primero un agente")
                        : t("Selecciona tipo de bloque")}
                    </option>
                    {kindOptions.map((k) => (
                      <option key={k} value={k}>
                        {tKind(k)}
                      </option>
                    ))}
                  </Box>
                </Field>

                {/* PROCEDIMIENTO (campo libre) */}
                <Field
                  required
                  invalid={!!errors.procedimiento}
                  errorText={errors.procedimiento?.toString()}
                  label={t("promptBlocks.procedimiento", "Procedimiento")}
                  style={{ flex: "1 1 260px" }}
                >
                  <Input
                    size="sm"
                    placeholder={t(
                      "promptBlocks.procedimientoPlaceholder",
                      "Procedimiento...",
                    )}
                    {...register("procedimiento", {
                      required: t(
                        "promptBlocks.procedimiento",
                        "Procedimiento",
                      ),
                      validate: (v) =>
                        (v?.trim()?.length ?? 0) > 0 ||
                        t(
                          "promptBlocks.procedimiento",
                          "Procedimiento",
                        ),
                    })}
                  />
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

              <HStack justify="space-between" w="100%" align="center" mb={1}>
                <Text fontWeight="medium">
                  {t("Contenido del bloque ({{count}} caracteres)", {
                    count: contentLen,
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
                required
                invalid={!!errors.content}
                errorText={errors.content?.message || tokenError || undefined}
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
