// components/Functions/FunctionsCatalog.tsx
import { useEffect, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Box,
  Button,
  EmptyState,
  Flex,
  HStack,
  IconButton,
  Input,
  Spinner,
  Table,
  Text,
  Textarea,
  VStack,
} from "@chakra-ui/react"
import { FiEdit, FiTrash2, FiPlus, FiRefreshCw } from "react-icons/fi"
import { Tooltip } from "@/components/ui/tooltip"
import { useTranslation } from "react-i18next"

import {
  LlmFunctionsService,
  type LlmFunctionOut,
  type LlmFunctionCreate,
  type LlmFunctionUpdate,
  PricingService,
  ServiciosService,
  type ServicioOut,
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

  // Dialog alta/edición
  const [isDialogOpen, setIsDialogOpen] = useState(false)
  const [editingFn, setEditingFn] = useState<LlmFunctionOut | null>(null)
  const [dialogActive, setDialogActive] = useState(true)
  const [deleteTarget, setDeleteTarget] = useState<LlmFunctionOut | null>(null)

  // Dialog de recompilación de pricing
  const [pricingDialogOpen, setPricingDialogOpen] = useState(false)
  const [pricingInProgress, setPricingInProgress] = useState(false)
  const [pricingLog, setPricingLog] = useState<string[]>([])
  const [servicios, setServicios] = useState<ServicioOut[]>([])
  const [selectedServicioIds, setSelectedServicioIds] = useState<Set<string>>(
    () => new Set(),
  )
  const [loadingServicios, setLoadingServicios] = useState(false)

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

  // --- Lógica de recompilación de pricing ---

  const openPricingDialog = async () => {
    setPricingDialogOpen(true)
    setPricingLog([])
    setLoadingServicios(true)
    try {
      const allServicios = await ServiciosService.serviciosListarServicios()
      // Si tienes campo activo, filtramos; si no, quitamos el filtro
      const activos = allServicios.filter((s) =>
        s.activo === null || s.activo === undefined ? true : !!s.activo,
      )
      setServicios(activos)
      setSelectedServicioIds(new Set(activos.map((s) => s.id)))
    } catch (err) {
      handleError(err as ApiError)
    } finally {
      setLoadingServicios(false)
    }
  }

  const toggleServicioSelection = (id: string) => {
    setSelectedServicioIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) {
        next.delete(id)
      } else {
        next.add(id)
      }
      return next
    })
  }

  const selectAllServicios = () => {
    setSelectedServicioIds(new Set(servicios.map((s) => s.id)))
  }

  const clearAllServicios = () => {
    setSelectedServicioIds(new Set())
  }

  const handleRunRebuildSelected = async () => {
    if (!selectedServicioIds.size) return

    setPricingInProgress(true)
    setPricingLog([])

    try {
      for (const svc of servicios) {
        if (!selectedServicioIds.has(svc.id)) continue

        setPricingLog((prev) => [
          ...prev,
          `${t("pricingDialog.logRunning", {
            name: svc.nombre,
          })} (${svc.id})`,
        ])

        await PricingService.pricingRebuildPricingEndpoint(svc.id)

        setPricingLog((prev) => [
          ...prev,
          `${t("pricingDialog.logDone", {
            name: svc.nombre,
          })}`,
        ])
      }

      showSuccessToast(t("messages.pricingRebuilt"))
    } catch (err) {
      handleError(err as ApiError)
    } finally {
      setPricingInProgress(false)
    }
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

            {/* Botón global de recompilación de pricing */}
            <Button
              aria-label={t("actions.rebuildPricing")}
              size="sm"
              variant="outline"
              onClick={openPricingDialog}
            >
              <FiRefreshCw size={14} />
              {t("actions.rebuildPricing")}
            </Button>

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
                    <Table.ColumnHeader>
                      {t("table.code")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("table.name")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("table.category")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("table.description")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("table.active")}
                    </Table.ColumnHeader>
                    <Table.ColumnHeader>
                      {t("table.actions")}
                    </Table.ColumnHeader>
                  </Table.Row>
                </Table.Header>

                <Table.Body>
                  {functions.map((fn) => (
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

      {/* Dialog de recompilación de pricing */}
      <DialogRoot
        size="xl"
        open={pricingDialogOpen}
        onOpenChange={({ open }) => {
          setPricingDialogOpen(open)
          if (!open) {
            setServicios([])
            setSelectedServicioIds(new Set())
            setPricingLog([])
            setPricingInProgress(false)
            setLoadingServicios(false)
          }
        }}
      >
        <DialogContent maxW="4xl">
          <DialogHeader>
            <DialogTitle>{t("pricingDialog.title")}</DialogTitle>
          </DialogHeader>
          <DialogBody>
            <VStack align="stretch" gap={3}>
              {loadingServicios ? (
                <HStack gap={2}>
                  <Spinner size="sm" />
                  <Text fontSize="sm">
                    {t("pricingDialog.loadingServicios")}
                  </Text>
                </HStack>
              ) : (
                <>
                  <Text fontSize="sm" color="gray.600">
                    {t("pricingDialog.description", {
                      total: servicios.length,
                      selected: selectedServicioIds.size,
                    })}
                  </Text>

                  <HStack justify="space-between">
                    <HStack gap={2}>
                      <Button
                        size="xs"
                        variant="ghost"
                        onClick={selectAllServicios}
                        disabled={!servicios.length || pricingInProgress}
                      >
                        {t("pricingDialog.selectAll")}
                      </Button>
                      <Button
                        size="xs"
                        variant="ghost"
                        onClick={clearAllServicios}
                        disabled={!selectedServicioIds.size || pricingInProgress}
                      >
                        {t("pricingDialog.clearAll")}
                      </Button>
                    </HStack>
                  </HStack>

                  <Box
                    borderWidth="1px"
                    borderRadius="md"
                    p={2}
                    maxH="260px"
                    overflowY="auto"
                  >
                    {!servicios.length ? (
                      <Text fontSize="sm" color="gray.500">
                        {t("pricingDialog.noServicios")}
                      </Text>
                    ) : (
                      <VStack align="stretch" gap={1}>
                        {servicios.map((svc) => (
                          <HStack
                            key={svc.id}
                            justify="space-between"
                            align="center"
                            py={1}
                          >
                            <Checkbox
                              checked={selectedServicioIds.has(svc.id)}
                              onCheckedChange={(_) =>
                                toggleServicioSelection(svc.id)
                              }
                              disabled={pricingInProgress}
                            >
                              <Text fontSize="sm" fontWeight="medium">
                                {svc.nombre}
                              </Text>
                            </Checkbox>
                            <Text
                              fontSize="xs"
                              color="gray.400"
                              maxW="260px"
                              textOverflow="ellipsis"
                              whiteSpace="nowrap"
                            >
                              {svc.id}
                            </Text>
                          </HStack>
                        ))}
                      </VStack>
                    )}
                  </Box>
                </>
              )}

              <Box borderTopWidth="1px" borderColor="gray.100" my={2} />

              <Box
                borderWidth="1px"
                borderRadius="md"
                p={2}
                bg="gray.50"
                maxH="200px"
                overflowY="auto"
              >
                {pricingInProgress && (
                  <Text fontSize="sm" mb={2} color="gray.700">
                    {t("pricingDialog.progress")}
                  </Text>
                )}

                {pricingLog.map((line, idx) => (
                  <Text key={idx} fontSize="xs">
                    {line}
                  </Text>
                ))}

                {!pricingLog.length && !pricingInProgress && !loadingServicios && (
                  <Text fontSize="xs" color="gray.500">
                    {t("pricingDialog.helper")}
                  </Text>
                )}
              </Box>
            </VStack>
          </DialogBody>
          <DialogFooter gap={2} justifyContent="flex-end">
            <Button
              size="sm"
              variant="subtle"
              colorPalette="gray"
              onClick={() => setPricingDialogOpen(false)}
              disabled={pricingInProgress}
            >
              {t("labels.close") || "Cerrar"}
            </Button>
            <Button
              size="sm"
              variant="solid"
              onClick={handleRunRebuildSelected}
              disabled={
                pricingInProgress ||
                !selectedServicioIds.size ||
                loadingServicios
              }
              loading={pricingInProgress}
            >
              {t("pricingDialog.runButton")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </DialogRoot>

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
