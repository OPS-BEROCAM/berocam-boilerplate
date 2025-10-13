import { Container, Image, Input, Text,Box } from "@chakra-ui/react"
import {
  Link as RouterLink,
  createRoute,
  redirect,
} from "@tanstack/react-router"
import { type SubmitHandler, useForm } from "react-hook-form"
import { FiLock, FiMail } from "react-icons/fi"
 

import type { Body_loginAccessToken as AccessToken } from "@/client"
import { Button } from "@/components/ui/button"
import { Field } from "@/components/ui/field"
import { InputGroup } from "@/components/ui/input-group"
import { PasswordInput } from "@/components/ui/password-input"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { isCliente } from "@/utils/authz"
import {useDominio} from "@/hooks/useDominio"
import { useEmpresaPublica } from "@/hooks/useEmpresaPublica" 
import LogoSrc from "/assets/images/logoChatbot.svg"

import { emailPattern, passwordRules } from "@/utils"
import { rootRoute } from "../__root" // Asegúrate de que el path es correcto
 


 
 
export const DominioLoginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/$dominio/login",
  component: Login,
  beforeLoad: async ({ params }) => {
    const { dominio } = params
    if (!dominio) {
      throw new Error("Falta el parámetro dominio en la URL")
    }

    if (isLoggedIn()) {
      if (isCliente()){
        throw redirect({
          to: "/$dominio",
          params: { dominio },
        })
      } else {
        throw redirect({
          to: "/$dominio/planning/dashboard",
          params: { dominio },
        })
      }
    }
    // si NO está logado, se queda en la página de login
  },
})
 

function Login() {
  const  dominio  = useDominio()
  if (!dominio) throw new Error("No se encontró el dominio en la URL")
  const { loginMutation, error, resetError } = useAuth()
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AccessToken>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      username: "",
      password: "",
    },
  })

  const onSubmit: SubmitHandler<AccessToken> = async (data) => {
    if (isSubmitting) return

    resetError()

    try {
      await loginMutation.mutateAsync(data)
    } catch {
      // error ya manejado por useAuth
    }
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
      <Field
        invalid={!!errors.username}
        errorText={errors.username?.message || !!error}
      >
        <InputGroup w="100%" startElement={<FiMail />}>
          <Input
            id="username"
            {...register("username", {
              required: "Se requiere un correo electrónico",
              pattern: {
                value: emailPattern.value,
                message: "Introduzca un correo electrónico válido",
              },
            })}
            placeholder="Dirección de correo electrónico"
            type="email"
          />
        </InputGroup>
      </Field>
      <PasswordInput
        type="password"
        startElement={<FiLock />}
        {...register("password", passwordRules())}
        placeholder="Contraseña"
        errors={errors}
      />
      <RouterLink to="/$dominio/recover-password" params ={{dominio}} className="main-link">
        ¿Ha olvidado su contraseña?
      </RouterLink>
      <Button variant="solid" type="submit" loading={isSubmitting} size="md">
        Iniciar sesión
      </Button>
      <Box w="100%">
  <Text>
    ¿No tiene cuenta?{" "}
    <RouterLink to="/$dominio/signup" params={{ dominio }} className="main-link">
      Regístrese aquí
    </RouterLink>
  </Text>

  {/* Versión, alineada a la izquierda */}
  <Text fontSize="xs" color="gray.500" mt={1}>
    v1.0.4
  </Text>
</Box>
    </Container>
  )
}

