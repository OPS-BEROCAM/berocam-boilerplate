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

/* Idioma efectivo a usar tras login */
const resolveLang = (me?: UserPublic | null): SupportedLang => {
  // 1) idioma guardado en usuario
  const userLang = (me as any)?.language as SupportedLang | undefined
  if (userLang && SUPPORTED_LANGS.includes(userLang)) return userLang

  // 2) lo último guardado en localStorage (login anterior)
  if (typeof window !== "undefined") {
    const stored = window.localStorage.getItem("ui_lang") as
      | SupportedLang
      | null
    if (stored && SUPPORTED_LANGS.includes(stored)) return stored
  }

  // 3) idioma del navegador
  const navLang = (navigator.language || "").slice(0, 2) as SupportedLang
  if (SUPPORTED_LANGS.includes(navLang)) return navLang

  // 4) fallback
  return "es"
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
    // enabledMe lo activamos después de poblar la caché
  }

  const loginMutation = useMutation({
    mutationFn: login,
    onSuccess: async () => {
      try {
        // 1) Trae /me y puebla la caché
        const me = await queryClient.fetchQuery({
          queryKey: ["currentUser"],
          queryFn: UsersService.usersReadUserMe,
        })

        // 2) Marca si es cliente
        const isClient = (me?.role_name ?? "").toLowerCase() === "cliente"
        localStorage.setItem("rlc", isClient ? "true" : "false")

        // 3) Idioma efectivo
        const langToUse = resolveLang(me)
        i18n.changeLanguage(langToUse)
        if (typeof window !== "undefined") {
          window.localStorage.setItem("ui_lang", langToUse)
        }

        // 4) Activa query /me en adelante
        setEnabledMe(true)

        // 5) Navega usando SIEMPRE el dominio de la URL,
        //    NO el dominio que venga (o no) desde /me
        if (dominio) {
          startTransition(() => {
            navigate({
              to: isClient ? "/$dominio" : "/$dominio/planning/dashboard",
              params: { dominio },
            })
          })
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
    if (typeof window !== "undefined") {
      window.localStorage.removeItem("ui_lang")
    }
    queryClient.removeQueries({ queryKey: ["currentUser"] })
    queryClient.setQueryData(["currentUser"], null)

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
