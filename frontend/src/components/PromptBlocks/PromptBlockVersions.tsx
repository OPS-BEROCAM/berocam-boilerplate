// components/PromptBlocks/PromptBlockVersions.tsx

/**
 * Componente de gestión de versiones de PromptBlocks.
 * Muestra:
 *  - Visor de la versión seleccionada (izquierda)
 *  - Lista de todas las versiones (derecha)
 *  - Botones: editar, crear nueva versión, aprobar/desaprobar
 *  - Editor embebido (EditPromptBlock)
 */

import { useEffect, useMemo, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Badge,
  Box,
  Button,
  Flex,
  HStack,
  Table,
  Text,
  Textarea,
  VStack,
} from "@chakra-ui/react"
import { useTranslation } from "react-i18next"
import {
  PromptBlocksService,
  type PromptBlockNewVersionRequest,
  type PromptBlockOut,
  type PromptBlockUpdate,
} from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { Field } from "@/components/ui/field"
import { Checkbox } from "@/components/ui/checkbox"
import PendingItems from "@/components/Pending/PendingItems"
import {
  DialogBody,
  DialogCloseTrigger,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import EditPromptBlock from "@/components/PromptBlocks/EditPromptBlock"
import { FaHistory } from "react-icons/fa"


interface PromptBlockVersionsProps {
  block: PromptBlockOut
}

const PromptBlockVersions = ({ block }: PromptBlockVersionsProps) => {
  // Namespace promptBlocks
  const { t } = useTranslation("promptBlocks")

  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(null)
  const [selectedVersionIds, setSelectedVersionIds] = useState<string[]>([])

  // Control del editor (EditPromptBlock)
  const [editOpen, setEditOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<PromptBlockOut | null>(null)

  // Si el bloque no es por empresa, no tiene historial
  const canListVersions = !!block.empresa_id

  // -------------------------------
  // 🔄 Query: listar versiones
  // -------------------------------
  const {
    data: versions = [],
    isLoading,
    refetch: refetchVersions,
  } = useQuery<PromptBlockOut[]>({
    queryKey: [
      "promptBlockVersions",
      block.empresa_id ?? "null",
      block.kind,
      block.pattern ?? "default",
      block.procedimiento ?? "base",
      block.locale ?? "",
    ],
    enabled: isOpen && canListVersions,
    queryFn: async () => {
      if (!block.empresa_id) return []
      return PromptBlocksService.promptBlocksListPromptBlockVersions(
        block.empresa_id,
        block.kind,
        block.agent ?? null,
        block.pattern ?? "default",
        block.procedimiento ?? "base",
        block.locale ?? "",
      )
    },
  })

  // --------------------------------------------
  // 🎯 Lógica para determinar la versión elegida
  // --------------------------------------------
  const selectedVersion = useMemo(() => {
    if (!versions.length) return null
    if (selectedVersionId)
      return versions.find((v) => v.id === selectedVersionId) ?? null

    const active = versions.find((v) => v.is_active)
    return active ?? versions[0]
  }, [versions, selectedVersionId])

  const viewerContent = selectedVersion?.content ?? block.content ?? ""

  useEffect(() => {
    if (!versions.length) {
      setSelectedVersionIds([])
      return
    }
    setSelectedVersionIds((prev) =>
      prev.filter((id) => versions.some((v) => v.id === id)),
    )
  }, [versions])

  // -------------------------------
  // 🟦 Mutación: aprobar / desaprobar
  // -------------------------------
  const toggleApproveMutation = useMutation({
    mutationFn: async (v: PromptBlockOut) => {
      const payload: PromptBlockUpdate = { is_approved: !v.is_approved }
      return PromptBlocksService.promptBlocksUpdatePromptBlock(v.id, payload)
    },
    onSuccess: () => {
      showSuccessToast(t("Estado de aprobación actualizado."))
      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.pattern ?? "default",
          block.procedimiento ?? "base",
          block.locale ?? "",
        ],
      })
      queryClient.invalidateQueries({ queryKey: ["promptBlockVersions"] })
      refetchVersions()
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({ queryKey: ["promptBlocksNestor"] })
    },
    onError: (err: ApiError) => handleError(err),
  })

  // --------------------------------------------
  // 🟦 Mutación: crear nueva versión desde otra
  // --------------------------------------------
  const createFromSelectedMutation = useMutation({
    mutationFn: async (base: PromptBlockOut) => {
      const payload: PromptBlockNewVersionRequest = {
        content: base.content ?? "",
        version_name: null,
        version_comment: null,
        activate: false,
      }
      return PromptBlocksService.promptBlocksCreateNewVersionFromPrompt(
        base.id,
        payload,
      )
    },
    onSuccess: (newBlock) => {
      showSuccessToast(t("Nueva versión creada correctamente."))

      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.pattern ?? "default",
          block.procedimiento ?? "base",
          block.locale ?? "",
        ],
      })
      queryClient.invalidateQueries({ queryKey: ["promptBlockVersions"] })
      refetchVersions()

      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({ queryKey: ["promptBlocksNestor"] })

      setSelectedVersionId(newBlock.id)
      setEditTarget(newBlock)
      setEditOpen(true)
    },
    onError: (err: ApiError) => handleError(err),
  })

  // --------------------------------------------
  // 🟦 Mutación: borrar versiones seleccionadas
  // --------------------------------------------
  const deleteSelectedMutation = useMutation({
    mutationFn: async (ids: string[]) => {
      for (const id of ids) {
        await PromptBlocksService.promptBlocksDeletePromptBlock(id)
      }
    },
    onSuccess: (_resp, ids) => {
      showSuccessToast(t("Versiones eliminadas correctamente."))
      setSelectedVersionIds([])
      if (selectedVersionId && ids.includes(selectedVersionId)) {
        setSelectedVersionId(null)
      }
      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.pattern ?? "default",
          block.procedimiento ?? "base",
          block.locale ?? "",
        ],
      })
      queryClient.invalidateQueries({ queryKey: ["promptBlockVersions"] })
      refetchVersions()
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({ queryKey: ["promptBlocksNestor"] })
    },
    onError: (err: ApiError) => handleError(err),
  })

  // -------------------------------
  // 🔧 Handlers UI
  // -------------------------------
  const handleApproveSelected = () => {
    if (!selectedVersion) return
    toggleApproveMutation.mutate(selectedVersion)
  }

  const handleCreateFromSelected = () => {
    if (!selectedVersion) return
    createFromSelectedMutation.mutate(selectedVersion)
  }

  const handleEditSelected = () => {
    if (!selectedVersion) return
    setEditTarget(selectedVersion)
    setEditOpen(true)
  }

  const handleToggleSelection = (id: string) => {
    setSelectedVersionIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    )
  }

  const hasSelections = selectedVersionIds.length > 0
  const hasAllSelected = versions.length > 0 && selectedVersionIds.length === versions.length
  const handleToggleAll = () => {
    setSelectedVersionIds(hasAllSelected ? [] : versions.map((v) => v.id))
  }

  const approveButtonLabel = selectedVersion?.is_approved
    ? t("Quitar aprobación")
    : t("Aprobar")

  const approveDisabled =
    !selectedVersion ||
    selectedVersion.is_active ||
    toggleApproveMutation.isPending

  // -------------------------------
  // 🖥 RENDER
  // -------------------------------
  return (
    <>
      {/* Botón que abre el modal */}
      <DialogRoot
        size="full"
        placement="center"
        open={isOpen}
        onOpenChange={({ open }) => {
          setIsOpen(open)
          if (!open) {
            setSelectedVersionIds([])
          }
        }}
      >
        <DialogTrigger asChild>
          <Button
            variant="ghost"
            size="sm"
            _hover={{ color: "blue.600", bg: "blue.50" }}
            aria-label={t("Ver historial de versiones")}
            title={t("Ver historial de versiones")}  // ← Tooltip al hover
          >
            <FaHistory fontSize="15px" />
          </Button>
        </DialogTrigger>

        {/* ***********************
            MODAL PRINCIPAL
           *********************** */}
        <DialogContent
          maxW="6xl"
          w="100%"
          h="90vh"
          display="flex"
          flexDirection="column"
          overflow="hidden"
        >
          <DialogHeader>
            <DialogTitle>
              {t("versions.title", {
                pattern: block.pattern ?? "default",
                agent: block.agent ?? t("N/A"),
                kind: block.kind,
              })}
              {" - "}
              {block.procedimiento ?? "base"}
            </DialogTitle>
          </DialogHeader>

          <DialogBody
            flex="1"
            overflow="hidden"
            display="flex"
            flexDirection="column"
          >
            {/* Si no hay empresa_id → no hay historial */}
            {!canListVersions ? (
              <Text color="gray.600">
                {t(
                  "Este bloque no tiene empresa_id, por lo que el historial de versiones no está disponible en esta pantalla."
                )}
              </Text>
            ) : isLoading ? (
              <PendingItems />
            ) : (
              <Flex
                flex="1"
                minH={0}
                gap={4}
                direction={{ base: "column", md: "row" }}
              >
                {/* ------------------------------
                    VISOR IZQUIERDO
                   ------------------------------ */}
                <Box
                  flex="1"
                  minW={0}
                  borderWidth="1px"
                  borderRadius="md"
                  p={3}
                  display="flex"
                  flexDirection="column"
                  minH={0}
                >
                  {/* Cabecera del visor */}
                  <VStack align="flex-start" gap={2} mb={2}>
                    <Text fontWeight="medium">{t("Visor de versión")}</Text>
                    <HStack gap={2} wrap="wrap">
                      <Badge colorPalette="blue">
                        v{(selectedVersion || block).version ?? "?"}
                      </Badge>
                      {(selectedVersion || block).is_active && (
                        <Badge colorPalette="green">{t("Activo")}</Badge>
                      )}
                      {(selectedVersion || block).is_approved &&
                        !(selectedVersion || block).is_active && (
                          <Badge colorPalette="blue">{t("Aprobado")}</Badge>
                        )}
                    </HStack>
                    <Text fontSize="sm">
                      <Text as="span" fontWeight="semibold">
                        {t("Nombre de versión")}:
                      </Text>{" "}
                      {selectedVersion?.version_name || block.version_name || "—"}
                    </Text>
                  </VStack>

                  <Box flex="1" minH={0}>
                    <Field
                      label={t("Contenido ({{length}} caracteres)", {
                        length: viewerContent.length,
                      })}
                    >
                      <Textarea
                        value={viewerContent}
                        readOnly
                        resize="none"
                        rows={12}
                        w="100%"
                        h="100%"
                        minH="0"
                        fontFamily="monospace"
                        fontSize="sm"
                      />
                    </Field>
                  </Box>

                  <Field label={t("Comentario")}>
                    <Textarea
                      value={selectedVersion?.version_comment || block.version_comment || ""}
                      readOnly
                      resize="none"
                      rows={4}
                      w="100%"
                      h="100%"
                      minH="0"
                      fontSize="sm"
                    />
                  </Field>

                  <HStack gap={2}>
                    <Button
                      size="xs"
                      variant="outline"
                      disabled={!selectedVersion}
                      onClick={handleEditSelected}
                    >
                      {t("Editar")}
                    </Button>

                    <Button
                      size="xs"
                      variant="outline"
                      disabled={!selectedVersion}
                      loading={createFromSelectedMutation.isPending}
                      onClick={handleCreateFromSelected}
                    >
                      {t("Nueva versión")}
                    </Button>

                    <Button
                      size="xs"
                      variant="solid"
                      colorPalette="blue"
                      disabled={approveDisabled}
                      loading={toggleApproveMutation.isPending}
                      onClick={handleApproveSelected}
                    >
                      {approveButtonLabel}
                    </Button>
                  </HStack>
                </Box>

                {/* ------------------------------
                    LISTADO DERECHA
                   ------------------------------ */}
                <Box
                  flex="1"
                  minW={0}
                  borderWidth="1px"
                  borderRadius="md"
                  p={3}
                  display="flex"
                  flexDirection="column"
                  minH={0}
                >
                  <HStack mb={2} justify="space-between" align="center">
                    <Text fontWeight="medium">
                      {t("Historial de versiones ({{count}})", {
                        count: versions.length,
                      })}
                    </Text>
                    <Button
                      size="xs"
                      variant="solid"
                      colorPalette="red"
                      disabled={!hasSelections}
                      loading={deleteSelectedMutation.isPending}
                      onClick={() =>
                        deleteSelectedMutation.mutate(selectedVersionIds)
                      }
                    >
                      {t("Eliminar")}
                    </Button>
                  </HStack>

                  {versions.length === 0 ? (
                    <Text color="gray.500">
                      {t("No hay versiones registradas.")}
                    </Text>
                  ) : (
                    <Box flex="1" minH={0} overflow="auto">
                      <Table.Root size="sm" tableLayout="auto">
                        <Table.Header>
                          <Table.Row>
                            <Table.ColumnHeader>
                              <Checkbox
                                checked={hasAllSelected}
                                onCheckedChange={handleToggleAll}
                              />
                            </Table.ColumnHeader>
                            <Table.ColumnHeader>{t("Versión")}</Table.ColumnHeader>
                            <Table.ColumnHeader>{t("Nombre")}</Table.ColumnHeader>
                            <Table.ColumnHeader>{t("Estado")}</Table.ColumnHeader>
                            <Table.ColumnHeader>{t("Comentario")}</Table.ColumnHeader>
                            <Table.ColumnHeader>{t("Actualizado")}</Table.ColumnHeader>
                          </Table.Row>
                        </Table.Header>

                        <Table.Body>
                          {versions.map((v) => {
                            const isSelected = selectedVersion?.id === v.id
                            return (
                              <Table.Row
                                key={v.id}
                                cursor="pointer"
                                onClick={() => setSelectedVersionId(v.id)}
                                bg={isSelected ? "blue.50" : "transparent"}
                                _hover={{
                                  bg: isSelected ? "blue.100" : "gray.50",
                                }}
                              >
                                <Table.Cell onClick={(e) => e.stopPropagation()}>
                                  <Checkbox
                                    checked={selectedVersionIds.includes(v.id)}
                                    onCheckedChange={() =>
                                      handleToggleSelection(v.id)
                                    }
                                  />
                                </Table.Cell>

                                <Table.Cell>
                                  v{v.version ?? "?"}
                                </Table.Cell>

                                <Table.Cell>
                                  {v.version_name || "—"}
                                </Table.Cell>

                                <Table.Cell>
                                  {v.is_active ? (
                                    <Badge colorPalette="green">
                                      {t("Activo")}
                                    </Badge>
                                  ) : v.is_approved ? (
                                    <Badge colorPalette="blue">
                                      {t("Aprobado")}
                                    </Badge>
                                  ) : (
                                    <Badge colorPalette="gray">
                                      {t("Borrador")}
                                    </Badge>
                                  )}
                                </Table.Cell>

                                <Table.Cell
                                  whiteSpace="normal"
                                  maxW="260px"
                                >
                                  {v.version_comment || "—"}
                                </Table.Cell>

                                <Table.Cell>
                                  {new Date(v.updated_at).toLocaleString()}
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
            )}
          </DialogBody>

          {/* PIE DEL MODAL */}
          <DialogFooter>
            <Button
              size="sm"
              variant="outline"
              colorPalette="gray"
              onClick={() => setIsOpen(false)}
            >
              {t("Cerrar")}
            </Button>
          </DialogFooter>

          <DialogCloseTrigger />
        </DialogContent>
      </DialogRoot>

      {/* Editor embebido (EditPromptBlock) */}
      {editTarget && (
        <EditPromptBlock
          block={editTarget}
          externalOpen={editOpen}
          onExternalClose={() => {
            setEditOpen(false)
            setEditTarget(null)
          }}
          hideTrigger
        />
      )}
    </>
  )
}

export default PromptBlockVersions
