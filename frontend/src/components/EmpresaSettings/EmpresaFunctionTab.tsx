// src/components/EmpresaSettings/EmpresaFunctionsTab.tsx
import { useMemo, useState, type ChangeEvent } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Box,
  Flex,
  HStack,
  Table,
  Text,
  Input,
} from "@chakra-ui/react"
import { useTranslation } from "react-i18next"

import {
  LlmFunctionsService,
  EmpresaFunctionsService,
  type LlmFunctionOut,
  type EmpresaFunctionOut,
  type EmpresaFunctionCreate,
} from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import PendingItems from "@/components/Pending/PendingItems"
import { Checkbox } from "@/components/ui/checkbox"

// Normaliza el checked de Chakra v3
const toBool = (v: unknown): boolean =>
  typeof v === "boolean" ? v : false

interface EmpresaFunctionsTabProps {
  empresa: { id: string }
}

// columnas soportadas para orden
type SortColumn = "category" | "code" | "name"
type SortDirection = "asc" | "desc"

const EmpresaFunctionsTab = ({ empresa }: EmpresaFunctionsTabProps) => {
  const { t } = useTranslation("empresaSettings")
  const { t: tCommon } = useTranslation("common")
  const queryClient = useQueryClient()
  const toast = useCustomToast()

  const empresaId = empresa.id

  // Filtros en memoria
  const [search, setSearch] = useState("")
  const [categoryFilter, setCategoryFilter] = useState<string>("")
  const [onlyEnabled, setOnlyEnabled] = useState(false)

  // Estado de orden
  const [sort, setSort] = useState<{
    column: SortColumn
    direction: SortDirection
  }>({
    column: "category",
    direction: "asc",
  })

  const handleSortClick = (column: SortColumn) => {
    setSort((prev) => {
      if (prev.column === column) {
        // misma columna → invertir dirección
        const nextDir: SortDirection = prev.direction === "asc" ? "desc" : "asc"
        return { column, direction: nextDir }
      }
      // nueva columna → ascendente por defecto
      return { column, direction: "asc" }
    })
  }

  const getSortArrow = (column: SortColumn): string => {
    if (sort.column !== column) return ""
    // flecha estilizada, ligera
    return sort.direction === "asc" ? " ▵" : " ▿"
  }

  // ------- Query: catálogo global de funciones -------
  const {
    data: allFunctions,
    isLoading: isLoadingFunctions,
  } = useQuery<LlmFunctionOut[]>({
    queryKey: [
      "llmFunctions",
      "empresaFunctionsTab",
      { search, categoryFilter },
    ],
    queryFn: () =>
      LlmFunctionsService.llmFunctionsListLlmFunctions(
        search || undefined,
        categoryFilter || undefined,
        true, // solo funciones activas en catálogo
        500,
        0,
      ),
  })

  // ------- Query: funciones asignadas a la empresa -------
  const {
    data: empresaFunctions,
    isLoading: isLoadingEmpresaFunctions,
  } = useQuery<EmpresaFunctionOut[]>({
    queryKey: ["empresaFunctions", empresaId],
    queryFn: () =>
      EmpresaFunctionsService.empresaFunctionsListEmpresaFunctions(empresaId),
  })

  // Mapa function_id -> is_enabled
  const enabledByFunctionId = useMemo(() => {
    const map = new Map<string, boolean>()
    ;(empresaFunctions ?? []).forEach((ef) => {
      map.set(ef.function_id, ef.is_enabled ?? true)
    })
    return map
  }, [empresaFunctions])

  // Lista filtrada y ordenada
  const filteredFunctions = useMemo(() => {
    let list = (allFunctions ?? []).slice()

    if (onlyEnabled) {
      list = list.filter((fn) => enabledByFunctionId.get(fn.id) === true)
    }

    // Ordenación según sort.column y sort.direction
    list.sort((a, b) => {
      const dir = sort.direction === "asc" ? 1 : -1

      const val = (col: SortColumn, fn: LlmFunctionOut) => {
        if (col === "category") return fn.category ?? ""
        if (col === "code") return fn.code ?? ""
        return fn.name ?? ""
      }

      const va = val(sort.column, a)
      const vb = val(sort.column, b)
      return va.localeCompare(vb) * dir
    })

    return list
  }, [allFunctions, enabledByFunctionId, onlyEnabled, sort])

  // Categorías distintas (para el filtro)
  const distinctCategories = useMemo(
    () =>
      Array.from(
        new Set(
          (allFunctions ?? [])
            .map((f) => f.category)
            .filter((c): c is string => !!c),
        ),
      ),
    [allFunctions],
  )

  const isLoading = isLoadingFunctions || isLoadingEmpresaFunctions

  // Resumen
  const totalFunctions = allFunctions?.length ?? 0
  const totalEnabled = (empresaFunctions ?? []).filter((ef) => ef.is_enabled)
    .length

  // ------- Mutación: asignar / desasignar funciones -------
  const upsertMutation = useMutation({
    mutationFn: (payload: EmpresaFunctionCreate) =>
      EmpresaFunctionsService.empresaFunctionsUpsertEmpresaFunction(payload),
    onSuccess: () => {
      toast.showSuccessToast(t("functionsTab.messages.updated"))
      // Refresca lista de funciones de la empresa (esta tabla)
      queryClient.invalidateQueries({ queryKey: ["empresaFunctions", empresaId] })
      // refresca también los códigos cacheados que usa el sidebar
      queryClient.invalidateQueries({ queryKey: ["empresaFunctionCodes"] })
    },
    onError: (err: ApiError) => handleError(err),
  })

  const handleToggleFunction = (fn: LlmFunctionOut, next: boolean) => {
    const payload: EmpresaFunctionCreate = {
      empresa_id: empresaId,
      function_id: fn.id,
      is_enabled: next,
    }
    upsertMutation.mutate(payload)
  }

  return (
    <Flex direction="column" h="100%" minH={0} gap={3}>
      {/* Filtros + summary (sin header extra) */}
      <Box borderWidth="1px" borderRadius="md" p={3} bg="white">
        <Flex
          gap={3}
          direction={{ base: "column", md: "row" }}
          align={{ base: "stretch", md: "flex-end" }}
          wrap="wrap"
        >
          {/* Buscar */}
          <Box minW={{ base: "100%", md: "260px" }}>
            <Text mb={1} fontSize="sm" color="gray.600">
              {t("functionsTab.filters.search")}
            </Text>
            <Input
              size="sm"
              placeholder={t("functionsTab.filters.searchPlaceholder")}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </Box>

          {/* Categoría */}
          <Box minW={{ base: "100%", md: "220px" }}>
            <Text mb={1} fontSize="sm" color="gray.600">
              {t("functionsTab.filters.category")}
            </Text>
            <select
              value={categoryFilter}
              onChange={(e: ChangeEvent<HTMLSelectElement>) =>
                setCategoryFilter(e.target.value)
              }
              style={{
                width: "100%",
                padding: "6px 8px",
                borderRadius: "4px",
                border: "1px solid var(--chakra-colors-gray-200)",
                fontSize: "0.875rem",
              }}
            >
              <option value="">
                {t("functionsTab.filters.allCategories")}
              </option>
              {distinctCategories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </Box>

          {/* Solo habilitadas */}
          <HStack>
            <Checkbox
              size="sm"
              checked={onlyEnabled}
              onCheckedChange={({ checked }) =>
                setOnlyEnabled(toBool(checked))
              }
            >
              {t("functionsTab.filters.onlyEnabled")}
            </Checkbox>
          </HStack>

          <Box flex="1" />

          {/* Summary */}
          <Box>
            <Text fontSize="xs" color="gray.600">
              {t("functionsTab.summary", {
                total: totalFunctions,
                enabled: totalEnabled,
              })}
            </Text>
          </Box>
        </Flex>
      </Box>

      {/* Tabla: Categoría, Código, Nombre, Descripción, Habilitada */}
      <Box
        flex="1"
        minH={0}
        borderWidth="1px"
        borderRadius="md"
        bg="white"
        overflowY="auto"
        overflowX={{ base: "auto", md: "auto", lg: "hidden" }}
      >
        {isLoading ? (
          <PendingItems />
        ) : !filteredFunctions.length ? (
          <Box p={4}>
            <Text fontSize="sm" color="gray.600">
              {t("functionsTab.empty")}
            </Text>
          </Box>
        ) : (
          <Box minW={{ base: "700px", md: "100%" }}>
            <Table.Root
              size={{ base: "sm", md: "md" }}
              w="100%"
              tableLayout="auto"
            >
              <Table.Header position="sticky" top={0} zIndex={1} bg="white">
                <Table.Row>
                  {/* Categoría */}
                  <Table.ColumnHeader
                    onClick={() => handleSortClick("category")}
                    cursor="pointer"
                  >
                    {t("functionsTab.table.category")}
                    <Text as="span">{getSortArrow("category")}</Text>
                  </Table.ColumnHeader>

                  {/* Código */}
                  <Table.ColumnHeader
                    onClick={() => handleSortClick("code")}
                    cursor="pointer"
                  >
                    {t("functionsTab.table.code")}
                    <Text as="span">{getSortArrow("code")}</Text>
                  </Table.ColumnHeader>

                  {/* Nombre */}
                  <Table.ColumnHeader
                    onClick={() => handleSortClick("name")}
                    cursor="pointer"
                  >
                    {t("functionsTab.table.name")}
                    <Text as="span">{getSortArrow("name")}</Text>
                  </Table.ColumnHeader>

                  {/* Descripción */}
                  <Table.ColumnHeader>
                    {t("functionsTab.table.description")}
                  </Table.ColumnHeader>

                  {/* Habilitada */}
                  <Table.ColumnHeader>
                    {t("functionsTab.table.enabled")}
                  </Table.ColumnHeader>
                </Table.Row>
              </Table.Header>

              <Table.Body>
                {filteredFunctions.map((fn) => {
                  const isEnabled = enabledByFunctionId.get(fn.id) ?? false
                  return (
                    <Table.Row key={fn.id}>
                      <Table.Cell>{fn.category ?? "—"}</Table.Cell>
                      <Table.Cell>{fn.code}</Table.Cell>
                      <Table.Cell>{fn.name}</Table.Cell>
                      <Table.Cell maxW="320px" whiteSpace="normal">
                        {fn.description ?? "—"}
                      </Table.Cell>
                      <Table.Cell>
                        <HStack>
                          <Checkbox
                            size="sm"
                            checked={isEnabled}
                            onCheckedChange={({ checked }) =>
                              handleToggleFunction(fn, toBool(checked))
                            }
                          >
                            {isEnabled
                              ? tCommon("labels.yes")
                              : tCommon("labels.no")}
                          </Checkbox>
                        </HStack>
                      </Table.Cell>
                    </Table.Row>
                  )
                })}
              </Table.Body>
            </Table.Root>
          </Box>
        )}
      </Box>
    </Flex>
  )
}

export default EmpresaFunctionsTab
