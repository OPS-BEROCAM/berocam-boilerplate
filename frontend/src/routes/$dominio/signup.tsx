import { Container, Flex, Image, Input, Text, Box } from "@chakra-ui/react"
import { Link as RouterLink, redirect, createRoute, useNavigate } from "@tanstack/react-router"
import { type SubmitHandler, useForm } from "react-hook-form"
import { FiLock, FiUser } from "react-icons/fi"
import type { UserRegister } from "@/client"
import { Button } from "@/components/ui/button"
import { Field } from "@/components/ui/field"
import { InputGroup } from "@/components/ui/input-group"
import { PasswordInput } from "@/components/ui/password-input"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { confirmPasswordRules, emailPattern, passwordRules } from "@/utils"
import { useEmpresaPublica } from "@/hooks/useEmpresaPublica"
import { useEffect } from "react"
import LogoSrc from "/assets/images/logoChatbot.svg"

import { rootRoute } from "../__root"

interface UserRegisterForm extends UserRegister {
  confirm_password: string
  nombre: string
  primer_apellido: string
  segundo_apellido?: string // <-- ahora opcional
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
    watch,
    trigger,
    formState: { errors, isSubmitting, isValid },
    reset,
  } = useForm<UserRegisterForm>({
    mode: "onChange",           // <-- como en AddUser (reactivo)
    reValidateMode: "onChange", // <-- revalida en cada cambio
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

  // Revalida confirm_password cuando cambia password (sin tabular)
  const pwd = watch("password")
  useEffect(() => {
    if (pwd !== undefined) {
      void trigger("confirm_password")
    }
  }, [pwd, trigger])

  const dominio = window.location.pathname.split("/")[1]
  const navigate = useNavigate()

  const onSubmit: SubmitHandler<UserRegisterForm> = (data) => {
    signUpMutation.mutate(
      {
        email: data.email,
        password: data.password,
        nombre: data.nombre,
        apellido_1: data.primer_apellido,
        apellido_2: data.segundo_apellido, // opcional
      },
      {
        onSuccess: () => {
          reset()
          navigate({ to: "/$dominio/login", params: { dominio } })
        },
      }
    )
  }

  const { data: empresa, isLoading, isFetching } = useEmpresaPublica()
  const apiBase = import.meta.env.VITE_API_URL
  const loading = !empresa && (isLoading || isFetching)

  const logoSrc = empresa?.logo_url
    ? `${apiBase}/api/v1/${empresa.dominio}/media/file/${encodeURIComponent(empresa.logo_url)}`
    : undefined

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
            alt={`Logo ${empresa?.nombre ?? ""}`}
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
              {...register("nombre", {
                required: "Introduzca su nombre",
                minLength: { value: 2, message: "Mínimo 2 caracteres" },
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
              {...register("primer_apellido", {
                required: "Introduzca su primer apellido",
                minLength: { value: 2, message: "Mínimo 2 caracteres" },
              })}
              placeholder="Primer apellido"
              type="text"
            />
          </InputGroup>
        </Field>

        {/* Segundo apellido OPCIONAL (sin required, sin minLength obligatorio) */}
        <Field
          invalid={!!errors.segundo_apellido}
          errorText={errors.segundo_apellido?.message}
        >
          <InputGroup w="100%" startElement={<FiUser />}>
            <Input
              id="segundo_apellido"
              {...register("segundo_apellido")}
              placeholder="Segundo apellido (opcional)"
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
              inputMode="email"
              autoComplete="email"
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
          type="password" // <-- no "confirm_password"; es un input de tipo password
          startElement={<FiLock />}
          {...register("confirm_password", confirmPasswordRules(getValues))}
          placeholder="Confirme la contraseña"
          errors={errors}
        />

        <Button
          variant="solid"
          type="submit"
          loading={isSubmitting || signUpMutation.isPending}
          disabled={!isValid || isSubmitting || signUpMutation.isPending}>
          Registrarse
        </Button>

        <Text>
          ¿Ya tiene cuenta?{" "}
          <RouterLink to="/$dominio/login" params={{ dominio }} className="main-link">
            Acceda
          </RouterLink>
        </Text>
      </Container>
    </Flex>
  )
}

export default SignUp



