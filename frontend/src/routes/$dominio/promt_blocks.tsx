// routes/$dominio/prompt_blocks.tsx
import {
  Box,
  Button,
  Container,
  EmptyState,
  Flex,
  Heading,
  HStack,
  Table,
  Text,
  VStack,
} from "@chakra-ui/react"
import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createRoute } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import {
  PromptBlocksService,
  type PromptBlockOut,
} from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import { DominioLayoutRoute } from "./_layout"
import PendingItems from "@/components/Pending/PendingItems"
import AddPromptBlock from "@/components/PromptBlocks/AddPromptBlock"
import EditPromptBlock from "@/components/PromptBlocks/EditPromptBlock"
import PromptBlockVersions from "@/components/PromptBlocks/PromptBlockVersions"
import { Checkbox } from "@/components/ui/checkbox"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

export const DominioPromptBlocksRoute = createRoute({
  path: "/prompt_blocks",
  component: PromptBlocksPage,
  getParentRoute: () => DominioLayoutRoute,
})

/* Kinds conocidos → usamos traducciones promptBlocks.kind.* */
const KIND_LABELS: Record<string, string> = {
  system_core: "System Core",
  style: "Style",
  tactical: "Tactical",
  service_catalog: "Service Catalog",
  tools_catalog: "Tools Catalog",
  system_extra: "System Extra",
}

/* Agentes → etiquetas legibles (alineado con AddPromptBlock) */
const AGENT_LABELS: Record<string, string> = {
  orchestrator: "Orquestador",
  knowledge: "Conocimiento",
  tools: "Tools / Acciones",
  summary: "Resumen",
}

const normStr = (v?: string) => {
  const s = (v ?? "").trim()
  return s.length ? s : undefined
}

type PBFilters = {
  kind?: string
  agent?: string
  onlyApproved?: boolean
  onlyActive?: boolean
}

