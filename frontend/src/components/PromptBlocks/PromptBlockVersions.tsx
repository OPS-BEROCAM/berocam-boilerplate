// components/PromptBlocks/PromptBlockVersions.tsx

/**
 * Componente de gestión de versiones de PromptBlocks.
 * Muestra:
 *  - Visor de la versión seleccionada (izquierda)
 *  - Lista de todas las versiones (derecha)
 *  - Botones: editar, crear nueva versión, aprobar/desaprobar
 *  - Editor embebido (EditPromptBlock)
 */

import { useMemo, useState } from "react"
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

  // Control del editor (EditPromptBlock)
  const [editOpen, setEditOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<PromptBlockOut | null>(null)

  // Si el bloque no es por empresa, no tiene historial
  const canListVersions = !!block.empresa_id

  // -------------------------------
  // 🔄 Query: listar versiones
  // -------------------------------
  const { data: versions = [], isLoading } = useQuery<PromptBlockOut[]>({
    queryKey: [
      "promptBlockVersions",
      block.empresa_id ?? "null",
      block.kind,
      block.locale ?? "",
    ],
    enabled: isOpen && canListVersions,
    queryFn: async () => {
      if (!block.empresa_id) return []
      return PromptBlocksService.promptBlocksListPromptBlockVersions(
        block.empresa_id,
        block.kind,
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

  // -------------------------------
  // 🟦 Mutación: aprobar / desaprobar
  // -------------------------------
  const toggleApproveMutation = useMutation({
    mutationFn: async (v: PromptBlockOut) => {
      const payload: PromptBlockUpdate = { is_approved: !v.is_approved }
      return PromptBlocksService.promptBlocksUpdatePromptBlock(v.id, payload)
    },
    onSuccess: () => {
      showSuccessToast(t("promptBlocks.versions.toast.approveUpdated"))
      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.locale ?? "",
        ],
      })
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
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
      showSuccessToast(t("promptBlocks.versions.toast.newVersionCreated"))

      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.locale ?? "",
        ],
      })

      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })

      setSelectedVersionId(newBlock.id)
      setEditTarget(newBlock)
      setEditOpen(true)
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

  const approveButtonLabel = selectedVersion?.is_approved
    ? t("promptBlocks.versions.buttons.unapprove")
    : t("promptBlocks.versions.buttons.approve")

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
        onOpenChange={({ open }) => setIsOpen(open)}
      >
        <DialogTrigger asChild>
          <Button variant="ghost" size="sm" onClick={() => setIsOpen(true)}>
            {t("promptBlocks.versions.trigger.button")}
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
              {t("promptBlocks.versions.header.title", {
                kind: block.kind,
                locale:
                  block.locale ||
                  t("promptBlocks.versions.header.noLocale"),
              })}
              {block.agent ? ` · ${block.agent}` : ""}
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
                {t("promptBlocks.versions.noEmpresaId")}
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
                  <HStack justify="space-between" mb={2}>
                    <VStack align="flex-start" gap={1}>
                      <Text fontWeight="medium">
                        {t("promptBlocks.versions.viewer.title")}
                      </Text>

                      {/* Badges de la versión */}
                      {selectedVersion ? (
                        <HStack gap={2} wrap="wrap">
                          <Badge colorPalette="blue">
                            {t("promptBlocks.versions.versionShort", {
                              v: selectedVersion.version ?? "?",
                            })}
                          </Badge>

                          {selectedVersion.version_name && (
                            <Badge>{selectedVersion.version_name}</Badge>
                          )}

                          {selectedVersion.is_approved &&
                            !selectedVersion.is_active && (
                              <Badge colorPalette="blue">
                                {t(
                                  "promptBlocks.versions.status.approved",
                                )}
                              </Badge>
                            )}

                          {selectedVersion.is_active && (
                            <Badge colorPalette="green">
                              {t("promptBlocks.versions.status.active")}
                            </Badge>
                          )}
                        </HStack>
                      ) : (
                        <HStack gap={2}>
                          <Badge colorPalette="blue">
                            {t("promptBlocks.versions.versionShort", {
                              v: block.version ?? "?",
                            })}
                          </Badge>

                          {block.is_approved && !block.is_active && (
                            <Badge colorPalette="blue">
                              {t(
                                "promptBlocks.versions.status.approved",
                              )}
                            </Badge>
                          )}
                          {block.is_active && (
                            <Badge colorPalette="green">
                              {t(
                                "promptBlocks.versions.status.baseActive",
                              )}
                            </Badge>
                          )}
                        </HStack>
                      )}
                    </VStack>

                    {/* Botones del visor */}
                    <HStack gap={2}>
                      <Button
                        size="xs"
                        variant="outline"
                        disabled={!selectedVersion}
                        onClick={handleEditSelected}
                      >
                        {t("promptBlocks.versions.buttons.edit")}
                      </Button>

                      <Button
                        size="xs"
                        variant="outline"
                        disabled={!selectedVersion}
                        loading={createFromSelectedMutation.isPending}
                        onClick={handleCreateFromSelected}
                      >
                        {t(
                          "promptBlocks.versions.buttons.newVersionFromSelected",
                        )}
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
                  </HStack>

                  {/* Textarea del visor */}
                  <Box flex="1" minH={0}>
                    <Field
                      label={t(
                        "promptBlocks.versions.viewer.contentWithCount",
                        {
                          count: viewerContent.length,
                        },
                      )}
                    >
                      <Textarea
                        value={viewerContent}
                        readOnly
                        resize="none"
                        rows={18}
                        w="100%"
                        h="100%"
                        minH="0"
                        fontFamily="monospace"
                        fontSize="sm"
                      />
                    </Field>
                  </Box>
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
                  <Text mb={2} fontWeight="medium">
                    {t("promptBlocks.versions.history.title", {
                      count: versions.length,
                    })}
                  </Text>

                  {versions.length === 0 ? (
                    <Text color="gray.500">
                      {t("promptBlocks.versions.history.empty")}
                    </Text>
                  ) : (
                    <Box flex="1" minH={0} overflow="auto">
                      <Table.Root size="sm" tableLayout="auto">
                        <Table.Header>
                          <Table.Row>
                            <Table.ColumnHeader>
                              {t(
                                "promptBlocks.versions.history.table.version",
                              )}
                            </Table.ColumnHeader>
                            <Table.ColumnHeader>
                              {t(
                                "promptBlocks.versions.history.table.name",
                              )}
                            </Table.ColumnHeader>
                            <Table.ColumnHeader>
                              {t(
                                "promptBlocks.versions.history.table.status",
                              )}
                            </Table.ColumnHeader>
                            <Table.ColumnHeader>
                              {t(
                                "promptBlocks.versions.history.table.comment",
                              )}
                            </Table.ColumnHeader>
                            <Table.ColumnHeader>
                              {t(
                                "promptBlocks.versions.history.table.updated",
                              )}
                            </Table.ColumnHeader>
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
                                <Table.Cell>
                                  {t("promptBlocks.versions.versionShort", {
                                    v: v.version ?? "?",
                                  })}
                                </Table.Cell>

                                <Table.Cell>
                                  {v.version_name || "—"}
                                </Table.Cell>

                                <Table.Cell>
                                  {v.is_active ? (
                                    <Badge colorPalette="green">
                                      {t(
                                        "promptBlocks.versions.status.active",
                                      )}
                                    </Badge>
                                  ) : v.is_approved ? (
                                    <Badge colorPalette="blue">
                                      {t(
                                        "promptBlocks.versions.status.approved",
                                      )}
                                    </Badge>
                                  ) : (
                                    <Badge colorPalette="gray">
                                      {t(
                                        "promptBlocks.versions.status.draft",
                                      )}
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
              {t("promptBlocks.versions.close")}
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
