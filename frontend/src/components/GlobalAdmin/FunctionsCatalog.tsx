// components/Functions/FunctionsCatalog.tsx
import { useEffect, useState, useMemo } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Box,
  Button,
  EmptyState,
  Flex,
  HStack,
  IconButton,
  Icon,
  Input,
  Table,
  Text,
  Textarea,
  VStack,
} from "@chakra-ui/react"
import { FiEdit, FiTrash2, FiPlus, FiChevronDown } from "react-icons/fi"
import { Tooltip } from "@/components/ui/tooltip"
import { useTranslation } from "react-i18next"

import {
  LlmFunctionsService,
  type LlmFunctionOut,
  type LlmFunctionCreate,
  type LlmFunctionUpdate,
} from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import { handleError } from "@/utils"
import useCustomToast from "@/hooks/useCustomToast"
import PendingItems from "@/components/Pending/PendingItems"
import {
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
  DialogTitle,
} from "@/components/ui/dialog"
import { Field } from "@/components/ui/field"
import { Checkbox } from "@/components/ui/checkbox"

// Helper para normalizar el checked de Chakra v3
const toBool = (v: unknown): boolean =>
  typeof v === "boolean" ? v : false

type SortDirection = "asc" | "desc"

type FunctionsSortKey = "code" | "name" | "category" | "description" | "active"

type FunctionsSortState = {
  key: FunctionsSortKey
  direction: SortDirection
}