function PromptBlocksPage() {
  const { t } = useTranslation("$dominio")

  const [filters, setFilters] = useState<PBFilters>({
    kind: "",
    agent: "",
    onlyApproved: false,
    onlyActive: true,
  })

  const kindFilter = normStr(filters.kind)
  const agentFilter = normStr(filters.agent)
  const isApprovedFilter = filters.onlyApproved ? true : undefined
  const isActiveFilter = filters.onlyActive ? true : undefined

  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  // Helpers de traducción para kind/agent
  const tKind = (k?: string | null) => {
    if (!k) return t("promptBlocks.table.na")
    const key = `promptBlocks.kind.${k}`
    const translated = t(key)
    // si no existe la clave, usamos el label por defecto o el propio código
    if (translated === key) return KIND_LABELS[k] ?? k
    return translated
  }

  const tAgent = (a?: string | null) => {
    if (!a) return "—"
    const key = `promptBlocks.agents.${a}`
    const translated = t(key)
    if (translated === key) return AGENT_LABELS[a] ?? a
    return translated
  }

  // -------- Query principal de bloques --------
  const {
    data,
    isLoading,
    isPlaceholderData,
  } = useQuery<PromptBlockOut[]>({
    queryKey: [
      "promptBlocks",
      {
        kind: kindFilter ?? "",
        agent: agentFilter ?? "",
        onlyApproved: !!filters.onlyApproved,
        onlyActive: !!filters.onlyActive,
      },
    ],
    queryFn: async () => {
      return PromptBlocksService.promptBlocksListPromptBlocks(
        undefined, // empresaId -> backend lo deduce
        kindFilter ?? null, // kind
        agentFilter ?? null, // agent
        null, // locale
        isActiveFilter ?? null, // isActive
        isApprovedFilter ?? null, // isApproved
        200,
        0,
      )
    },
  })

  const items = data ?? []

  // -------- Query secundaria: aprobados pendientes de activar (empresa + agente opcional) --------
  const {
    data: pending = [],
    isLoading: isLoadingPending,
  } = useQuery<PromptBlockOut[]>({
    queryKey: [
      "promptBlocks",
      "pendingApproved",
      agentFilter ?? "",
      kindFilter ?? "",
    ],
    enabled: true, // siempre comprobamos pendientes a nivel empresa (+ agente si hay)
    queryFn: async () => {
      return PromptBlocksService.promptBlocksListPromptBlocks(
        undefined, // empresaId
        kindFilter ?? null, // kind
        agentFilter ?? null, // agent
        null, // locale
        false, // isActive = false (inactivos)
        true, // isApproved = true (aprobados)
        200,
        0,
      )
    },
  })

  // Hay aprobados inactivos en la empresa (y opcionalmente para ese agente/kind)
  const hasApprovedPendingActivation = (pending?.length ?? 0) > 0

  // -------- Mutación: activar todo lo aprobado para la empresa (+ agente opcional) --------
  const activateApprovedMutation = useMutation({
    mutationFn: async () => {
      // hack controlado: el primer parámetro es string, pero queremos
      // que en runtime vaya undefined para que no envíe empresa_id
      const empresaIdForApi = undefined as unknown as string

      return PromptBlocksService.promptBlocksActivateApprovedPromptVersions(
        empresaIdForApi,
        agentFilter ?? null,
        null,
      )
    },
    onSuccess: () => {
      showSuccessToast(
        t(
          "promptBlocks.toasts.activateApproved",
          "Versiones aprobadas activadas correctamente.",
        ),
      )
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({
        queryKey: ["promptBlocks", "pendingApproved"],
      })
    },
    onError: (err: ApiError) => handleError(err),
  })

  const handleActivateApproved = () => {
    activateApprovedMutation.mutate()
  }

  const buttonActivateDisabled =
    isLoadingPending ||
    !hasApprovedPendingActivation ||
    activateApprovedMutation.isPending

  return (
    <Container
      maxW="full"
      px={{ base: 3, md: 6 }}
      h="100dvh"
      overflow="hidden" // solo scrollea el listado
    >
      <Flex direction="column" gap={3} h="full" minH={0}>
        <Heading size="lg" pt={2}>
          {t("promptBlocks.title")}
        </Heading>

        {/* Filtros */}
        <Box borderWidth="1px" borderRadius="md" p={3} bg="white">
          <Flex
            gap={3}
            direction={{ base: "column", md: "row" }}
            align={{ base: "stretch", md: "flex-end" }}
            wrap="wrap"
          >
            {/* Filtro Kind */}
            <Box minW={{ base: "100%", md: "220px" }}>
              <Text mb={1} fontSize="sm" color="gray.600">
                {t("promptBlocks.filters.kind")}
              </Text>
              <select
                value={filters.kind ?? ""}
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
                <option value="">{t("promptBlocks.filters.all")}</option>
                {Object.keys(KIND_LABELS).map((value) => (
                  <option key={value} value={value}>
                    {t(
                      `promptBlocks.kind.${value}`,
                      KIND_LABELS[value as keyof typeof KIND_LABELS],
                    )}
                  </option>
                ))}
              </select>
            </Box>

            {/* Filtro Agente */}
            <Box minW={{ base: "100%", md: "220px" }}>
              <Text mb={1} fontSize="sm" color="gray.600">
                {t("promptBlocks.filters.agent", "Agente")}
              </Text>
              <select
                value={filters.agent ?? ""}
                onChange={(e) =>
                  setFilters((prev) => ({ ...prev, agent: e.target.value }))
                }
                style={{
                  width: "100%",
                  padding: "6px 8px",
                  borderRadius: "4px",
                  border: "1px solid var(--chakra-colors-gray-200)",
                  fontSize: "0.875rem",
                }}
              >
                <option value="">{t("promptBlocks.filters.all")}</option>
                {Object.keys(AGENT_LABELS).map((value) => (
                  <option key={value} value={value}>
                    {tAgent(value)}
                  </option>
                ))}
              </select>
            </Box>

            {/* Solo aprobados */}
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
                {t("promptBlocks.filters.onlyApproved", "Solo aprobados")}
              </Checkbox>
            </HStack>

            {/* Solo activos */}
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
                {t("promptBlocks.filters.onlyActive")}
              </Checkbox>
            </HStack>

            <Box flex="1" />

            {/* Botones a la derecha */}
            <HStack gap={2}>
              <Button
                size="sm"
                variant="solid"
                colorPalette="blue"
                disabled={buttonActivateDisabled}
                loading={activateApprovedMutation.isPending}
                onClick={handleActivateApproved}
              >
                {t(
                  "promptBlocks.buttons.activateApproved",
                  "Activar todo lo aprobado",
                )}
              </Button>

              <Button
                size="sm"
                variant="ghost"
                onClick={() =>
                  setFilters({
                    kind: "",
                    agent: "",
                    onlyApproved: false,
                    onlyActive: true,
                  })
                }
              >
                {t("promptBlocks.filters.clear")}
              </Button>
            </HStack>
          </Flex>
        </Box>

        {/* Botón de alta */}
        <AddPromptBlock />

        {/* Tabla: único sitio con scroll vertical */}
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
                    {t("promptBlocks.empty.title")}
                  </EmptyState.Title>
                  <EmptyState.Description>
                    {t("promptBlocks.empty.description")}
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
                    <Table.ColumnHeader>
                      {t("promptBlocks.table.headers.kind")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t(
                        "promptBlocks.table.headers.agent",
                        "Agente",
                      )}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("promptBlocks.table.headers.version")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("promptBlocks.table.headers.versionName")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t(
                        "promptBlocks.table.headers.approved",
                        "Aprobado",
                      )}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("promptBlocks.table.headers.active")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("promptBlocks.table.headers.updatedAt")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("promptBlocks.table.headers.actions")}
                    </Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>

                <Table.Body>
                  {items.map((item) => (
                    <Table.Row
                      key={item.id}
                      opacity={isPlaceholderData ? 0.5 : 1}
                    >
                      <Table.Cell>{tKind(item.kind)}</Table.Cell>
                      <Table.Cell>{tAgent(item.agent)}</Table.Cell>
                      <Table.Cell>
                        {item.version ?? t("promptBlocks.table.na")}
                      </Table.Cell>
                      <Table.Cell>
                        {item.version_name ?? t("promptBlocks.table.na")}
                      </Table.Cell>
                      <Table.Cell>
                        {item.is_approved ? (
                          <Text color="blue.600" fontWeight="medium">
                            {t("promptBlocks.yes", "Sí")}
                          </Text>
                        ) : (
                          <Text color="gray.500">
                            {t("promptBlocks.no", "No")}
                          </Text>
                        )}
                      </Table.Cell>
                      <Table.Cell>
                        {item.is_active ? (
                          <Text color="green.600" fontWeight="medium">
                            {t("promptBlocks.yes", "Sí")}
                          </Text>
                        ) : (
                          <Text color="gray.500">
                            {t("promptBlocks.no", "No")}
                          </Text>
                        )}
                      </Table.Cell>
                      <Table.Cell>
                        {new Date(item.updated_at).toLocaleString()}
                      </Table.Cell>
                      <Table.Cell>
                        <HStack gap={2}>
                          <EditPromptBlock block={item} />
                          <PromptBlockVersions block={item} />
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
  )
}

export default PromptBlocksPage
