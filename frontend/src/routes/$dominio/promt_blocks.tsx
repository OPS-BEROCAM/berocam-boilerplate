// routes/$dominio/prompt_blocks.tsx
import {
  Box,
  Button,
  Container,
  EmptyState,
  Flex,
  HStack,
  Input,
  Table,
  Text,
  VStack,
} from "@chakra-ui/react"
import { useState } from "react"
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
import { Checkbox } from "@/components/ui/checkbox"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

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
  onlyApproved?: boolean
  onlyActive?: boolean
}

function PromptBlocksPage() {
  const { t } = useTranslation("$dominio")
  const kindLabels: Record<string, string> = {
    system_core: t("System Core"),
    style: t("Style"),
    tactical: t("Tactical"),
    service_catalog: t("Service Catalog"),
    tools_catalog: t("Tools Catalog"),
    system_extra: t("System Extra"),
  }
  const agentLabels: Record<string, string> = {
    orchestrator: t("Orquestador"),
    knowledge: t("Conocimiento"),
    tools: t("Tools / Acciones"),
    summary: t("Resumen"),
  }
  const tKind = (k?: string | null) => (k ? kindLabels[k] ?? k : t("N/A"))
  const tAgent = (a?: string | null) => (a ? agentLabels[a] ?? a : "—")

  const [filters, setFilters] = useState<PBFilters>({
    kind: "",
    agent: "",
    pattern: "default",
    onlyApproved: false,
    onlyActive: true,
  })

  const kindFilter = normStr(filters.kind)
  const agentFilter = normStr(filters.agent)
  const patternFilter = normStr(filters.pattern) ?? "default"
  const isApprovedFilter = filters.onlyApproved ? true : undefined
  const isActiveFilter = filters.onlyActive ? true : undefined

  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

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
        pattern: patternFilter ?? "",
        onlyApproved: !!filters.onlyApproved,
        onlyActive: !!filters.onlyActive,
      },
    ],
    queryFn: async () => {
      return PromptBlocksService.promptBlocksListPromptBlocks(
        undefined,
        kindFilter ?? null,
        agentFilter ?? null,
        patternFilter ?? null,
        null,
        isActiveFilter ?? null,
        isApprovedFilter ?? null,
        200,
        0,
      )
    },
  })

  const items = data ?? []

  const {
    data: pending = [],
    isLoading: isLoadingPending,
  } = useQuery<PromptBlockOut[]>({
    queryKey: [
      "promptBlocks",
      "pendingApproved",
      agentFilter ?? "",
      kindFilter ?? "",
      patternFilter ?? "",
    ],
    enabled: true,
    queryFn: async () => {
      return PromptBlocksService.promptBlocksListPromptBlocks(
        undefined,
        kindFilter ?? null,
        agentFilter ?? null,
        patternFilter ?? null,
        null,
        false,
        true,
        200,
        0,
      )
    },
  })

  const hasApprovedPendingActivation = (pending?.length ?? 0) > 0

  const activateApprovedMutation = useMutation({
    mutationFn: async () => {
      const empresaIdForApi = undefined as unknown as string
      return PromptBlocksService.promptBlocksActivateApprovedPromptVersions(
        empresaIdForApi,
        agentFilter ?? null,
        patternFilter ?? "default",
        null,
      )
    },
    onSuccess: () => {
      showSuccessToast(t("Versiones aprobadas activadas correctamente."))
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
  
          <Box borderWidth="1px" borderRadius="md" p={3} bg="white">
            <Flex
              gap={3}
              direction={{ base: "column", md: "row" }}
              align={{ base: "stretch", md: "flex-end" }}
              wrap="wrap"
            >
              <Box minW={{ base: "100%", md: "220px" }}>
                <Text mb={1} fontSize="sm" fontWeight="semibold" color="gray.700">
                  {t("promptBlocks.pattern.label")}
                </Text>
                <Input
                  value={filters.pattern ?? ""}
                  onChange={(e) =>
                    setFilters((prev) => ({ ...prev, pattern: e.target.value }))
                  }
                  placeholder={t("promptBlocks.pattern.placeholder", "default, multiagent_v1...")}
                  size="sm"
                />
              </Box>

              <Box minW={{ base: "100%", md: "220px" }}>
                <Text mb={1} fontSize="sm" fontWeight="semibold" color="gray.700">
                  {t("Agente")}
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
                  <option value="">{t("Todos")}</option>
                  {Object.entries(agentLabels).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </Box>

              <Box minW={{ base: "100%", md: "220px" }}>
                <Text mb={1} fontSize="sm" fontWeight="semibold" color="gray.700">
                  {t("Tipo")}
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
                  <option value="">{t("Todos")}</option>
                  {Object.entries(kindLabels).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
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
                      pattern: "default",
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
              <AddPromptBlock />
            </Box>
          </Flex>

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
                        "Crea un nuevo bloque para empezar a personalizar los prompts."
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
                      <Table.ColumnHeader>
                        {t("promptBlocks.pattern.short", "Patrón")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader>{t("Agente")}</Table.ColumnHeader>
                      <Table.ColumnHeader>{t("Tipo")}</Table.ColumnHeader>
                      <Table.ColumnHeader>{t("Versión")}</Table.ColumnHeader>
                      <Table.ColumnHeader>
                        {t("Nombre versión")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader>{t("Aprobado")}</Table.ColumnHeader>
                      <Table.ColumnHeader>{t("Activo")}</Table.ColumnHeader>
                      <Table.ColumnHeader>
                        {t("Actualizado")}
                      </Table.ColumnHeader>
                      <Table.ColumnHeader>{t("Acciones")}</Table.ColumnHeader>
                    </Table.Row>
                  </Table.Header>

                  <Table.Body>
                    {items.map((item) => (
                      <Table.Row
                        key={item.id}
                        opacity={isPlaceholderData ? 0.5 : 1}
                      >
                        <Table.Cell>
                          <Text fontFamily="mono">{item.pattern}</Text>
                        </Table.Cell>
                        <Table.Cell>{tAgent(item.agent)}</Table.Cell>
                        <Table.Cell>{tKind(item.kind)}</Table.Cell>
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
