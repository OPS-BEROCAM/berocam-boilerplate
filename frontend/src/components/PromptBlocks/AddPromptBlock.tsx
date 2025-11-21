// components/PromptBlocks/AddPromptBlock.tsx
import { useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { type SubmitHandler, useForm } from "react-hook-form"

import {
  Button,
  DialogActionTrigger,
  DialogTitle,
  Input,
  Text,
  Textarea,
  VStack,
  Box,
} from "@chakra-ui/react"

import { PromptBlocksService } from "@/client"
import type { PromptBlockCreate } from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import {
  DialogBody,
  DialogCloseTrigger,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogRoot,
} from "@/components/ui/dialog"
import { Field } from "@/components/ui/field"
import { Checkbox } from "@/components/ui/checkbox"
import { useTranslation } from "react-i18next"

/* Kinds permitidos */
const KIND_IDS = [
  "system_core",
  "style",
  "tactical",
  "service_catalog",
  "tools_catalog",
  "system_extra",
] as const

type KindId = (typeof KIND_IDS)[number]
type KindEnum = PromptBlockCreate["kind"]

const isKindId = (v: unknown): v is KindId =>
  typeof v === "string" && KIND_IDS.includes(v as KindId)

type FormValues = {
  kind: string
  locale?: string | null
  version_name?: string | null
  version_comment?: string | null
  content: string
}

const AddPromptBlock = () => {
  const { t } = useTranslation("promptBlocks")

  const [isOpen, setIsOpen] = useState(false)
  const [isActive, setIsActive] = useState(true)

  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors, isValid, isSubmitting },
  } = useForm<FormValues>({
    mode: "onChange",
    criteriaMode: "all",
    defaultValues: {
      kind: "system_core",
      locale: "",
      version_name: "",
      version_comment: "",
      content: "",
    },
  })

  const mutation = useMutation({
    mutationFn: (payload: PromptBlockCreate) =>
      PromptBlocksService.promptBlocksCreatePromptBlock(payload, true),
    onSuccess: () => {
      showSuccessToast(t("promptBlocks.add.toastCreated"))
      queryClient.invalidateQueries({ queryKey: ["promptBlocks"] })
      reset()
      setIsActive(true)
      setIsOpen(false)
    },
    onError: (err: ApiError) => {
      handleError(err)
    },
  })

  const onSubmit: SubmitHandler<FormValues> = (data) => {
    const rawKind = (data.kind ?? "").trim()
    const locale = (data.locale ?? "").toString().trim()
    const version_name = (data.version_name ?? "").toString().trim()
    const version_comment = (data.version_comment ?? "").toString().trim()

    const kind = (isKindId(rawKind) ? rawKind : "system_core") as KindEnum

    const payload: PromptBlockCreate = {
      empresa_id: null,
      kind,
      locale: locale || null,
      version_name: version_name || null,
      version_comment: version_comment || null,
      content: data.content,
      is_active: isActive,
    }

    mutation.mutate(payload)
  }

  const contentLen = (watch("content") ?? "").length

  return (
    <DialogRoot
      size={{ base: "xs", md: "lg" }}
      placement="center"
      open={isOpen}
      onOpenChange={({ open }) => setIsOpen(open)}
    >
      <DialogActionTrigger asChild>
        <Button
          alignSelf="flex-start"
          size="sm"
          variant="solid"
          onClick={() => setIsOpen(true)}
        >
          {t("promptBlocks.add.buttonNew")}
        </Button>
      </DialogActionTrigger>

      <DialogContent>
        <form onSubmit={handleSubmit(onSubmit)} noValidate>
          <DialogHeader>
            <DialogTitle>
              {t("promptBlocks.add.modalTitle")}
            </DialogTitle>
          </DialogHeader>

          <DialogBody>
            <Text mb={3} fontSize="sm" color="gray.600">
              {t("promptBlocks.add.description")}
            </Text>

            <VStack gap={4} align="stretch">
              {/* KIND → select cerrado */}
              <Field
                required
                invalid={!!errors.kind}
                errorText={errors.kind?.toString()}
                label={t("promptBlocks.add.fields.kind")}
              >
                <Box
                  as="select"
                  {...register("kind", {
                    required: t("promptBlocks.add.validations.kindRequired"),
                    validate: (v) =>
                      isKindId(v) ||
                      t("promptBlocks.add.validations.kindInvalid"),
                  })}
                  style={{
                    width: "100%",
                    padding: "6px 8px",
                    borderRadius: "4px",
                    border: "1px solid var(--chakra-colors-gray-200)",
                    fontSize: "0.875rem",
                  }}
                >
                  <option value="system_core">
                    {t("promptBlocks.kind.system_core")}
                  </option>
                  <option value="style">
                    {t("promptBlocks.kind.style")}
                  </option>
                  <option value="tactical">
                    {t("promptBlocks.kind.tactical")}
                  </option>
                  <option value="service_catalog">
                    {t("promptBlocks.kind.service_catalog")}
                  </option>
                  <option value="tools_catalog">
                    {t("promptBlocks.kind.tools_catalog")}
                  </option>
                  <option value="system_extra">
                    {t("promptBlocks.kind.system_extra")}
                  </option>
                </Box>
              </Field>

              <Field
                label={t("promptBlocks.add.fields.locale")}
                invalid={!!errors.locale}
              >
                <Input
                  size="sm"
                  placeholder={t(
                    "promptBlocks.add.fields.localePlaceholder",
                  )}
                  {...register("locale")}
                />
              </Field>

              <Field
                label={t("promptBlocks.add.fields.versionName")}
                invalid={!!errors.version_name}
                errorText={errors.version_name?.toString()}
              >
                <Input
                  size="sm"
                  placeholder={t(
                    "promptBlocks.add.fields.versionNamePlaceholder",
                  )}
                  {...register("version_name")}
                />
              </Field>

              <Field
                label={t("promptBlocks.add.fields.versionComment")}
                invalid={!!errors.version_comment}
                errorText={errors.version_comment?.toString()}
              >
                <Textarea
                  rows={2}
                  placeholder={t(
                    "promptBlocks.add.fields.versionCommentPlaceholder",
                  )}
                  {...register("version_comment")}
                />
              </Field>

              <Field
                required
                label={t("promptBlocks.add.fields.contentWithCount", {
                  count: contentLen,
                })}
                invalid={!!errors.content}
                errorText={errors.content?.message}
              >
                <Textarea
                  rows={10}
                  placeholder={t(
                    "promptBlocks.add.fields.contentPlaceholder",
                  )}
                  {...register("content", {
                    required: t(
                      "promptBlocks.add.validations.contentRequired",
                    ),
                    validate: (v) =>
                      (v?.trim()?.length ?? 0) > 0 ||
                      t("promptBlocks.add.validations.contentEmpty"),
                  })}
                />
              </Field>

              <Checkbox
                checked={isActive}
                onCheckedChange={(checked) => setIsActive(!!checked)}
              >
                {t("promptBlocks.add.fields.active")}
              </Checkbox>
            </VStack>
          </DialogBody>

          <DialogFooter gap={2}>
            <DialogActionTrigger asChild>
              <Button
                variant="subtle"
                colorPalette="gray"
                disabled={isSubmitting}
              >
                {t("promptBlocks.add.buttons.cancel")}
              </Button>
            </DialogActionTrigger>
            <Button
              variant="solid"
              type="submit"
              disabled={!isValid || isSubmitting}
              loading={isSubmitting || mutation.isPending}
            >
              {t("promptBlocks.add.buttons.save")}
            </Button>
          </DialogFooter>
        </form>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

export default AddPromptBlock
