import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useState, useTransition } from "react"

import { LoginService } from "@/client/services/LoginService"
import { UsersService } from "@/client/services/UsersService"
import type { UserPublic } from "@/client/models/UserPublic"
import type { UserRegister } from "@/client/models/UserRegister"
import type { Body_loginAccessToken as AccessToken } from "@/client/models/Body_loginAccessToken"
import type { ApiError } from "@/client/core/ApiError"
import { handleError } from "@/utils"

import { useDominio } from "@/hooks/useDominio"

// 🔹 i18n para cambio de idioma tras login
import i18n, { SUPPORTED_LANGS } from "@/i18n"

type SupportedLang = (typeof SUPPORTED_LANGS)[number]

/* ============================================================
   🔐 Utilidades
   ============================================================ */

const isLoggedIn = () => localStorage.getItem("access_token") !== null

/**
 * Devuelve `true` si el usuario actual tiene rol cliente.
 * Lee la clave `rlc` del localStorage.
 */
const isCliente2 = (): boolean => {
  const raw = localStorage.getItem("rlc")
  return raw === "true"
}

// Normaliza un string cualquiera a uno de los idiomas soportados (es/en/fr) o null
function normalizeToSupportedLang(lang: string | null | undefined): SupportedLang | null {
  if (!lang) return null
  const short = lang.slice(0, 2).toLowerCase() as SupportedLang
  return SUPPORTED_LANGS.includes(short) ? short : null
}

/* ============================================================
   🧠 Hook principal
   ============================================================ */

const useAuth = () => {
  const dominio = useDominio()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [error, setError] = useState<string | null>(null)
  const [, startTransition] = useTransition()

  // Controla cuándo se habilita /me (evita suspender en evento)
  const [enabledMe, setEnabledMe] = useState<boolean>(() => isLoggedIn())

  /* ------------------------------------------------------------
     📡 Query: usuario actual
     ------------------------------------------------------------ */
  const { data: user } = useQuery<UserPublic | null, Error>({
    queryKey: ["currentUser"],
    queryFn: UsersService.usersReadUserMe,
    enabled: enabledMe, // lo activamos nosotros
    staleTime: 5 * 60 * 1000,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    refetchOnMount: false,
  })

  /* ------------------------------------------------------------
     📝 Registro
     ------------------------------------------------------------ */
  const signUpMutation = useMutation({
    mutationFn: (data: UserRegister) =>
      UsersService.usersRegisterUser({
        email: data.email,
        password: data.password,
        nombre: data.nombre,
        apellido_1: data.apellido_1,
        apellido_2: data.apellido_2,
      }),
    onSuccess: () => {
      if (dominio) navigate({ to: "/$dominio/login", params: { dominio } })
    },
    onError: (err: ApiError) => handleError(err),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] })
    },
  })

  /* ------------------------------------------------------------
     🔑 Login
     ------------------------------------------------------------ */
  const login = async (data: AccessToken) => {
    const response = await LoginService.loginAccessToken({
      username: data.username,
      password: data.password,
    })
    localStorage.setItem("access_token", response.access_token)
    // No habilitamos aún enabledMe: primero cacheamos /me manualmente
  }

  const loginMutation = useMutation({
    mutationFn: login,
    onSuccess: async () => {
      try {
        // 1) Trae /me y puebla la caché
        const me = await queryClient.fetchQuery<UserPublic>({
          queryKey: ["currentUser"],
          queryFn: UsersService.usersReadUserMe,
        })

        // 2) Guardar flag de rol cliente en localStorage (lo que ya tenías)
        localStorage.setItem(
          "rlc",
          (me?.role_name ?? "").toLowerCase() === "cliente" ? "true" : "false"
        )

        // 3) Autodetección de idioma según el usuario (NUEVO)
        const langFromUser = normalizeToSupportedLang((me as any)?.language)
        if (langFromUser) {
          i18n.changeLanguage(langFromUser)
        }

        // 4) Opcional: a partir de ahora podemos habilitar /me "reactivo"
        setEnabledMe(true)

        // 5) Navegación: mantenemos tu comportamiento actual
        if (dominio) {
          navigate({ to: "/$dominio/", params: { dominio } })
        }
      } catch (err) {
        console.error("Error al obtener /me tras login:", err)
      }
    },
    onError: (err: ApiError) => {
      console.log(`🚀 Error durante login en dominio ${dominio}:`, err)
      handleError(err)
    },
  })

  /* ------------------------------------------------------------
     🚪 Logout
     ------------------------------------------------------------ */
  const logout = () => {
    localStorage.removeItem("access_token")
    localStorage.removeItem("rlc")
    queryClient.removeQueries({ queryKey: ["currentUser"] })
    queryClient.setQueryData(["currentUser"], null)

    // Igual: diferir para salir fuera del tick y evitar suspender
    setTimeout(() => {
      startTransition(() => {
        setEnabledMe(false)
        if (dominio)
          navigate({ to: "/$dominio/login", params: { dominio } })
        else navigate({ to: "/" })
      })
    }, 0)
  }

  /* ------------------------------------------------------------
     🎭 Roles
     ------------------------------------------------------------ */
  const hasRole = (...roles: string[]) =>
    !!user?.role_name && roles.includes(user.role_name)

  return {
    signUpMutation,
    loginMutation,
    logout,
    hasRole,
    user,
    error,
    resetError: () => setError(null),
  }
}

/* ============================================================
   🧩 Exports
   ============================================================ */
export { isLoggedIn, isCliente2 }
export default useAuth
