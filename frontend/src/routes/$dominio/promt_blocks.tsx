// routes/$dominio/prompt_blocks.tsx
import {
  Box,
  Button,
  Container,
  EmptyState,
  Flex,
  HStack,
  Table,
  Text,
  VStack,
} from "@chakra-ui/react"
import { useMemo, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createRoute } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { PromptBlocksService, type PromptBlockOut } from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import { DominioLayoutRoute } from "./_layout"
import PendingItems from "@/components/Pending/PendingItems"
import AddPromptBlock from "@/components/PromptBlocks/AddPromptBlock"
import EditPromptBlock from "@/components/PromptBlocks/EditPromptBlock"
import PromptBlockVersions from "@/components/PromptBlocks/PromptBlockVersions"
import DeletePromptBlock from "@/components/PromptBlocks/DeletePromptBlock"
import { Checkbox } from "@/components/ui/checkbox"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { usePromptPatternConfig } from "@/hooks/usePromptPatternConfig"
import useAuth from "@/hooks/useAuth"

export const DominioPromptBlocksRoute = createRoute({
  path: "/prompt_blocks",
  component: PromptBlocksPage,
  getParentRoute: () => DominioLayoutRoute,
})

const normStr = (v?: string) => {
  const s = (v ?? "").trim()
  return s.length ? s : undefined
}

type PBFilters = {
  kind?: string
  agent?: string
  pattern?: string
  procedimiento?: string
  contentQuery?: string
  onlyApproved?: boolean
  onlyActive?: boolean
}

interface PromptBlocksPageProps {
  scope?: "default" | "nestor"
  empresaId?: string | null
}

type SortColumn = "pattern" | "agent" | "kind" | "procedimiento" | "updated_at"
type SortDirection = "asc" | "desc"
const SORT_ORDER: SortColumn[] = [
  "pattern",
  "agent",
  "kind",
  "procedimiento",
  "updated_at",
]

