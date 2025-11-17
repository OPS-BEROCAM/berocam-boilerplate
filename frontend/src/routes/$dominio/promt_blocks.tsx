// routes/$dominio/prompt_blocks.tsx
import {
  Box,
  Button,
  Container,
  EmptyState,
  Flex,
  Heading,
  HStack,
  Input,
  Table,
  Text,
  VStack,
} from "@chakra-ui/react"
import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { createRoute } from "@tanstack/react-router"

import { PromptBlocksService, type PromptBlockOut } from "@/client"
import { DominioLayoutRoute } from "./_layout"
import PendingItems from "@/components/Pending/PendingItems"
import AddPromptBlock from "@/components/PromptBlocks/AddPromptBlock"
import EditPromptBlock from "@/components/PromptBlocks/EditPromptBlock"
import PromptBlockVersions from "@/components/PromptBlocks/PromptBlockVersions"
import { Checkbox } from "@/components/ui/checkbox"

/* Ruta */
export const DominioPromptBlocksRoute = createRoute({
  path: "/prompt_blocks",
  component: PromptBlocksPage,
  getParentRoute: () => DominioLayoutRoute,
})

const checkboxToBool = (value: unknown): boolean => {
  // Caso Radix: boolean | "indeterminate"
  if (typeof value === "boolean") return value
  if (value === "indeterminate") return false

  // Caso objeto tipo { checked: boolean }
  if (value && typeof value === "object" && "checked" in (value as any)) {
    return !!(value as any).checked
  }

  // Fallback genérico
  return !!value
}

/* Kinds → etiquetas legibles */
const KIND_LABELS: Record<string, string> = {
  system_core: "System Core",
  style: "Style",
  tactical: "Tactical",
  service_catalog: "Service Catalog",
  tools_catalog: "Tools Catalog",
  system_extra: "System Extra",
}
const tKind = (k?: string | null) => (k ? KIND_LABELS[k] ?? k : "N/A")

const normStr = (v?: string) => {
  const s = (v ?? "").trim()
  return s.length ? s : undefined
}

type PBFilters = {
  kind?: string
  locale?: string
  onlyActive?: boolean
}

/* Página principal */
function PromptBlocksPage() {
  const [filters, setFilters] = useState<PBFilters>({
    kind: "",
    locale: "",
    onlyActive: true,
  })

  const kind = normStr(filters.kind)
  const locale = normStr(filters.locale)
  const isActive = filters.onlyActive ? true : undefined

  const {
    data,
    isLoading,
    isPlaceholderData,
  } = useQuery<PromptBlockOut[]>({
    queryKey: [
      "promptBlocks",
      {
        kind: kind ?? "",
        locale: locale ?? "",
        isActive: !!filters.onlyActive,
      },
    ],
    queryFn: async () => {
      const res = await PromptBlocksService.promptBlocksListPromptBlocks(
        undefined,
        kind ?? null,
        locale ?? null,
        isActive ?? null,
        200,
        0
      )
      return res
    },
  })

  const items = data ?? []

  return (
    <Container maxW="full" px={{ base: 3, md: 6 }} h="100dvh">
      <Flex direction="column" gap={3} h="full" minH={0}>
        <Heading size="lg" pt={2}>
          Administración de prompts
        </Heading>

        {/* Filtros */}
        <Box borderWidth="1px" borderRadius="md" p={3} bg="white">
          <Flex
            gap={3}
            direction={{ base: "column", md: "row" }}
            align={{ base: "stretch", md: "flex-end" }}
          >
   {/* Filtro kind: select cerrado */}
<Box minW={{ base: "100%", md: "240px" }}>
  <Text mb={1} fontSize="sm" color="gray.600">
    Kind
  </Text>
        <select
            value={filters.kind ?? ""}
            onChange={(e) =>
            setFilters((prev) => ({
                ...prev,
                kind: e.target.value,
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
            <option value="">Todos</option>
            <option value="system_core">System Core</option>
            <option value="style">Style</option>
            <option value="tactical">Tactical</option>
            <option value="service_catalog">Service Catalog</option>
            <option value="tools_catalog">Tools Catalog</option>
            <option value="system_extra">System Extra</option>
        </select>
        </Box>

            {/* Filtro locale */}
            <Box minW={{ base: "100%", md: "220px" }}>
              <Text mb={1} fontSize="sm" color="gray.600">
                Locale
              </Text>
              <Input
                size="sm"
                placeholder="es-DO, es, en-US..."
                value={filters.locale ?? ""}
                onChange={(e) =>
                  setFilters((prev) => ({ ...prev, locale: e.target.value }))
                }
              />
            </Box>

            {/* Solo activos */}
            <HStack gap={2} align="center">
            <Checkbox
            checked={!!filters.onlyActive}
            onCheckedChange={(next) =>
                setFilters((prev) => ({
                ...prev,
                onlyActive: checkboxToBool(next), // <-- siempre boolean
                }))
            }
            >
            Solo activos
            </Checkbox>
               
            </HStack>

            <Box flex="1" />

            <HStack justify="flex-end">
              <Button
                size="sm"
                variant="ghost"
                onClick={() =>
                  setFilters({ kind: "", locale: "", onlyActive: true })
                }
              >
                Limpiar
              </Button>
            </HStack>
          </Flex>
        </Box>

        {/* Botón de alta */}
        <AddPromptBlock />

        {/* Tabla */}
        <Box
          flex="1 1 0"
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
                  <EmptyState.Title>Sin bloques configurados</EmptyState.Title>
                  <EmptyState.Description>
                    Crea un nuevo bloque para empezar a personalizar los
                    prompts.
                  </EmptyState.Description>
                </VStack>
              </EmptyState.Content>
            </EmptyState.Root>
          ) : (
            <Box minW={{ base: "900px", md: "960px", lg: "100%" }}>
              <Table.Root
                size={{ base: "sm", md: "md" }}
                w={{ base: "max-content", md: "max-content", lg: "100%" }}
                tableLayout="auto"
              >
                <Table.Header position="sticky" top={0} zIndex={1} bg="white">
                  <Table.Row>
                    <Table.ColumnHeader>Kind</Table.ColumnHeader>
                    <Table.ColumnHeader>Locale</Table.ColumnHeader>
                    <Table.ColumnHeader>Versión</Table.ColumnHeader>
                    <Table.ColumnHeader>Nombre versión</Table.ColumnHeader>
                    <Table.ColumnHeader>Activo</Table.ColumnHeader>
                    <Table.ColumnHeader>Actualizado</Table.ColumnHeader>
                    <Table.ColumnHeader>Acciones</Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>

                <Table.Body>
                  {items.map((item: PromptBlockOut) => (
                    <Table.Row
                      key={item.id}
                      opacity={isPlaceholderData ? 0.5 : 1}
                    >
                      <Table.Cell>{tKind(item.kind)}</Table.Cell>
                      <Table.Cell>{item.locale || "—"}</Table.Cell>
                      <Table.Cell>{item.version ?? "—"}</Table.Cell>
                      <Table.Cell>{item.version_name || "—"}</Table.Cell>
                      <Table.Cell>
                        {item.is_active ? (
                          <Text color="green.600" fontWeight="medium">
                            Activo
                          </Text>
                        ) : (
                          <Text color="gray.500">Inactivo</Text>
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
