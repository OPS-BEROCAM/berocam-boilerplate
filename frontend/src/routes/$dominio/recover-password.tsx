import { Container, Heading, Input, Text,Box,Image } from "@chakra-ui/react"
import { useMutation } from "@tanstack/react-query"
import { createRoute, redirect } from "@tanstack/react-router"
import { type SubmitHandler, useForm } from "react-hook-form"
import { FiMail } from "react-icons/fi"

import { type ApiError, LoginService } from "@/client"
import { Button } from "@/components/ui/button"
import { Field } from "@/components/ui/field"
import { InputGroup } from "@/components/ui/input-group"
import { isLoggedIn } from "@/hooks/useAuth"
import useCustomToast from "@/hooks/useCustomToast"
import { emailPattern, handleError } from "@/utils"
import { rootRoute } from "../__root"

interface FormData {
  email: string
}
import { useEmpresaPublica } from "@/hooks/useEmpresaPublica" 
import LogoSrc from "/assets/images/logoChatbot.svg"

export const DominioRecoverPasswordRoute = createRoute({
  path: "/$dominio/recover-password",
  getParentRoute: () => rootRoute,
  component: RecoverPassword,
  beforeLoad: async () => {
    if (isLoggedIn()) {
      throw redirect({
        to: "/",
      })
    }
  },
})

function RecoverPassword() {
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<FormData>()
  const { showSuccessToast } = useCustomToast()

  const recoverPassword = async (data: FormData) => {
    await LoginService.loginRecoverPassword(data.email)
  }

  const mutation = useMutation({
    mutationFn: recoverPassword,
    onSuccess: () => {
      showSuccessToast("Correo de recuperación de contraseña enviado correctamente.")
      reset()
    },
    onError: (err: ApiError) => {
      handleError(err)
    },
  })

  const onSubmit: SubmitHandler<FormData> = async (data) => {
    mutation.mutate(data)
  }
  const { data: empresa ,isLoading,isFetching} = useEmpresaPublica();
      const apiBase = import.meta.env.VITE_API_URL;
        // ¿Sigue cargando?
      const loading = !empresa && (isLoading || isFetching);
    
      const logoSrc = empresa?.logo_url
      ? `${apiBase}/api/v1/${empresa.dominio}/media/file/${encodeURIComponent(empresa.logo_url)}`
      : undefined;
      
  return (
    <Container
      as="form"
      onSubmit={handleSubmit(onSubmit)}
      h="100vh"
      maxW="sm"
      alignItems="stretch"
      justifyContent="center"
      gap={4}
      centerContent
    >
      {loading ? (
        <Box w="16rem" h="6rem" rounded="md" bg="gray.100" mb={4} />
      ) : (
        <Image
          src={logoSrc ?? LogoSrc} // fallback SOLO si no hay logo en backend
          alt={`Logo ${empresa?.nombre ?? ''}`}
          height="auto"
          maxW="2xs"
          alignSelf="center"
          mb={4}
        />
      )}
      <Heading size="xl" color="ui.main" textAlign="center" mb={2}>
        Recuperación de contraseña
      </Heading>
      <Text textAlign="center">
        Se enviará un correo electrónico de recuperación a la cuenta registrada.
      </Text>
      <Field invalid={!!errors.email} errorText={errors.email?.message}>
        <InputGroup w="100%" startElement={<FiMail />}>
          <Input
            id="email"
            {...register("email", {
              required: "El correo electrónico es obligatorio",
              pattern: {
                value: emailPattern.value,
                message: "Introduzca un correo electrónico válido",
              },
            })}
            placeholder="Correo electrónico"
            type="email"
          />
        </InputGroup>
      </Field>
      <Button variant="solid" type="submit" loading={isSubmitting}>
        Continuar
      </Button>
    </Container>
  )
}

