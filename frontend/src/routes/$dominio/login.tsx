import {
  Container,
  Image,
  Input,
  Text,
  Box,
  HStack,
  NativeSelect,
} from "@chakra-ui/react"
import {
  Link as RouterLink,
  createRoute,
  redirect,
} from "@tanstack/react-router"
import { type SubmitHandler, useForm } from "react-hook-form"
import { FiLock, FiMail } from "react-icons/fi"
import { useTranslation } from "react-i18next"

import type { Body_loginAccessToken as AccessToken } from "@/client"
import { Button } from "@/components/ui/button"
import { Field } from "@/components/ui/field"
import { InputGroup } from "@/components/ui/input-group"
import { PasswordInput } from "@/components/ui/password-input"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { isCliente } from "@/utils/authz"
import { useDominio } from "@/hooks/useDominio"
import { useEmpresaPublica } from "@/hooks/useEmpresaPublica"
import LogoSrc from "/assets/images/logoChatbot.svg"

import { emailPattern, passwordRules } from "@/utils"
import { rootRoute } from "../__root"
import { SUPPORTED_LANGS } from "@/i18n"

type SupportedLang = (typeof SUPPORTED_LANGS)[number]

/* ------------ Selector público de idioma (login anónimo) ------------ */

function PublicLanguageSelector() {
  const { i18n } = useTranslation()

  const current = (i18n.language || "es").slice(0, 2) as SupportedLang

  const handleChange = (lang: SupportedLang) => {
    i18n.changeLanguage(lang)
    if (typeof window !== "undefined") {
      window.localStorage.setItem("ui_lang", lang)
    }
  }

  const LABELS: Record<SupportedLang, string> = {
    es: "Español",
    en: "English",
    fr: "Français",
  }

  return (
    <HStack
      position="absolute"
      top={4}
      right={4}
    >
      <NativeSelect.Root size="sm">
        <NativeSelect.Field
          value={current}
          onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
            handleChange(e.target.value as SupportedLang)
          }
        >
          {SUPPORTED_LANGS.map((lng) => (
            <option key={lng} value={lng}>
              {LABELS[lng]}
            </option>
          ))}
        </NativeSelect.Field>
        <NativeSelect.Indicator />
      </NativeSelect.Root>
    </HStack>
  )
}

/* --------------------------- Ruta de login --------------------------- */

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
      if (isCliente()) {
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
  const { t } = useTranslation("$dominio")
  const dominio = useDominio()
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

  const { data: empresa, isLoading, isFetching } = useEmpresaPublica()
  const apiBase = import.meta.env.VITE_API_URL
  const loading = !empresa && (isLoading || isFetching)

  const logoSrc = empresa?.logo_url
    ? `${apiBase}/api/v1/${empresa.dominio}/media/file/${encodeURIComponent(
        empresa.logo_url,
      )}`
    : undefined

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
      position="relative"  // 👈 necesario para que el selector absoluto funcione
    >
      {/* selector de idioma arriba a la derecha */}
      <PublicLanguageSelector />

      {loading ? (
        <Box w="16rem" h="6rem" rounded="md" bg="gray.100" mb={4} />
      ) : (
        <Image
          src={logoSrc ?? LogoSrc}
          alt={`Logo ${empresa?.nombre ?? ""}`}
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
              required: t(
                "login.emailRequired",
                "Se requiere un correo electrónico",
              ),
              pattern: {
                value: emailPattern.value,
                message: t(
                  "login.emailInvalid",
                  "Introduzca un correo electrónico válido",
                ),
              },
            })}
            placeholder={t(
              "login.emailPlaceholder",
              "Dirección de correo electrónico",
            )}
            type="email"
          />
        </InputGroup>
      </Field>

      <PasswordInput
        type="password"
        startElement={<FiLock />}
        {...register("password", passwordRules())}
        placeholder={t("login.passwordPlaceholder", "Contraseña")}
        errors={errors}
      />

      <RouterLink
        to="/$dominio/recover-password"
        params={{ dominio }}
        className="main-link"
      >
        {t("login.forgotPassword", "¿Ha olvidado su contraseña?")}
      </RouterLink>

      <Button variant="solid" type="submit" loading={isSubmitting} size="md">
        {t("login.loginButton", "Iniciar sesión")}
      </Button>

      <Box w="100%">
        <Text>
          {t("login.noAccount", "¿No tiene cuenta?")}{" "}
          <RouterLink
            to="/$dominio/signup"
            params={{ dominio }}
            className="main-link"
          >
            {t("login.signupHere", "Regístrese aquí")}
          </RouterLink>
        </Text>

        {/* Versión, alineada a la izquierda */}
        <Text fontSize="xs" color="gray.500" mt={1}>
          v1.0.5
        </Text>
      </Box>
    </Container>
  )
}

export default Login
