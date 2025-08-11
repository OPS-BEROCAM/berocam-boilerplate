import { Container, Flex, Image, Input, Text,Box } from "@chakra-ui/react"
import { Link as RouterLink, redirect, createRoute } from "@tanstack/react-router"
import { type SubmitHandler, useForm } from "react-hook-form"
import { FiLock, FiUser } from "react-icons/fi"
import { useNavigate } from "@tanstack/react-router"
import type { UserRegister } from "@/client"
import { Button } from "@/components/ui/button"
import { Field } from "@/components/ui/field"
import { InputGroup } from "@/components/ui/input-group"
import { PasswordInput } from "@/components/ui/password-input"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { confirmPasswordRules, emailPattern, passwordRules } from "@/utils"
import { useEmpresaPublica } from "@/hooks/useEmpresaPublica" 
import LogoSrc from "/assets/images/logoChatbot.svg"

import { rootRoute } from "../__root"

interface UserRegisterForm extends UserRegister {
  confirm_password: string
  nombre: string
  primer_apellido: string
  segundo_apellido: string
}

export const DominioSignupRoute = createRoute({
  path: "/$dominio/signup",
  getParentRoute: () => rootRoute,
  beforeLoad: async () => {
    if (isLoggedIn()) {
      throw redirect({ to: "/" })
    }
  },
  component: SignUp,
})

function SignUp() {
  const { signUpMutation } = useAuth()
  const {
    register,
    handleSubmit,
    getValues,
    formState: { errors, isSubmitting },
  } = useForm<UserRegisterForm>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      email: "",
      password: "",
      confirm_password: "",
      nombre: "",
      primer_apellido: "",
      segundo_apellido: "",
    },
  })



  const dominio = window.location.pathname.split("/")[1]
  const navigate = useNavigate()

  const onSubmit: SubmitHandler<UserRegisterForm> = (data) => {
    signUpMutation.mutate({
      email: data.email,
      password: data.password,
      nombre: data.nombre,
      apellido_1: data.primer_apellido,
      apellido_2: data.segundo_apellido,
    },{
    onSuccess: () => {
      navigate({ to: "/$dominio/login", params: { dominio } } )
    },
  },)
  }

   const { data: empresa ,isLoading,isFetching} = useEmpresaPublica();
    const apiBase = import.meta.env.VITE_API_URL;
      // ¿Sigue cargando?
    const loading = !empresa && (isLoading || isFetching);
  
    const logoSrc = empresa?.logo_url
    ? `${apiBase}/api/v1/${empresa.dominio}/media/file/${encodeURIComponent(empresa.logo_url)}`
    : undefined;

  return (
    <Flex flexDir={{ base: "column", md: "row" }} justify="center" h="100vh">
      <Container
        as="form"
        onSubmit={handleSubmit(onSubmit)}
        maxW="lg"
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

        <Field invalid={!!errors.nombre} errorText={errors.nombre?.message}>
          <InputGroup w="100%" startElement={<FiUser />}>
            <Input
              id="nombre"
              minLength={2}
              {...register("nombre", {
                required: "Introduzca su nombre",
              })}
              placeholder="Nombre"
              type="text"
            />
          </InputGroup>
        </Field>

        <Field
          invalid={!!errors.primer_apellido}
          errorText={errors.primer_apellido?.message}
        >
          <InputGroup w="100%" startElement={<FiUser />}>
            <Input
              id="primer_apellido"
              minLength={2}
              {...register("primer_apellido", {
                required: "Introduzca su primer apellido",
              })}
              placeholder="Primer apellido"
              type="text"
            />
          </InputGroup>
        </Field>

        <Field
          invalid={!!errors.segundo_apellido}
          errorText={errors.segundo_apellido?.message}
        >
          <InputGroup w="100%" startElement={<FiUser />}>
            <Input
              id="segundo_apellido"
              minLength={2}
              {...register("segundo_apellido", {
                required: "Introduzca su segundo apellido",
              })}
              placeholder="Segundo apellido"
              type="text"
            />
          </InputGroup>
        </Field>

        <Field invalid={!!errors.email} errorText={errors.email?.message}>
          <InputGroup w="100%" startElement={<FiUser />}>
            <Input
              id="email"
              {...register("email", {
                required: "Introduzca un correo electrónico",
                pattern: emailPattern,
              })}
              placeholder="Correo electrónico"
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
        <PasswordInput
          type="confirm_password"
          startElement={<FiLock />}
          {...register("confirm_password", confirmPasswordRules(getValues))}
          placeholder="Confirme la contraseña"
          errors={errors}
        />

        <Button variant="solid" type="submit" loading={isSubmitting}>
          Registrarse
        </Button>

        <Text>
          ¿Ya tiene cuenta?{" "}
          <RouterLink to="/$dominio/login" params ={{dominio}} className="main-link">
            Acceda
          </RouterLink>
        </Text>
      </Container>
    </Flex>
  )
}


