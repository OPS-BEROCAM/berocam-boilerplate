import {
  Box,
  Button,
  Container,
  Grid,
  Input,
  Flex,
  IconButton,
  InputGroup
} from "@chakra-ui/react"
import { useEffect, useState } from "react"
import { useForm, type SubmitHandler } from "react-hook-form"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { FiEye, FiEyeOff } from "react-icons/fi"

import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { Field } from "../ui/field"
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
  smtp_host?: string
  smtp_port?: number | string
  smtp_user?: string
  smtp_password?: string
  smtp_tls?: boolean
  smtp_ssl?: boolean
  emails_from_email?: string
  emails_from_name?: string
  debug_email_copy?: string
  microsoft_client_id?: string
  microsoft_client_secret?: string
  microsoft_tenant_id?: string
}

export const EmpresaConfTecnicaForm = ({ empresa, onUpdated }: Props) => {
  const [editMode, setEditMode] = useState(false)
  const [showSecrets, setShowSecrets] = useState(false) // 👈 control para mostrar/ocultar tokens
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
      smtp_host: "",
      smtp_port: "",
      smtp_user: "",
      smtp_password: "",
      smtp_tls: false,
      smtp_ssl: false,
      emails_from_email: "",
      emails_from_name: "",
      debug_email_copy: "",
      microsoft_client_id: "",
      microsoft_client_secret: "",
      microsoft_tenant_id: "",
    },
  })

  // ✅ Cargar datos iniciales de la empresa en el formulario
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
        smtp_host: empresa.smtp_host ?? "",
        smtp_port: empresa.smtp_port ?? "",
        smtp_user: empresa.smtp_user ?? "",
        smtp_password: empresa.smtp_password ?? "",
        smtp_tls: !!empresa.smtp_tls,
        smtp_ssl: !!empresa.smtp_ssl,
        emails_from_email: empresa.emails_from_email ?? "",
        emails_from_name: empresa.emails_from_name ?? "",
        debug_email_copy: empresa.debug_email_copy ?? "",
        microsoft_client_id: empresa.microsoft_client_id ?? "",
        microsoft_client_secret: empresa.microsoft_client_secret ?? "",
        microsoft_tenant_id: empresa.microsoft_tenant_id ?? "",
      })
    }
  }, [empresa, reset])

  const toggleEdit = () => setEditMode((v) => !v)

  // ✅ Mutación para guardar cambios
  const mutation = useMutation({
    mutationFn: (data: EmpresaUpdate) =>
      EmpresasService.empresasActualizarEmpresa(empresa.id, data),
    onSuccess: (updated) => {
      showSuccessToast("Configuración Meta actualizada.")
      setEditMode(false)
      onUpdated?.(updated as unknown as EmpresaOut)
      // Refresca cache principal por dominio
      queryClient.setQueryData(["empresa", empresa.dominio], updated)
    },
    onError: handleError,
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["empresa", empresa.dominio] })
      queryClient.invalidateQueries({ queryKey: ["empresaByDominio", empresa.dominio] })
    },
  })

  // ✅ Guardar cambios
  const onSubmit: SubmitHandler<FormValues> = (data) => {
    mutation.mutate({
      whatsapp_phone_number_id: data.whatsapp_phone_number_id || null,
      whatsapp_business_account_id: data.whatsapp_business_account_id || null,
      whatsapp_access_token: data.whatsapp_access_token || null,
      facebook_page_id: data.facebook_page_id || null,
      facebook_access_token: data.facebook_access_token || null,
      instagram_account_id: data.instagram_account_id || null,
      instagram_access_token: data.instagram_access_token || null,
      smtp_host: data.smtp_host || null,
      smtp_port: data.smtp_port ? Number(data.smtp_port) : null,
      smtp_user: data.smtp_user || null,
      smtp_password: data.smtp_password || null,
      smtp_tls: data.smtp_tls ?? null,
      smtp_ssl: data.smtp_ssl ?? null,
      emails_from_email: data.emails_from_email || null,
      emails_from_name: data.emails_from_name || null,
      debug_email_copy: data.debug_email_copy || null,
      microsoft_client_id: data.microsoft_client_id || null,
      microsoft_client_secret: data.microsoft_client_secret || null,
      microsoft_tenant_id: data.microsoft_tenant_id || null,
    } as EmpresaUpdate)
  }

  const onCancel = () => {
    reset()
    toggleEdit()
  }

  // 🔹 Función auxiliar para renderizar inputs de texto
  const renderTextInput = (name: keyof FormValues, label: string) => (
    <Field label={label}>
      <Input {...register(name)} type="text" readOnly={!editMode} />
    </Field>
  )

  // 🔹 Función auxiliar para renderizar inputs de token con botón de mostrar/ocultar
  const renderTokenInput = (name: keyof FormValues, label: string) => (
    <Field label={label}>
      <InputGroup
        endElement={
        <IconButton
          size="sm"
          variant="ghost"
          aria-label={showSecrets ? "Ocultar" : "Mostrar"}
          onClick={() => setShowSecrets((v) => !v)}
        >
          {showSecrets ? <FiEyeOff /> : <FiEye />}
        </IconButton>
        }
      >
        <Input
          {...register(name)}
          type={editMode && showSecrets ? "text" : "password"}
          readOnly={!editMode}
        />
      </InputGroup>
    </Field>
  )

  return (
    <Container maxW="full" py={2} h="100%" overflowY="auto">
      <Box as="form" onSubmit={handleSubmit(onSubmit)}>
        <Grid
          templateColumns={{
            base: "1fr",
            md: "repeat(2, minmax(0, 1fr))",
            lg: "repeat(3, minmax(0, 1fr))",
          }}
          gap={4}
          mt={2}
        >
          {renderTextInput("whatsapp_phone_number_id", "WhatsApp Phone Number ID")}
          {renderTextInput("whatsapp_business_account_id", "WhatsApp Business Account ID")}
          {renderTokenInput("whatsapp_access_token", "WhatsApp Access Token")}

          {renderTextInput("facebook_page_id", "Facebook Page ID")}
          {renderTokenInput("facebook_access_token", "Facebook Access Token")}

          {renderTextInput("instagram_account_id", "Instagram Account ID")}
          {renderTokenInput("instagram_access_token", "Instagram Access Token")}

          {renderTextInput("smtp_host", "SMTP Host")}
          <Field label="SMTP Port">
            <Input
              {...register("smtp_port")}
              type="number"
              readOnly={!editMode}
              min={1}
            />
          </Field>
          {renderTextInput("smtp_user", "SMTP User")}
          {renderTokenInput("smtp_password", "SMTP Password")}

          <Field label="TLS">
            <input
              type="checkbox"
              {...register("smtp_tls")}
              disabled={!editMode}
              style={{ transform: "scale(1.2)" }}
            />
          </Field>
          <Field label="SSL">
            <input
              type="checkbox"
              {...register("smtp_ssl")}
              disabled={!editMode}
              style={{ transform: "scale(1.2)" }}
            />
          </Field>

          {renderTextInput("emails_from_email", "From (Email)")}
          {renderTextInput("emails_from_name", "From (Nombre)")}
          {renderTextInput("debug_email_copy", "Debug email copy")}
          {renderTextInput("microsoft_client_id", "Microsoft Client ID")}
          {renderTokenInput("microsoft_client_secret", "Microsoft Client Secret")}
          {renderTextInput("microsoft_tenant_id", "Microsoft Tenant ID")}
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
            <Button
              variant="subtle"
              colorScheme="gray"
              onClick={onCancel}
              disabled={isSubmitting}
            >
              Cancelar
            </Button>
          )}
        </Flex>
      </Box>
    </Container>
  )
}
