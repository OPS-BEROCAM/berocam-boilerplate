import { useMutation, useQueryClient } from "@tanstack/react-query"
import { type SubmitHandler, useForm } from "react-hook-form"

import {
  Button,
  DialogActionTrigger,
  DialogTitle,
  Input,
  Text,
  VStack,
} from "@chakra-ui/react"
import { useState } from "react"

import {  HelpRequestCreate, HelpRequestsService } from "@/client"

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
 } from "../ui/dialog"
import { Field } from "../ui/field"

const AddHelpRequest = () => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isValid, isSubmitting },
  } = useForm<HelpRequestCreate>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      kind: HelpRequestCreate.kind.USER_REQUEST,
      summary: "",
    },
  })

  /*
  export type HelpRequestCreate = {
      session_id: string;
      user_id?: (string | null);
      summary: string;
      kind: HelpRequestCreate.kind;
      empresa_id: string;
  };
  export namespace HelpRequestCreate {
      export enum kind {
          USER_REQUEST = 'user_request',
          BOT_ISSUE = 'bot_issue',
      }
  }*/
  const mutation = useMutation({
    mutationFn: (data: HelpRequestCreate) =>
      HelpRequestsService.helpRequestsCreateHelpRequest(
       data),
    onSuccess: () => {
      showSuccessToast("Solicitud de ayuda creada correctamente.")
      reset()
      setIsOpen(false)
    },
    onError: (err: ApiError) => {
      handleError(err)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["items"] })
    },
  })

  const onSubmit: SubmitHandler<HelpRequestCreate> = (data) => {
    mutation.mutate(data)
  }

  return (
    <DialogRoot
      size={{ base: "xs", md: "md" }}
      placement="center"
      open={isOpen}
      onOpenChange={({ open }) => setIsOpen(open)}
    >
     
      <DialogContent>
        <form onSubmit={handleSubmit(onSubmit)}>
          <DialogHeader>
            <DialogTitle>Añadir Solicitud de Ayuda</DialogTitle>
          </DialogHeader>
          <DialogBody>
            <Text mb={4}>Completar los detalles.</Text>
            <VStack gap={4}>
              <Field
                required
                invalid={!!errors.kind}
                errorText={errors.kind?.message}
                label="Categoría"
              >
                <Input
                  id="summary"
                  {...register("summary", {
                    required: "Se requiere el texto de la ayuda.",
                  })}
                  placeholder="Resumen"
                  type="text"
                />
              </Field>
 
 
            </VStack>
          </DialogBody>

          <DialogFooter gap={2}>
            <DialogActionTrigger asChild>
              <Button
                variant="subtle"
                colorPalette="gray"
                disabled={isSubmitting}
              >
                Cancel
              </Button>
            </DialogActionTrigger>
            <Button
              variant="solid"
              type="submit"
              disabled={!isValid}
              loading={isSubmitting}
            >
              Save
            </Button>
          </DialogFooter>
        </form>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

export default AddHelpRequest