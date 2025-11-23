// components/PromptBlocks/PromptBlockVersions.tsx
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
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(
    null,
  )

  // Estado para abrir EditPromptBlock desde aquí
  const [editOpen, setEditOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<PromptBlockOut | null>(null)

  const canListVersions = !!block.empresa_id

  // -----------------------
  // Query de versiones
  // -----------------------
  const {
    data: versions = [],
    isLoading,
  } = useQuery<PromptBlockOut[]>({
    queryKey: [
      "promptBlockVersions",
      block.empresa_id ?? "null",
      block.kind,
      block.locale ?? "",
    ],
    enabled: isOpen && canListVersions,
    queryFn: async () => {
      if (!block.empresa_id) return []
      // Firma: (empresaId, kind, locale)
      return PromptBlocksService.promptBlocksListPromptBlockVersions(
        block.empresa_id,
        block.kind,
        block.locale ?? "",
      )
    },
  })

  // Versión seleccionada (si no hay selección, activa o primera)
  const selectedVersion: PromptBlockOut | null = useMemo(() => {
    if (!versions.length) return null
    if (selectedVersionId) {
      return versions.find((v) => v.id === selectedVersionId) ?? null
    }
    const active = versions.find((v) => v.is_active)
    return active ?? versions[0]
  }, [versions, selectedVersionId])

  const viewerContent = selectedVersion?.content ?? block.content ?? ""

  // -----------------------
  // Mutaciones
  // -----------------------

  // Aprobar / desaprobar versión seleccionada (solo is_approved)
  const toggleApproveMutation = useMutation({
    mutationFn: async (v: PromptBlockOut) => {
      const payload: PromptBlockUpdate = {
        is_approved: !v.is_approved,
      }
      return PromptBlocksService.promptBlocksUpdatePromptBlock(v.id, payload)
    },
    onSuccess: () => {
      showSuccessToast("Estado de aprobación actualizado correctamente.")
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

  // Crear nueva versión a partir de la seleccionada
  const createFromSelectedMutation = useMutation({
    mutationFn: async (base: PromptBlockOut) => {
      const payload: PromptBlockNewVersionRequest = {
        content: base.content ?? "",
        version_name: null,
        version_comment: null,
        activate: false, // siempre inactiva; activación por fuera
      }
      const newBlock =
        await PromptBlocksService.promptBlocksCreateNewVersionFromPrompt(
          base.id,
          payload,
        )
      return newBlock
    },
    onSuccess: (newBlock) => {
      showSuccessToast("Nueva versión creada a partir de la seleccionada.")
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
      // Abrimos EditPromptBlock para la nueva versión
      setEditTarget(newBlock)
      setEditOpen(true)
    },
    onError: (err: ApiError) => handleError(err),
  })

  // (Solo para el editor interno de PromptBlockVersions: actualizar nombre/comentario/contenido
  // lo hace EditPromptBlock, así que aquí ya no necesitamos updateVersionMutation)

  // -----------------------
  // Helpers
  // -----------------------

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
    // Si quieres bloquear edición de activas, descomenta:
    // if (selectedVersion.is_active) return
    setEditTarget(selectedVersion)
    setEditOpen(true)
  }

  const approveButtonLabel =
    selectedVersion && selectedVersion.is_approved ? "Desaprobar" : "Aprobar"

  // -----------------------
  // Render
  // -----------------------

  const approveDisabled =
    !selectedVersion || !!selectedVersion.is_active || toggleApproveMutation.isPending

  return (
    <>
      {/* Modal principal: visor + listado */}
      <DialogRoot
        size="full"
        placement="center"
        open={isOpen}
        onOpenChange={({ open }) => setIsOpen(open)}
      >
        <DialogTrigger asChild>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setIsOpen(true)}
          >
            Versiones
          </Button>
        </DialogTrigger>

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
              Versiones – {block.kind}
              {block.agent ? ` · ${block.agent}` : ""}
              {block.locale ? ` (${block.locale})` : ""}
            </DialogTitle>
          </DialogHeader>

          <DialogBody
            flex="1"
            overflow="hidden"
            display="flex"
            flexDirection="column"
          >
            {!canListVersions ? (
              <Text color="gray.600">
                Este bloque no tiene <code>empresa_id</code>, por lo que el
                historial de versiones no está disponible.
              </Text>
            ) : isLoading ? (
              <PendingItems />
            ) : (
              <Flex
                flex="1"
                minH={0}
                gap={4}
                direction={{ base: "column", md: "row" }}
                align="stretch"
              >
                {/* Visor a la izquierda */}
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
                  <HStack justify="space-between" mb={2}>
                    <VStack align="flex-start" gap={1}>
                      <Text fontWeight="medium">Visor</Text>
                      {selectedVersion ? (
                        <HStack gap={2} wrap="wrap">
                          <Badge colorPalette="blue">
                            v{selectedVersion.version ?? "?"}
                          </Badge>
                          {selectedVersion.version_name && (
                            <Badge>{selectedVersion.version_name}</Badge>
                          )}
                          {selectedVersion.is_approved && !selectedVersion.is_active && (
                            <Badge colorPalette="blue">Aprobada</Badge>
                          )}
                          {selectedVersion.is_active && (
                            <Badge colorPalette="green">Activa</Badge>
                          )}
                        </HStack>
                      ) : (
                        <HStack gap={2}>
                          <Badge colorPalette="blue">
                            v{block.version ?? "?"}
                          </Badge>
                          {block.is_approved && !block.is_active && (
                            <Badge colorPalette="blue">Aprobada</Badge>
                          )}
                          {block.is_active && (
                            <Badge colorPalette="green">
                              Activa (bloque base)
                            </Badge>
                          )}
                        </HStack>
                      )}
                    </VStack>

                    {/* Acciones del visor */}
                    <HStack gap={2}>
                      {/* Editar: abre EditPromptBlock para la versión seleccionada */}
                      <Button
                        size="xs"
                        variant="outline"
                        disabled={!selectedVersion}
                        onClick={handleEditSelected}
                      >
                        Editar
                      </Button>

                      {/* Nueva versión: clona la seleccionada y abre EditPromptBlock */}
                      <Button
                        size="xs"
                        variant="outline"
                        disabled={!selectedVersion}
                        loading={createFromSelectedMutation.isPending}
                        onClick={handleCreateFromSelected}
                      >
                        Nueva versión
                      </Button>

                      {/* Aprobar / Desaprobar: solo is_approved, bloqueado si activa */}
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

                  <Box flex="1" minH={0}>
                    <Field
                      label={`Contenido (${viewerContent.length} caracteres)`}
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

                {/* Listado de versiones a la derecha */}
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
                    Historial de versiones ({versions.length})
                  </Text>
                  {versions.length === 0 ? (
                    <Text color="gray.500">No hay versiones registradas.</Text>
                  ) : (
                    <Box flex="1" minH={0} overflowX="auto" overflowY="auto">
                      <Table.Root size="sm" tableLayout="auto">
                        <Table.Header>
                          <Table.Row>
                            <Table.ColumnHeader>Versión</Table.ColumnHeader>
                            <Table.ColumnHeader>Nombre</Table.ColumnHeader>
                            <Table.ColumnHeader>Estado</Table.ColumnHeader>
                            <Table.ColumnHeader>Comentario</Table.ColumnHeader>
                            <Table.ColumnHeader>Actualizado</Table.ColumnHeader>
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
                                <Table.Cell>v{v.version ?? "?"}</Table.Cell>
                                <Table.Cell>{v.version_name || "—"}</Table.Cell>
                                <Table.Cell>
                                  {v.is_active ? (
                                    <Badge colorPalette="green">Activa</Badge>
                                  ) : v.is_approved ? (
                                    <Badge colorPalette="blue">Aprobada</Badge>
                                  ) : (
                                    <Badge colorPalette="gray">Borrador</Badge>
                                  )}
                                </Table.Cell>
                                <Table.Cell
                                  maxW="260px"
                                  whiteSpace="normal"
                                >
                                  {v.version_comment || "—"}
                                </Table.Cell>
                                <Table.Cell>
                                  {new Date(
                                    v.updated_at,
                                  ).toLocaleString()}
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

          <DialogFooter>
            <Button
              size="sm"
              variant="outline"
              colorPalette="gray"
              onClick={() => setIsOpen(false)}
            >
              Cerrar
            </Button>
          </DialogFooter>

          <DialogCloseTrigger />
        </DialogContent>
      </DialogRoot>

      {/* Editor reutilizando EditPromptBlock, sin botón trigger propio */}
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