function PromptBlocksPage({ scope = "default", empresaId }: PromptBlocksPageProps) {
  const { t } = useTranslation("$dominio")
  const { hasRole, user } = useAuth()
  const isPlatformAdmin =
    hasRole("platform_admin") || user?.role_name === "platform_admin"
  const canUseNestor = scope !== "nestor" || isPlatformAdmin

  const tKind = (k?: string | null) =>
    k ? t(`promptBlocks.kind.${k}`, { defaultValue: k }) ?? k : t("N/A")
  const tAgent = (a?: string | null) =>
    a ? t(`promptBlocks.agents.${a}`, { defaultValue: a }) ?? a : "—"
  const tPattern = (p?: string | null) =>
    p ? t(`promptBlocks.pattern.values.${p}`, { defaultValue: p }) ?? p : "—"

  const [filters, setFilters] = useState<PBFilters>({
    kind: "",
    agent: "",
    pattern: "",
    procedimiento: "",
    contentQuery: "",
    onlyApproved: false,
    onlyActive: true,
  })

  const [sortConfig, setSortConfig] = useState<
    { column: SortColumn; direction: SortDirection }[]
  >([
    { column: "pattern", direction: "asc" },
    { column: "agent", direction: "asc" },
    { column: "kind", direction: "asc" },
    { column: "procedimiento", direction: "asc" },
    { column: "updated_at", direction: "desc" },
  ])

  const kindFilter = normStr(filters.kind)
  const agentFilter = normStr(filters.agent)
  const patternFilter = normStr(filters.pattern)
  const procedimientoFilter = normStr(filters.procedimiento)
  const contentFilter = normStr(filters.contentQuery)
  // Usa null para no forzar el default "default" del backend
  const kindParam = kindFilter || null
  const agentParam = agentFilter || null
  const patternParam = patternFilter || null
  const procedimientoParam = procedimientoFilter || null
  const contentParam = contentFilter || null
  // Para empresa settings podemos forzar empresaId; en nestor ignoramos
  const empresaIdForScope = scope === "nestor" ? null : empresaId ?? undefined
  const isApprovedFilter = filters.onlyApproved ? true : undefined
  const isActiveFilter = filters.onlyActive ? true : undefined

  // Config enum patrón-agente-bloque
  const {
    data: patternConfig,
    isLoading: isConfigLoading,
    isError: isConfigError,
  } = usePromptPatternConfig()

  const selectedPattern = filters.pattern ?? ""
  const selectedAgent = filters.agent ?? ""

  const patrones = patternConfig?.patrones ?? []

  const allAgentsKnown = patternConfig?.agentes ?? []
  const allKindsKnown = patternConfig?.bloques ?? []

  // Opciones de agente según patrón (cascada, con fallback si no hay config)
  const agentesForPattern: string[] = (() => {
    if (!patternConfig || isConfigError) return allAgentsKnown
    if (!selectedPattern) return allAgentsKnown // "Todos" → todos los agentes

    const rel = patternConfig.relaciones.patron_agentes[selectedPattern]
    if (rel && rel.length > 0) return rel

    return allAgentsKnown
  })()

  // Opciones de kind según agente (cascada, con fallback)
  const kindsForAgent: string[] = (() => {
    if (!patternConfig || isConfigError) return allKindsKnown

    // Si hay agente seleccionado → kinds de ese agente
    if (selectedAgent) {
      const rel = patternConfig.relaciones.agente_bloques[selectedAgent]
      if (rel && rel.length > 0) return rel
      return allKindsKnown
    }

    // Agent = "Todos": usar todos los agentes permitidos por el patrón (si hay patrón)
    if (selectedPattern) {
      const agentesPermitidos =
        patternConfig.relaciones.patron_agentes[selectedPattern] ?? allAgentsKnown
      const kindsSet = new Set<string>()
      agentesPermitidos.forEach((ag) => {
        const rel = patternConfig.relaciones.agente_bloques[ag]
        if (rel && rel.length > 0) rel.forEach((k) => kindsSet.add(k))
      })
      return kindsSet.size > 0 ? Array.from(kindsSet) : allKindsKnown
    }

    return allKindsKnown
  })()

  // 👇 Solo bloqueamos mientras carga; si hay error, dejamos usar todo
  const isPatternDisabled = isConfigLoading
  const isAgentDisabled = isConfigLoading
  const isKindDisabled = isConfigLoading

  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const {
    data,
    isLoading,
    isPlaceholderData,
  } = useQuery<PromptBlockOut[]>({
    queryKey: [
      scope === "nestor" ? "promptBlocksNestor" : "promptBlocks",
      {
        kind: kindFilter ?? "",
        agent: agentFilter ?? "",
        pattern: patternFilter ?? "",
        procedimiento: procedimientoFilter ?? "",
        content: contentFilter ?? "",
        onlyApproved: !!filters.onlyApproved,
        onlyActive: !!filters.onlyActive,
        empresaId: empresaIdForScope ?? "auto",
      },
    ],
    enabled: canUseNestor,
    queryFn: async () => {
      if (scope === "nestor") {
        return PromptBlocksService.promptBlocksListNestorPromptBlocks(
          kindParam,
          agentParam,
          patternParam,
          procedimientoParam,
          null, // locale
          contentParam,
          isActiveFilter ?? null,
          isApprovedFilter ?? null,
          200,
          0,
        )
      }

      return PromptBlocksService.promptBlocksListPromptBlocks(
        empresaIdForScope ?? undefined,
        kindParam,
        agentParam,
        patternParam, // null = no filtro por pattern
        procedimientoParam,
        null, // locale
        contentParam,
        isActiveFilter ?? null,
        isApprovedFilter ?? null,
        200,
        0,
      )
    },
  })

  const items = data ?? []
  const sortedItems = useMemo(() => {
    const list = items.slice()
    const val = (pb: PromptBlockOut, col: SortColumn) => {
      if (col === "pattern") return (pb.pattern ?? "").toString()
      if (col === "agent") return (pb.agent ?? "").toString()
      if (col === "kind") return (pb.kind ?? "").toString()
      if (col === "procedimiento") return (pb.procedimiento ?? "").toString()
      return new Date(pb.updated_at).getTime()
    }
    list.sort((a, b) => {
      for (const cfg of sortConfig) {
        const dir = cfg.direction === "asc" ? 1 : -1
        const va = val(a, cfg.column)
        const vb = val(b, cfg.column)
        const cmp =
          typeof va === "number" && typeof vb === "number"
            ? va - vb
            : va.toString().localeCompare(vb.toString())
        if (cmp !== 0) return cmp * dir
      }
      return 0
    })
    return list
  }, [items, sortConfig])

  const handleSortClick = (column: SortColumn) => {
    setSortConfig((prev) => {
      const map = new Map<SortColumn, SortDirection>(
        prev.map((c) => [c.column, c.direction]),
      )
      const currentDir = map.get(column) ?? "asc"
      const newDir = currentDir === "asc" ? "desc" : "asc"

      // Columna clicada primero; las demás siguen el orden visual left→right
      const ordered: { column: SortColumn; direction: SortDirection }[] = [
        { column, direction: newDir },
      ]
      SORT_ORDER.filter((c) => c !== column).forEach((c) => {
        ordered.push({
          column: c,
          direction: map.get(c) ?? "asc",
        })
      })
      return ordered
    })
  }

  const sortArrow = (column: SortColumn) => {
    const cfg = sortConfig.find((c) => c.column === column)
    if (!cfg) return ""
    return cfg.direction === "asc" ? " ▵" : " ▿"
  }

  const {
    data: pending = [],
    isLoading: isLoadingPending,
  } = useQuery<PromptBlockOut[]>({
    queryKey: [
      scope === "nestor" ? "promptBlocksNestor" : "promptBlocks",
      "pendingApproved",
      empresaIdForScope ?? "auto",
    ],
    enabled: canUseNestor,
    queryFn: async () => {
      // Activación debe ignorar los filtros: traemos todas las aprobadas y no activas
      if (scope === "nestor") {
        return PromptBlocksService.promptBlocksListNestorPromptBlocks(
          null, // kind
          null, // agent
          null, // pattern
          null, // procedimiento
          null, // locale
          null, // content_query
          false, // is_active
          true, // is_approved
          200,
          0,
        )
      }

      return PromptBlocksService.promptBlocksListPromptBlocks(
        empresaIdForScope ?? undefined,
        null, // kind
        null, // agent
        null, // pattern
        null, // procedimiento
        null, // locale
        null, // content_query
        false, // is_active
        true, // is_approved
        200,
        0,
      )
    },
  })

  const activateApprovedMutation = useMutation({
    mutationFn: async () => {
      if (!canUseNestor) return []
      if (scope === "nestor") {
        return PromptBlocksService.promptBlocksActivateApprovedPromptVersionsNestor(
          null, // agent (ignora filtros)
          null, // pattern
          null, // procedimiento
          null,
        )
      }

      return PromptBlocksService.promptBlocksActivateApprovedPromptVersions(
        empresaIdForScope ?? undefined,
        null, // agent
        null, // pattern
        null, // procedimiento
        null,
      )
    },
    onSuccess: () => {
      showSuccessToast(t("Versiones aprobadas activadas correctamente."))
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({ queryKey: ["promptBlocksNestor"] })
      queryClient.invalidateQueries({
        queryKey: ["promptBlocks", "pendingApproved"],
      })
      queryClient.invalidateQueries({
        queryKey: ["promptBlocksNestor", "pendingApproved"],
      })
    },
    onError: (err: ApiError) => handleError(err),
  })

  const hasApprovedPendingActivation = (pending?.length ?? 0) > 0

  const handleActivateApproved = () => {
    activateApprovedMutation.mutate()
  }

  const buttonActivateDisabled =
    isLoadingPending ||
    !hasApprovedPendingActivation ||
    activateApprovedMutation.isPending

  if (!canUseNestor) {
    return (
      <Box p={6}>
        <Text fontWeight="semibold">
          {t(
            "promptBlocks.accessDenied",
            "No tienes permisos para ver los prompts base.",
          )}
        </Text>
      </Box>
    )
  }

  return (
    <Box
      h="100dvh"
      display="flex"
      flexDirection="column"
      overflow="hidden"
    >
      <Container
        maxW="full"
        px={{ base: 3, md: 6 }}
        flex="1"
        minH={0}
        overflow="hidden"
        display="flex"
        flexDirection="column"
      >
        <Flex direction="column" gap={3} flex="1" minH={0}>
          {/* Filtros */}
          <Box borderWidth="1px" borderRadius="md" p={3} bg="white">
            <Flex
              gap={3}
              direction={{ base: "column", md: "row" }}
              align={{ base: "stretch", md: "flex-end" }}
              wrap="wrap"
            >
              {/* PATTERN (select) */}
              <Box minW={{ base: "100%", md: "220px" }}>
                <Text
                  mb={1}
                  fontSize="sm"
                  fontWeight="semibold"
                  color="gray.700"
                >
                  {t("promptBlocks.pattern.label", "Patrón")}
                </Text>
                <select
                  value={filters.pattern ?? ""}
                  disabled={isPatternDisabled}
                  onChange={(e) =>
                    setFilters((prev) => ({
                      ...prev,
                      pattern: e.target.value,
                      agent: "",
                      kind: "",
                    }))
                  }
                  style={{
                    width: "100%",
                    padding: "6px 8px",
                    borderRadius: "4px",
                    border: "1px solid var(--chakra-colors-gray-200)",
                    fontSize: "0.875rem",
                  }}
                >
                  <option value="">{t("Todos")}</option>
                  {patrones.map((p) => (
                    <option key={p} value={p}>
                      {tPattern(p)}
                    </option>
                  ))}
                </select>
              </Box>

              {/* AGENTE (cascada sobre pattern, con fallback) */}
              <Box minW={{ base: "100%", md: "220px" }}>
                <Text
                  mb={1}
                  fontSize="sm"
                  fontWeight="semibold"
                  color="gray.700"
                >
                  {t("Agente")}
                </Text>
                <select
                  value={filters.agent ?? ""}
                  disabled={isAgentDisabled}
                  onChange={(e) =>
                    setFilters((prev) => ({
                      ...prev,
                      agent: e.target.value,
                      kind: "",
                    }))
                  }
                  style={{
                    width: "100%",
                    padding: "6px 8px",
                    borderRadius: "4px",
                    border: "1px solid var(--chakra-colors-gray-200)",
                    fontSize: "0.875rem",
                  }}
                >
                  <option value="">{t("Todos")}</option>
                  {agentesForPattern.map((a) => (
                    <option key={a} value={a}>
                      {tAgent(a)}
                    </option>
                  ))}
                </select>
              </Box>

              {/* KIND / TIPO (cascada sobre agente, con fallback) */}
              <Box minW={{ base: "100%", md: "220px" }}>
                <Text
                  mb={1}
                  fontSize="sm"
                  fontWeight="semibold"
                  color="gray.700"
                >
                  {t("Tipo")}
                </Text>
                <select
                  value={filters.kind ?? ""}
                  disabled={isKindDisabled}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, kind: e.target.value }))
                  }
                  style={{
                    width: "100%",
                    padding: "6px 8px",
                    borderRadius: "4px",
                    border: "1px solid var(--chakra-colors-gray-200)",
                    fontSize: "0.875rem",
                  }}
                >
                  <option value="">{t("Todos")}</option>
                  {kindsForAgent.map((value) => (
                    <option key={value} value={value}>
                      {tKind(value)}
                    </option>
                  ))}
                </select>
              </Box>

              {/* PROCEDIMIENTO */}
              <Box minW={{ base: "100%", md: "220px" }}>
                <Text
                  mb={1}
                  fontSize="sm"
                  fontWeight="semibold"
                  color="gray.700"
                >
                  {t("promptBlocks.procedimiento", "Procedimiento")}
                </Text>
                <input
                  value={filters.procedimiento ?? ""}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, procedimiento: e.target.value }))
                  }
                  placeholder={t("promptBlocks.procedimientoPlaceholder", "Procedimiento…")}
                  style={{
                    width: "100%",
                    padding: "6px 8px",
                    borderRadius: "4px",
                    border: "1px solid var(--chakra-colors-gray-200)",
                    fontSize: "0.875rem",
                  }}
                />
              </Box>

              {/* CONTENIDO */}
              <Box minW={{ base: "100%", md: "280px" }}>
                <Text
                  mb={1}
                  fontSize="sm"
                  fontWeight="semibold"
                  color="gray.700"
                >
                  {t("promptBlocks.filters.content", "Contenido")}
                </Text>
                <input
                  value={filters.contentQuery ?? ""}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, contentQuery: e.target.value }))
                  }
                  placeholder={t(
                    "promptBlocks.filters.contentPlaceholder",
                    "Buscar en contenido…",
                  )}
                  style={{
                    width: "100%",
                    padding: "6px 8px",
                    borderRadius: "4px",
                    border: "1px solid var(--chakra-colors-gray-200)",
                    fontSize: "0.875rem",
                  }}
                />
              </Box>

              <HStack>
                <Checkbox
                  checked={!!filters.onlyApproved}
                  onCheckedChange={({ checked }) =>
                    setFilters((prev) => ({
                      ...prev,
                      onlyApproved: checked === true,
                    }))
                  }
                >
                  {t("Solo aprobados")}
                </Checkbox>
              </HStack>

              <HStack>
                <Checkbox
                  checked={!!filters.onlyActive}
                  onCheckedChange={({ checked }) =>
                    setFilters((prev) => ({
                      ...prev,
                      onlyActive: checked === true,
                    }))
                  }
                >
                  {t("Solo activos")}
                </Checkbox>
              </HStack>

              <Box flex="1" />

              <HStack gap={2}>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    setFilters({
                      kind: "",
                      agent: "",
                      pattern: "",
                      procedimiento: "",
                      contentQuery: "",
                      onlyApproved: false,
                      onlyActive: true,
                    })
                  }
                >
                  {t("Limpiar")}
                </Button>
              </HStack>
            </Flex>
          </Box>

          {/* Botones superiores */}
          <Flex justify="flex-end" gap={2}>
            <Button
              size="sm"
              variant="solid"
              colorPalette="blue"
              h="32px"
              disabled={buttonActivateDisabled}
              loading={activateApprovedMutation.isPending}
              onClick={handleActivateApproved}
            >
              {t("Activar todo lo aprobado")}
            </Button>
            <Box h="32px" display="flex" alignItems="stretch">
              <AddPromptBlock scope={scope} empresaId={empresaIdForScope ?? undefined} />
            </Box>
          </Flex>

          {/* Tabla */}
          <Box
            flex="1"
            minH={0}
            overflowY="auto"
            overflowX={{ base: "auto", md: "auto", lg: "hidden" }}
            borderWidth="1px"
            borderRadius="md"
            bg="white"
          >
            {isLoading ? (
              <PendingItems />
            ) : items.length === 0 ? (
              <EmptyState.Root>
                <EmptyState.Content>
                  <VStack textAlign="center">
                    <EmptyState.Title>
                      {t("Sin bloques configurados")}
                    </EmptyState.Title>
                    <EmptyState.Description>
                      {t(
                        "Crea un nuevo bloque para empezar a personalizar los prompts.",
                      )}
                    </EmptyState.Description>
                  </VStack>
                </EmptyState.Content>
              </EmptyState.Root>
            ) : (
              <Box minW={{ base: "900px", md: "100%" }}>
                <Table.Root
                  size={{ base: "sm", md: "md" }}
                  w="100%"
                  tableLayout="auto"
                >
                  <Table.Header position="sticky" top={0} zIndex={1} bg="white">
                    <Table.Row>
                  <Table.ColumnHeader
                    cursor="pointer"
                    onClick={() => handleSortClick("pattern")}
                  >
                    {t("promptBlocks.pattern.short", "Patrón")}
                    {sortArrow("pattern")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader
                    cursor="pointer"
                    onClick={() => handleSortClick("agent")}
                  >
                    {t("Agente")}
                    {sortArrow("agent")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader
                    cursor="pointer"
                    onClick={() => handleSortClick("kind")}
                  >
                    {t("Tipo")}
                    {sortArrow("kind")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader
                    cursor="pointer"
                    onClick={() => handleSortClick("procedimiento")}
                  >
                    {t("promptBlocks.procedimiento", "Procedimiento")}
                    {sortArrow("procedimiento")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader>{t("Versión")}</Table.ColumnHeader>
                      <Table.ColumnHeader>
                        {t("Nombre versión")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader>{t("Aprobado")}</Table.ColumnHeader>
                      <Table.ColumnHeader>{t("Activo")}</Table.ColumnHeader>
                      <Table.ColumnHeader>
                        <Box
                          as="button"
                          onClick={() => handleSortClick("updated_at")}
                          style={{ fontWeight: "inherit" }}
                        >
                          {t("Actualizado")}
                          {sortArrow("updated_at")}
                        </Box>
                      </Table.ColumnHeader>
                      <Table.ColumnHeader>{t("Acciones")}</Table.ColumnHeader>
                    </Table.Row>
                  </Table.Header>

                  <Table.Body>
                    {sortedItems.map((item) => (
                      <Table.Row
                        key={item.id}
                        opacity={isPlaceholderData ? 0.5 : 1}
                      >
                        <Table.Cell>
                          <Text>{tPattern(item.pattern)}</Text>
                        </Table.Cell>
                        <Table.Cell>{tAgent(item.agent)}</Table.Cell>
                        <Table.Cell>{tKind(item.kind)}</Table.Cell>
                        <Table.Cell>{item.procedimiento ?? "—"}</Table.Cell>
                        <Table.Cell>{item.version ?? "—"}</Table.Cell>
                        <Table.Cell>{item.version_name ?? "—"}</Table.Cell>
                        <Table.Cell>
                          {item.is_approved ? (
                            <Text color="blue.600" fontWeight="medium">
                              {t("Sí")}
                            </Text>
                          ) : (
                            <Text color="gray.500">{t("No")}</Text>
                          )}
                        </Table.Cell>
                        <Table.Cell>
                          {item.is_active ? (
                            <Text color="green.600" fontWeight="medium">
                              {t("Sí")}
                            </Text>
                          ) : (
                            <Text color="gray.500">{t("No")}</Text>
                          )}
                        </Table.Cell>
                        <Table.Cell>
                          {new Date(item.updated_at).toLocaleString()}
                        </Table.Cell>
                        <Table.Cell>
                          <HStack gap={2}>
                            <EditPromptBlock block={item} />
                            <PromptBlockVersions block={item} />
                            <DeletePromptBlock block={item} />
                          </HStack>
                        </Table.Cell>
                      </Table.Row>
                    ))}
                  </Table.Body>
                </Table.Root>
              </Box>
            )}
          </Box>
        </Flex>
      </Container>
    </Box>
  )
}

export default PromptBlocksPage
