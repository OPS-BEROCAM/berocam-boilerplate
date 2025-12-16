import { useState } from "react"
import {
  Box,
  Button,
  type ButtonProps,
  HStack,
  IconButton,
  Spinner,
  Text,
  VStack,
} from "@chakra-ui/react"
import { FiMessageSquare, FiRefreshCw } from "react-icons/fi"
import { useTranslation } from "react-i18next"

import {
  PricingService,
  ServiciosService,
  type ServicioOut,
} from "@/client"
import { Body_chat_send_question as BodyChatSendQuestionNs } from "@/client/models/Body_chat_send_question"
import type { ApiError } from "@/client/core/ApiError"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { Checkbox } from "@/components/ui/checkbox"
import { Tooltip } from "@/components/ui/tooltip"
import Chatbot from "@/components/chat/Chatbot"
import {
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
  DialogTitle,
} from "@/components/ui/dialog"

export function RebuildPricingButton({
  size = "sm",
  variant = "outline",
}: {
  size?: ButtonProps["size"]
  variant?: ButtonProps["variant"]
}) {
  const { t } = useTranslation("$dominio")
  const { showSuccessToast } = useCustomToast()

  const [open, setOpen] = useState(false)
  const [pricingInProgress, setPricingInProgress] = useState(false)
  const [pricingLog, setPricingLog] = useState<string[]>([])
  const [servicios, setServicios] = useState<ServicioOut[]>([])
  const [selectedServicioIds, setSelectedServicioIds] = useState<Set<string>>(
    () => new Set(),
  )
  const [loadingServicios, setLoadingServicios] = useState(false)
  const [testOpen, setTestOpen] = useState(false)

  const resetDialogState = () => {
    setServicios([])
    setSelectedServicioIds(new Set())
    setPricingLog([])
    setPricingInProgress(false)
    setLoadingServicios(false)
  }

  const openDialog = async () => {
    setOpen(true)
    setPricingLog([])
    setLoadingServicios(true)
    try {
      const allServicios = await ServiciosService.serviciosListarServicios()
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
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const selectAllServicios = () => {
    setSelectedServicioIds(new Set(servicios.map((s) => s.id)))
  }

  const clearAllServicios = () => {
    setSelectedServicioIds(new Set())
  }

  const openTestDialog = () => {
    setTestOpen(true)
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
          `${t("planningSettings.pricingDialog.logRunning", {
            name: svc.nombre,
          })} (${svc.id})`,
        ])

        const res = await PricingService.pricingRebuildPricingEndpoint(svc.id)

        const incs: any[] =
          (res as any)?.inconsistencias?.items ||
          (Array.isArray((res as any)?.inconsistencias) ? (res as any)?.inconsistencias : [])

        if (incs?.length) {
          setPricingLog((prev) => [
            ...prev,
            `⚠️ ${svc.nombre}: ${incs.length} inconsistencias`,
            ...incs.map(
              (i: any) =>
                `  - (${i.severity || "info"}) ${i.code || ""}: ${
                  i.message || JSON.stringify(i)
                }`,
            ),
          ])
        }

        setPricingLog((prev) => [
          ...prev,
          `${t("planningSettings.pricingDialog.logDone", {
            name: svc.nombre,
          })}`,
        ])
      }

      showSuccessToast(t("planningSettings.pricingDialog.toastSuccess"))
    } catch (err) {
      handleError(err as ApiError)
    } finally {
      setPricingInProgress(false)
    }
  }

  return (
    <>
      <HStack gap={2}>
        <Tooltip content={t("planningSettings.pricingDialog.openButton")}>
          <IconButton
            aria-label={t("planningSettings.pricingDialog.openButton")}
            size={size}
            variant={variant}
            onClick={openDialog}
            loading={pricingInProgress}
          >
            <FiRefreshCw size={14} />
          </IconButton>
        </Tooltip>

        <Tooltip content="Test LLM pricing (simular preguntas)">
          <IconButton
            aria-label="Test LLM pricing"
            size={size}
            variant="outline"
            onClick={openTestDialog}
            disabled={pricingInProgress}
          >
            <FiMessageSquare size={14} />
          </IconButton>
        </Tooltip>
      </HStack>

      <DialogRoot
        size="xl"
        open={open}
        onOpenChange={({ open }) => {
          setOpen(open)
          if (!open) resetDialogState()
        }}
      >
        <DialogContent maxW="4xl">
          <DialogHeader>
            <DialogTitle>{t("planningSettings.pricingDialog.title")}</DialogTitle>
          </DialogHeader>
          <DialogBody>
            <VStack align="stretch" gap={3}>
              {loadingServicios ? (
                <HStack gap={2}>
                  <Spinner size="sm" />
                  <Text fontSize="sm">
                    {t("planningSettings.pricingDialog.loadingServicios")}
                  </Text>
                </HStack>
              ) : (
                <>
                  <Text fontSize="sm" color="gray.600">
                    {t("planningSettings.pricingDialog.description", {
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
                        {t("planningSettings.pricingDialog.selectAll")}
                      </Button>
                      <Button
                        size="xs"
                        variant="ghost"
                        onClick={clearAllServicios}
                        disabled={!selectedServicioIds.size || pricingInProgress}
                      >
                        {t("planningSettings.pricingDialog.clearAll")}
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
                        {t("planningSettings.pricingDialog.noServicios")}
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
                    {t("planningSettings.pricingDialog.progress")}
                  </Text>
                )}

                {pricingLog.map((line, idx) => (
                  <Text key={idx} fontSize="xs">
                    {line}
                  </Text>
                ))}

                {!pricingLog.length &&
                  !pricingInProgress &&
                  !loadingServicios && (
                    <Text fontSize="xs" color="gray.500">
                      {t("planningSettings.pricingDialog.helper")}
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
              onClick={() => setOpen(false)}
              disabled={pricingInProgress}
            >
              {t("planningSettings.pricingDialog.close")}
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
              {t("planningSettings.pricingDialog.runButton")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </DialogRoot>

      {/* Modal de test LLM pricing */}
      <DialogRoot
        size="lg"
        open={testOpen}
        onOpenChange={({ open }) => setTestOpen(open)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Test LLM pricing</DialogTitle>
          </DialogHeader>
          <DialogBody>
            <VStack align="stretch" gap={3}>
              <Text fontSize="sm" color="gray.600">
                Modo consultor para dudas de pricing. Escribe libremente y el bot responderá
                usando el modo test.
              </Text>
              <Box h="420px">
                <Chatbot
                  inputHeightPx={120}
                  mode={BodyChatSendQuestionNs.mode.TEST}
                />
              </Box>
            </VStack>
          </DialogBody>
          <DialogFooter gap={2}>
            <Button
              variant="subtle"
              colorPalette="gray"
              onClick={() => setTestOpen(false)}
            >
              Cerrar
            </Button>
          </DialogFooter>
        </DialogContent>
      </DialogRoot>
    </>
  )
}
