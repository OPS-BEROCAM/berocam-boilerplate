// components/prompts/PromptBlockVersions.tsx
import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Badge,
  Box,
  Button,
  HStack,
  Input,
  Table,
  Text,
  Textarea,
  VStack,
} from "@chakra-ui/react"

import {
  PromptBlocksService,
  type PromptBlockNewVersionRequest,
  type PromptBlockOut,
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
import { Checkbox } from "@/components/ui/checkbox"

interface PromptBlockVersionsProps {
  block: PromptBlockOut
}

const toBool = (next: unknown): boolean => {
  if (typeof next === "boolean") return next
  if (typeof next === "string") return next === "true"
  if (next && typeof next === "object" && "checked" in (next as any)) {
    return !!(next as any).checked
  }
  if (next === "indeterminate") return false
  return next === true
}

const PromptBlockVersions = ({ block }: PromptBlockVersionsProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const [nvName, setNvName] = useState("")
  const [nvComment, setNvComment] = useState("")
  const [nvContent, setNvContent] = useState(block.content ?? "")
  const [nvActivate, setNvActivate] = useState(false)

  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const canListVersions = !!block.empresa_id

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
      if (!block.empresa_id) {
        return []
      }
      // CancelablePromise -> Promise “normal” vía async/await
      const res =
        await PromptBlocksService.promptBlocksListPromptBlockVersions(
          block.empresa_id,
          block.kind,
          block.locale ?? ""
        )
      return res
    },
  })

  const createVersionMutation = useMutation({
    mutationFn: (payload: PromptBlockNewVersionRequest) =>
      PromptBlocksService.promptBlocksCreateNewVersionFromPrompt(
        block.id,
        payload
      ),
    onSuccess: () => {
      showSuccessToast("Nueva versión creada correctamente.")
      queryClient.invalidateQueries({
        queryKey: [
          "promptBlockVersions",
          block.empresa_id ?? "null",
          block.kind,
          block.locale ?? "",
        ],
      })
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      setNvName("")
      setNvComment("")
    },
    onError: (err: ApiError) => handleError(err),
  })

  const activateMutation = useMutation({
    mutationFn: (id: string) =>
      PromptBlocksService.promptBlocksActivatePromptVersion(id),
    onSuccess: () => {
      showSuccessToast("Versión activada correctamente.")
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

  const handleCreateVersion = () => {
    const content = (nvContent ?? "").toString()
    if (!content.trim().length) return

    const payload: PromptBlockNewVersionRequest = {
      content,
      version_name: nvName.trim() || null,
      version_comment: nvComment.trim() || null,
      activate: nvActivate,
    }
    createVersionMutation.mutate(payload)
  }

  return (
        <DialogRoot
        size={{ base: "xs", md: "full" }}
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

      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            Versiones - {block.kind} ({block.locale || "sin locale"})
          </DialogTitle>
        </DialogHeader>

        <DialogBody>
          {!canListVersions ? (
            <Text color="gray.600">
              Este bloque no tiene <code>empresa_id</code>, por lo que el
              historial de versiones no está disponible en esta pantalla.
            </Text>
          ) : isLoading ? (
            <PendingItems />
          ) : (
            <VStack gap={6} align="stretch">
              {/* Nueva versión */}
              <Box borderWidth="1px" borderRadius="md" p={3}>
                <Text mb={2} fontWeight="medium">
                  Crear nueva versión a partir de esta
                </Text>
                <Text mb={3} fontSize="sm" color="gray.600">
                  El contenido se inicializa con la versión actual. Puedes
                  ajustarlo, asignar un nombre y un comentario, y decidir si se
                  activa inmediatamente.
                </Text>

                <VStack gap={3} align="stretch">
                  <Field label="Nombre de versión">
                    <Input
                      size="sm"
                      placeholder="Ej. 'Tono amable v3'"
                      value={nvName}
                      onChange={(e) => setNvName(e.target.value)}
                    />
                  </Field>

                  <Field label="Comentario de versión">
                    <Textarea
                      rows={2}
                      placeholder="Describe cambios relevantes respecto a la anterior."
                      value={nvComment}
                      onChange={(e) => setNvComment(e.target.value)}
                    />
                  </Field>

                  <Field
                    label={`Contenido (${(nvContent ?? "").length} caracteres)`}
                  >
                    <Textarea
                      rows={8}
                      value={nvContent}
                      onChange={(e) => setNvContent(e.target.value)}
                    />
                  </Field>

                  <HStack justify="space-between" mt={2}>
                    <HStack>
                      <Badge colorPalette="blue">
                        v{block.version ?? "?"} base
                      </Badge>
                      {block.is_active && (
                        <Badge colorPalette="green">Actual activa</Badge>
                      )}
                    </HStack>

                    <HStack>
                      <Checkbox
                        checked={nvActivate}
                        onCheckedChange={(next) =>
                          setNvActivate(toBool(next))
                        }
                      >
                        Activar tras crear
                      </Checkbox>
                      <Button
                        size="sm"
                        variant="solid"
                        onClick={handleCreateVersion}
                        disabled={!nvContent.trim().length}
                        loading={createVersionMutation.isPending}
                      >
                        Crear nueva versión
                      </Button>
                    </HStack>
                  </HStack>
                </VStack>
              </Box>

              {/* Historial */}
              <Box borderWidth="1px" borderRadius="md" p={3}>
                <Text mb={3} fontWeight="medium">
                  Historial de versiones ({versions.length})
                </Text>
                {versions.length === 0 ? (
                  <Text color="gray.500">No hay versiones registradas.</Text>
                ) : (
                  <Box overflowX="auto">
                    <Table.Root size="sm" tableLayout="auto">
                      <Table.Header>
                        <Table.Row>
                          <Table.ColumnHeader>Versión</Table.ColumnHeader>
                          <Table.ColumnHeader>Nombre</Table.ColumnHeader>
                          <Table.ColumnHeader>Activo</Table.ColumnHeader>
                          <Table.ColumnHeader>Comentario</Table.ColumnHeader>
                          <Table.ColumnHeader>Actualizado</Table.ColumnHeader>
                          <Table.ColumnHeader>Acciones</Table.ColumnHeader>
                        </Table.Row>
                      </Table.Header>
                      <Table.Body>
                        {versions.map((v) => (
                          <Table.Row key={v.id}>
                            <Table.Cell>v{v.version ?? "?"}</Table.Cell>
                            <Table.Cell>{v.version_name || "—"}</Table.Cell>
                            <Table.Cell>
                              {v.is_active ? (
                                <Badge colorPalette="green">Activo</Badge>
                              ) : (
                                <Badge colorPalette="gray">Inactivo</Badge>
                              )}
                            </Table.Cell>
                            <Table.Cell
                              maxW="320px"
                              whiteSpace="normal"
                            >
                              {v.version_comment || "—"}
                            </Table.Cell>
                            <Table.Cell>
                              {new Date(v.updated_at).toLocaleString()}
                            </Table.Cell>
                            <Table.Cell>
                              <HStack gap={2}>
                                <Button
                                  size="xs"
                                  variant="outline"
                                  disabled={v.is_active}
                                  loading={
                                    activateMutation.isPending &&
                                    (activateMutation.variables as any) === v.id
                                  }
                                  onClick={() => activateMutation.mutate(v.id)}
                                >
                                  {v.is_active ? "Activo" : "Activar"}
                                </Button>
                              </HStack>
                            </Table.Cell>
                          </Table.Row>
                        ))}
                      </Table.Body>
                    </Table.Root>
                  </Box>
                )}
              </Box>
            </VStack>
          )}
        </DialogBody>

        <DialogFooter gap={2}>
          <Button
            variant="subtle"
            colorPalette="gray"
            onClick={() => setIsOpen(false)}
          >
            Cerrar
          </Button>
        </DialogFooter>

        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

export default PromptBlockVersions