const FunctionsCatalog = () => {
  // Namespace propio del componente
  const { t } = useTranslation("functionsCatalog")
  // Textos comunes
  const { t: tCommon } = useTranslation("common")

  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  // Filtros
  const [search, setSearch] = useState("")
  const [categoryFilter, setCategoryFilter] = useState<string>("")
  const [showOnlyActive, setShowOnlyActive] = useState(true)
  const [sortState, setSortState] = useState<FunctionsSortState | null>(null)

  // Dialog alta/edición
  const [isDialogOpen, setIsDialogOpen] = useState(false)
  const [editingFn, setEditingFn] = useState<LlmFunctionOut | null>(null)
  const [dialogActive, setDialogActive] = useState(true)
  const [deleteTarget, setDeleteTarget] = useState<LlmFunctionOut | null>(null)

  useEffect(() => {
    if (isDialogOpen) {
      setDialogActive(editingFn ? !!editingFn.is_active : true)
    }
  }, [isDialogOpen, editingFn])

  // Query principal
  const {
    data,
    isLoading,
    isPlaceholderData,
  } = useQuery<LlmFunctionOut[]>({
    queryKey: [
      "llmFunctions",
      { search, categoryFilter, showOnlyActive },
    ],
    queryFn: () =>
      LlmFunctionsService.llmFunctionsListLlmFunctions(
        search || undefined,
        categoryFilter || undefined,
        showOnlyActive ? true : undefined,
        500,
        0,
      ),
    placeholderData: (prev) => prev,
  })

  const functions = data ?? []

  const distinctCategories = Array.from(
    new Set(
      functions
        .map((f) => f.category)
        .filter((c): c is string => !!c),
      ),
  )

  const activeYesLabel = tCommon("labels.yes")
  const activeNoLabel = tCommon("labels.no")

  const sortedFunctions = useMemo(() => {
    if (!sortState) return functions

    const { key, direction } = sortState
    const factor = direction === "asc" ? 1 : -1

    const getSortValue = (fn: LlmFunctionOut) => {
      switch (key) {
        case "code":
          return fn.code ?? ""
        case "name":
          return fn.name ?? ""
        case "category":
          return fn.category ?? ""
        case "description":
          return fn.description ?? ""
        case "active":
          return fn.is_active ? activeYesLabel : activeNoLabel
        default:
          return ""
      }
    }

    return [...functions].sort((a, b) => {
      const aValue = String(getSortValue(a)).trim().toLowerCase()
      const bValue = String(getSortValue(b)).trim().toLowerCase()
      if (aValue === bValue) return 0
      return (
        aValue.localeCompare(bValue, undefined, { numeric: true, sensitivity: "base" }) *
        factor
      )
    })
  }, [functions, sortState, activeYesLabel, activeNoLabel])

  // Mutations CRUD de funciones
  const createMutation = useMutation({
    mutationFn: (payload: LlmFunctionCreate) =>
      LlmFunctionsService.llmFunctionsCreateLlmFunction(payload),
    onSuccess: () => {
      showSuccessToast(t("messages.created"))
      queryClient.invalidateQueries({ queryKey: ["llmFunctions"] })
      setIsDialogOpen(false)
      setEditingFn(null)
    },
    onError: (err: ApiError) => handleError(err),
  })

  const updateMutation = useMutation({
    mutationFn: (params: { id: string; payload: LlmFunctionUpdate }) =>
      LlmFunctionsService.llmFunctionsUpdateLlmFunction(
        params.id,
        params.payload,
      ),
    onSuccess: () => {
      showSuccessToast(t("messages.updated"))
      queryClient.invalidateQueries({ queryKey: ["llmFunctions"] })
      setIsDialogOpen(false)
      setEditingFn(null)
    },
    onError: (err: ApiError) => handleError(err),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) =>
      LlmFunctionsService.llmFunctionsDeleteLlmFunction(id),
    onSuccess: () => {
      showSuccessToast(t("messages.deleted"))
      queryClient.invalidateQueries({ queryKey: ["llmFunctions"] })
      setDeleteTarget(null)
    },
    onError: (err: ApiError) => handleError(err),
  })

  // Handlers CRUD
  const openCreateDialog = () => {
    setEditingFn(null)
    setIsDialogOpen(true)
  }

  const openEditDialog = (fn: LlmFunctionOut) => {
    setEditingFn(fn)
    setIsDialogOpen(true)
  }

  const handleDelete = (fn: LlmFunctionOut) => {
    setDeleteTarget(fn)
  }

  const confirmDelete = () => {
    if (!deleteTarget) return
    deleteMutation.mutate(deleteTarget.id)
  }

  const closeDeleteDialog = () => setDeleteTarget(null)

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const formData = new FormData(e.currentTarget)
    const code = (formData.get("code") as string | null)?.trim()
    const name = (formData.get("name") as string | null)?.trim()
    const description = (formData.get("description") as string | null)?.trim()
    const category = (formData.get("category") as string | null)?.trim()

    if (!name || (!editingFn && !code)) {
      return
    }

    if (editingFn) {
      const payload: LlmFunctionUpdate = {
        name,
        description: description || undefined,
        category: category || undefined,
        is_active: dialogActive,
      }
      updateMutation.mutate({ id: editingFn.id, payload })
    } else {
      const payload: LlmFunctionCreate = {
        code: code!,
        name,
        description: description || undefined,
        category: category || undefined,
        is_active: dialogActive,
      }
      createMutation.mutate(payload)
    }
  }

  const dialogTitle = editingFn
    ? `${tCommon("labels.edit")} ${editingFn.code}`
    : t("actions.add")

  const isBusy = createMutation.isPending || updateMutation.isPending

  const toggleSort = (key: FunctionsSortKey) => {
    setSortState((current) => {
      if (!current || current.key !== key) return { key, direction: "asc" }
      if (current.direction === "asc") return { key, direction: "desc" }
      return null
    })
  }

  const getAriaSort = (key: FunctionsSortKey) => {
    if (!sortState || sortState.key !== key) return "none"
    return sortState.direction === "asc" ? "ascending" : "descending"
  }

  const SortHeader = ({
    label,
    sortKey,
  }: {
    label: string
    sortKey: FunctionsSortKey
  }) => {
    const isActive = sortState?.key === sortKey
    const direction = isActive ? sortState.direction : null

    return (
      <Button
        variant="ghost"
        size="xs"
        w="full"
        justifyContent="flex-start"
        onClick={() => toggleSort(sortKey)}
        px={1}
      >
        <HStack gap={1}>
          <Text as="span">{label}</Text>
          <Icon
            as={FiChevronDown}
            opacity={isActive ? 1 : 0.35}
            transform={direction === "asc" ? "rotate(180deg)" : "none"}
            transition="transform 0.2s, opacity 0.2s"
          />
        </HStack>
      </Button>
    )
  }

  return (
    <>
      <Flex direction="column" h="100%" minH="0" gap={3}>
        {/* Filtros */}
        <Box borderWidth="1px" borderRadius="md" p={3} bg="white">
          <Flex
            gap={3}
            direction={{ base: "column", md: "row" }}
            align={{ base: "stretch", md: "flex-end" }}
            wrap="wrap"
          >
            {/* Search */}
            <Box minW={{ base: "100%", md: "260px" }}>
              <Text mb={1} fontSize="sm" fontWeight="semibold" color="gray.700">
                {t("filters.search")}
              </Text>
              <Input
                size="sm"
                placeholder={t("filters.searchPlaceholder")}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </Box>

            {/* Category */}
            <Box minW={{ base: "100%", md: "220px" }}>
              <Text mb={1} fontSize="sm" fontWeight="semibold" color="gray.700">
                {t("filters.category")}
              </Text>
              <select
                value={categoryFilter}
                onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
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
                  {t("filters.allCategories")}
                </option>
                {distinctCategories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </Box>

            {/* Only active */}
            <HStack>
              <Checkbox
                checked={showOnlyActive}
                onCheckedChange={({ checked }) =>
                  setShowOnlyActive(toBool(checked))
                }
              >
                <Text fontWeight="semibold">{t("filters.onlyActive")}</Text>
              </Checkbox>
            </HStack>

            <Box flex="1" />

            <Button
              aria-label={t("actions.add")}
              size="sm"
              variant="solid"
              onClick={openCreateDialog}
            >
              <HStack gap={2}>
                <FiPlus size={14} />
                <span>{t("actions.add")}</span>
              </HStack>
            </Button>
          </Flex>
        </Box>

        {/* Tabla – solo scroll aquí */}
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
          ) : !functions.length ? (
            <EmptyState.Root>
              <EmptyState.Content>
                <VStack textAlign="center">
                  <EmptyState.Title>
                    {t("empty.title")}
                  </EmptyState.Title>
                  <EmptyState.Description>
                    {t("empty.description")}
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
                    <Table.ColumnHeader aria-sort={getAriaSort("code")}>
                      <SortHeader label={t("table.code")} sortKey="code" />
                    </Table.ColumnHeader>
                    <Table.ColumnHeader aria-sort={getAriaSort("name")}>
                      <SortHeader label={t("table.name")} sortKey="name" />
                    </Table.ColumnHeader>
                    <Table.ColumnHeader aria-sort={getAriaSort("category")}>
                      <SortHeader label={t("table.category")} sortKey="category" />
                    </Table.ColumnHeader>
                    <Table.ColumnHeader aria-sort={getAriaSort("description")}>
                      <SortHeader label={t("table.description")} sortKey="description" />
                    </Table.ColumnHeader>
                    <Table.ColumnHeader aria-sort={getAriaSort("active")}>
                      <SortHeader label={t("table.active")} sortKey="active" />
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("table.actions")}
                    </Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>

                <Table.Body>
                  {sortedFunctions.map((fn) => (
                    <Table.Row
                      key={fn.id}
                      opacity={isPlaceholderData ? 0.5 : 1}
                    >
                      <Table.Cell>{fn.code}</Table.Cell>
                      <Table.Cell>{fn.name}</Table.Cell>
                      <Table.Cell>{fn.category ?? "—"}</Table.Cell>
                      <Table.Cell maxW="320px" whiteSpace="normal">
                        {fn.description ?? "—"}
                      </Table.Cell>
                      <Table.Cell>
                        {fn.is_active ? (
                          <Text color="green.600" fontWeight="medium">
                            {tCommon("labels.yes")}
                          </Text>
                        ) : (
                          <Text color="gray.500">
                            {tCommon("labels.no")}
                          </Text>
                        )}
                      </Table.Cell>
                      <Table.Cell>
                        <HStack gap={2} justify="flex-start">
                          <Tooltip content={tCommon("labels.edit")} portalled={false}>
                            <IconButton
                              aria-label={tCommon("labels.edit")}
                              size="xs"
                              variant="outline"
                              onClick={() => openEditDialog(fn)}
                            >
                              <FiEdit size={14} />
                            </IconButton>
                          </Tooltip>
                          <Tooltip content={tCommon("labels.delete")} portalled={false}>
                            <IconButton
                              aria-label={tCommon("labels.delete")}
                              size="xs"
                              variant="ghost"
                              colorPalette="red"
                              loading={deleteMutation.isPending}
                              onClick={() => handleDelete(fn)}
                            >
                              <FiTrash2 size={14} />
                            </IconButton>
                          </Tooltip>
                        </HStack>
                      </Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>
            </Box>
          )}
        </Box>

        {/* Dialog alta/edición */}
        <DialogRoot
          size="full"
          placement="center"
          open={isDialogOpen}
          onOpenChange={({ open }) => {
            setIsDialogOpen(open)
            if (!open) {
              setEditingFn(null)
            }
          }}
        >
          <DialogContent
            maxW={{ base: "full", md: "3xl" }}
            w="100%"
            maxH={{ base: "100vh", md: "80vh" }}
            display="flex"
            flexDirection="column"
          >
            <form
              onSubmit={handleSubmit}
              style={{ display: "flex", flexDirection: "column", height: "100%" }}
            >
              <DialogHeader>
                <DialogTitle>{dialogTitle}</DialogTitle>
              </DialogHeader>

              <DialogBody overflowY="auto" flex="1">
                <VStack gap={4} align="stretch">
                  {/* CODE: solo editable en create */}
                  <Field
                    label={t("form.code")}
                    required
                  >
                    <Input
                      name="code"
                      size="sm"
                      defaultValue={editingFn?.code ?? ""}
                      placeholder={t("form.codePlaceholder")}
                      disabled={!!editingFn}
                    />
                  </Field>

                  <Field
                    label={t("form.name")}
                    required
                  >
                    <Input
                      name="name"
                      size="sm"
                      defaultValue={editingFn?.name ?? ""}
                      placeholder={t("form.namePlaceholder")}
                    />
                  </Field>

                  <Field label={t("form.category")}>
                    <Input
                      name="category"
                      size="sm"
                      defaultValue={editingFn?.category ?? ""}
                      placeholder={t("form.categoryPlaceholder")}
                    />
                  </Field>

                  <Field label={t("form.description")}>
                    <Textarea
                      name="description"
                      rows={3}
                      defaultValue={editingFn?.description ?? ""}
                      placeholder={t("form.descriptionPlaceholder")}
                    />
                  </Field>

                  <Field>
                    <Checkbox
                      checked={dialogActive}
                      onCheckedChange={({ checked }) =>
                        setDialogActive(toBool(checked))
                      }
                    >
                      {t("form.activeLabel")}
                    </Checkbox>
                  </Field>
                </VStack>
              </DialogBody>

              <DialogFooter
                gap={2}
                display="flex"
                justifyContent="flex-end"
                flexWrap="nowrap"
              >
                <Button
                  size="sm"
                  variant="subtle"
                  colorPalette="gray"
                  disabled={isBusy}
                  onClick={() => setIsDialogOpen(false)}
                  h="32px"
                >
                  {tCommon("labels.cancel")}
                </Button>
                <Button
                  size="sm"
                  type="submit"
                  variant="solid"
                  disabled={isBusy}
                  loading={isBusy}
                  h="32px"
                >
                  {tCommon("labels.save")}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </DialogRoot>
      </Flex>

      {/* Confirm delete dialog */}
      <DialogRoot
        open={!!deleteTarget}
        onOpenChange={({ open }) => {
          if (!open) closeDeleteDialog()
        }}
      >
        <DialogContent maxW="sm">
          <DialogHeader>
            <DialogTitle>{t("actions.delete")}</DialogTitle>
          </DialogHeader>
          <DialogBody>
            <Text>
              {t("confirmDelete", {
                code: deleteTarget?.code ?? "",
                name: deleteTarget?.name ?? "",
              })}
            </Text>
          </DialogBody>
          <DialogFooter gap={2} justifyContent="flex-end">
            <Button
              variant="subtle"
              colorPalette="gray"
              onClick={closeDeleteDialog}
              disabled={deleteMutation.isPending}
              size="sm"
            >
              {tCommon("labels.cancel")}
            </Button>
            <Button
              variant="solid"
              colorPalette="red"
              onClick={confirmDelete}
              loading={deleteMutation.isPending}
              size="sm"
            >
              {tCommon("labels.delete")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </DialogRoot>
    </>
  )
}

export default FunctionsCatalog
