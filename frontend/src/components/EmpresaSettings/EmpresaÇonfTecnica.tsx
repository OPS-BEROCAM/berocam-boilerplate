import {
  Box,
  Button,
  Container,
  Grid,
  GridItem,
  Input,
  Flex
} from "@chakra-ui/react"
import { useEffect, useState } from "react"
import { useForm, type SubmitHandler } from "react-hook-form"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { Field } from "../ui/field"
// Ajusta tipos/servicio al SDK real
import type { EmpresaOut, EmpresaUpdate } from "@/client"
import { EmpresasService } from "@/client"

type Props = {
  empresa: EmpresaOut
  onUpdated?: (e: EmpresaOut) => void
}

type FormValues = {
  whatsapp_phone_number_id?: string
  whatsapp_business_account_id?: string
  whatsapp_access_token?: string
  facebook_page_id?: string
  facebook_access_token?: string
  instagram_account_id?: string
  instagram_access_token?: string
}

export const EmpresaConfTecnicaForm = ({ empresa, onUpdated }: Props) => {
  const [editMode, setEditMode] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  const {
    register,
    handleSubmit,
    reset,
    formState: { isSubmitting, isDirty },
  } = useForm<FormValues>({
    mode: "onBlur",
    defaultValues: {
      whatsapp_phone_number_id: "",
      whatsapp_business_account_id: "",
      whatsapp_access_token: "",
      facebook_page_id: "",
      facebook_access_token: "",
      instagram_account_id: "",
      instagram_access_token: "",
    },
  })

  useEffect(() => {
    if (empresa) {
      reset({
        whatsapp_phone_number_id: empresa.whatsapp_phone_number_id ?? "",
        whatsapp_business_account_id: empresa.whatsapp_business_account_id ?? "",
        whatsapp_access_token: empresa.whatsapp_access_token ?? "",
        facebook_page_id: empresa.facebook_page_id ?? "",
        facebook_access_token: empresa.facebook_access_token ?? "",
        instagram_account_id: empresa.instagram_account_id ?? "",
        instagram_access_token: empresa.instagram_access_token ?? "",
      })
    }
  }, [empresa, reset])

  const toggleEdit = () => setEditMode((v) => !v)

  const mutation = useMutation({
    mutationFn: (data: EmpresaUpdate) =>
      EmpresasService.empresasActualizarEmpresa(
        empresa.id,
         data),
    onSuccess: (updated) => {
      showSuccessToast("Configuración Meta actualizada.")
      setEditMode(false)
      onUpdated?.(updated as unknown as EmpresaOut)
    },
    onError: handleError,
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["empresa", empresa.id] })
      queryClient.invalidateQueries({ queryKey: ["empresaByDominio", empresa.dominio] })
    },
  })

  const onSubmit: SubmitHandler<FormValues> = (data) => {
    mutation.mutate({
      whatsapp_phone_number_id: data.whatsapp_phone_number_id || null,
      whatsapp_business_account_id: data.whatsapp_business_account_id || null,
      whatsapp_access_token: data.whatsapp_access_token || null,
      facebook_page_id: data.facebook_page_id || null,
      facebook_access_token: data.facebook_access_token || null,
      instagram_account_id: data.instagram_account_id || null,
      instagram_access_token: data.instagram_access_token || null,
    } as EmpresaUpdate)
  }

  const onCancel = () => {
    reset()
    toggleEdit()
  }

  return (
    <Container maxW="full" py={2}>
      <Box as="form" onSubmit={handleSubmit(onSubmit)}>
        <Grid templateColumns={{ base: "1fr", md: "1fr 1fr" }} gap={4} mt={2}>
          <GridItem>
            <Field label="WhatsApp Phone Number ID">
              <Input {...register("whatsapp_phone_number_id")} type="text" readOnly={!editMode} />
            </Field>
          </GridItem>
          <GridItem>
            <Field label="WhatsApp Business Account ID">
              <Input {...register("whatsapp_business_account_id")} type="text" readOnly={!editMode} />
            </Field>
          </GridItem>
          <GridItem>
            <Field label="WhatsApp Access Token">
              <Input {...register("whatsapp_access_token")} type="password" readOnly={!editMode} />
            </Field>
          </GridItem>

          <GridItem>
            <Field label="Facebook Page ID">
              <Input {...register("facebook_page_id")} type="text" readOnly={!editMode} />
            </Field>
          </GridItem>
          <GridItem>
            <Field label="Facebook Access Token">
              <Input {...register("facebook_access_token")} type="password" readOnly={!editMode} />
            </Field>
          </GridItem>

          <GridItem>
            <Field label="Instagram Account ID">
              <Input {...register("instagram_account_id")} type="text" readOnly={!editMode} />
            </Field>
          </GridItem>
          <GridItem>
            <Field label="Instagram Access Token">
              <Input {...register("instagram_access_token")} type="password" readOnly={!editMode} />
            </Field>
          </GridItem>
        </Grid>

        <Flex mt={4} gap={3}>
          <Button
            variant="solid"
            onClick={toggleEdit}
            type={editMode ? "button" : "submit"}
            loading={editMode ? isSubmitting : false}
            disabled={editMode ? !isDirty : false}
          >
            {editMode ? "Guardar" : "Editar"}
          </Button>
          {editMode && (
            <Button variant="subtle" colorScheme="gray" onClick={onCancel} disabled={isSubmitting}>
              Cancelar
            </Button>
          )}
        </Flex>
      </Box>
    </Container>
  )
}
