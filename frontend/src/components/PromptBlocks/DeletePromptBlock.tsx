// components/PromptBlocks/DeletePromptBlock.tsx
import { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Button, Text } from "@chakra-ui/react"
import { useTranslation } from "react-i18next"
import { FaTrash } from "react-icons/fa"

import {
  DialogBody,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
  DialogTitle,
} from "@/components/ui/dialog"
import { PromptBlocksService, type PromptBlockOut } from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface DeletePromptBlockProps {
  block: PromptBlockOut
  onDeleted?: () => void
  hideTrigger?: boolean
}

const DeletePromptBlock = ({
  block,
  onDeleted,
  hideTrigger = false,
}: DeletePromptBlockProps) => {
  const { t } = useTranslation("promptBlocks")
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const [isOpen, setIsOpen] = useState(false)

  const deleteMutation = useMutation({
    mutationFn: () => PromptBlocksService.promptBlocksDeletePromptBlock(block.id),
    onSuccess: () => {
      showSuccessToast(
        t("toasts.deleted", "Bloque eliminado correctamente."),
      )
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      queryClient.invalidateQueries({ queryKey: ["promptBlocksNestor"] })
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
      setIsOpen(false)
      onDeleted?.()
    },
    onError: (err: ApiError) => handleError(err),
  })

  return (
    <DialogRoot
      open={isOpen}
      onOpenChange={({ open }) => setIsOpen(open)}
    >
      {!hideTrigger && (
        <Button
          variant="ghost"
          size="sm"
          color="gray.600"
          _hover={{ color: "red.600", bg: "red.50" }}
          aria-label={t("actions.delete", "Eliminar")}
          title={t("actions.delete", "Eliminar")}
          onClick={() => setIsOpen(true)}
        >
          <FaTrash size={14} />
        </Button>
      )}

      <DialogContent maxW="md">
        <DialogHeader>
          <DialogTitle>
            {t("dialogs.deleteTitle", "Eliminar bloque")}
          </DialogTitle>
        </DialogHeader>
        <DialogBody>
          <Text>
            {t("dialogs.confirmDeletePromptBlock", {
              kind: block.kind ?? block.id,
              pattern: block.pattern ?? "default",
            })}
          </Text>
        </DialogBody>
        <DialogFooter gap={2}>
          <Button
            variant="subtle"
            colorPalette="gray"
            onClick={() => setIsOpen(false)}
            disabled={deleteMutation.isPending}
          >
            {t("actions.cancel", "Cancelar")}
          </Button>
          <Button
            variant="solid"
            colorPalette="red"
            onClick={() => deleteMutation.mutate()}
            loading={deleteMutation.isPending}
          >
            {t("actions.delete", "Eliminar")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </DialogRoot>
  )
}

export default DeletePromptBlock
