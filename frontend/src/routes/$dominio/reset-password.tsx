import { Container, Heading, Text ,Image,Box} from "@chakra-ui/react"
import { useMutation } from "@tanstack/react-query"
import { createRoute, redirect, useNavigate } from "@tanstack/react-router"

import { type SubmitHandler, useForm } from "react-hook-form"
import { FiLock } from "react-icons/fi"

import { type ApiError, LoginService, type NewPassword } from "@/client"
import { Button } from "@/components/ui/button"
import { PasswordInput } from "@/components/ui/password-input"
import { isLoggedIn } from "@/hooks/useAuth"
import useCustomToast from "@/hooks/useCustomToast"
import { confirmPasswordRules, handleError, passwordRules } from "@/utils"
import { rootRoute } from "../__root"
import { useDominio } from "@/hooks/useDominio"

interface NewPasswordForm extends NewPassword {
  confirm_password: string
}
import { useEmpresaPublica } from "@/hooks/useEmpresaPublica" 
import LogoSrc from "/assets/images/logoChatbot.svg"
  
export const DominioResetPasswordRoute = createRoute({
  path: "/$dominio/reset-password",
  getParentRoute: () => rootRoute,
  component: ResetPassword,
  beforeLoad: async ({ params }) => {
    const { dominio } = params
    if (!dominio) throw new Error("Falta el parámetro dominio en la URL")
    if (isLoggedIn()) {
      throw redirect({
        to: "/$dominio", params : { dominio },
      })
    }
  },
})

function ResetPassword() {
  const {
    register,
    handleSubmit,
    getValues,
    reset,
    formState: { errors },
  } = useForm<NewPasswordForm>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      new_password: "",
    },
  })
  const { showSuccessToast } = useCustomToast()
  const navigate = useNavigate()
  const dominio = useDominio()    
  if (!dominio) throw new Error("No se encontró el dominio en la URL")  
  const resetPassword = async (data: NewPassword) => {
    const token = new URLSearchParams(window.location.search).get("token")
    if (!token) return
    await LoginService.loginResetPassword({
      new_password: data.new_password,
      token: token,
    })
  }

  const mutation = useMutation({
    mutationFn: resetPassword,
    onSuccess: () => {
      showSuccessToast("Contraseña actualizada correctamente.")
      reset()
      navigate( {to: "/$dominio/login", params: { dominio }})
    },
    onError: (err: ApiError) => {
      handleError(err)
    },
  })

  const onSubmit: SubmitHandler<NewPasswordForm> = async (data) => {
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
        Restablecer contraseña
      </Heading>
      <Text textAlign="center">
        Introduzca su nueva contraseña y confírmela para completar el proceso.
      </Text>
      <PasswordInput
        startElement={<FiLock />}
        type="new_password"
        errors={errors}
        {...register("new_password", passwordRules())}
        placeholder="Nueva contraseña"
      />
      <PasswordInput
        startElement={<FiLock />}
        type="confirm_password"
        errors={errors}
        {...register("confirm_password", confirmPasswordRules(getValues))}
        placeholder="Confirmar contraseña"
      />
      <Button variant="solid" type="submit">
        Restablecer contraseña
      </Button>
    </Container>
  )
}
