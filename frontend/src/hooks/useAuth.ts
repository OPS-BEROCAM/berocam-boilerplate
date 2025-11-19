// src/hooks/useAuth.ts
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

const isLoggedIn = () => localStorage.getItem("access_token") !== null

/**
 * Devuelve `true` si el usuario actual tiene rol cliente.
 * Lee la clave `rlc` del localStorage.
 */
const isCliente2 = (): boolean => {
  const raw = localStorage.getItem("rlc")
  return raw === "true"
}

type SupportedLang = (typeof SUPPORTED_LANGS)[number]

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
    enabled: enabledMe,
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
        // 1) Traer /me y poblar la caché
        let me = await queryClient.fetchQuery<UserPublic>({
          queryKey: ["currentUser"],
          queryFn: UsersService.usersReadUserMe,
        })

        // Guardar si es cliente
        localStorage.setItem(
          "rlc",
          (me?.role_name ?? "").toLowerCase() === "cliente" ? "true" : "false",
        )

        // 2) Idioma desde servidor y desde localStorage (login público)
        const langFromServer = (me as any)?.language as
          | SupportedLang
          | undefined

        const storedLang =
          (typeof window !== "undefined"
            ? (window.localStorage.getItem("ui_lang") as SupportedLang | null)
            : null) ?? null

        const isValid = (lng: any): lng is SupportedLang =>
          !!lng && SUPPORTED_LANGS.includes(lng)

        let langToUse: SupportedLang = "es"

        if (isValid(storedLang)) {
          langToUse = storedLang

          // Si difiere de lo que hay en BBDD, actualizamos el backend
          if (!isValid(langFromServer) || langFromServer !== storedLang) {
            try {
              const updated = await UsersService.usersUpdateLanguageMe({
                language: storedLang,
              })

              // Fusionar manteniendo dominio / role_name / full_name
              me = {
                ...me,
                ...(updated as any),
                dominio: me.dominio ?? (updated as any).dominio ?? undefined,
                role_name:
                  (updated as any).role_name ?? me.role_name ?? undefined,
                full_name:
                  (updated as any).full_name ?? me.full_name ?? undefined,
              }

              queryClient.setQueryData<UserPublic>(["currentUser"], me)
            } catch (e) {
              console.error("Error actualizando idioma en login:", e)
            }
          }
        } else if (isValid(langFromServer)) {
          // No hay preferencia en localStorage, usamos la de BBDD
          langToUse = langFromServer
        } else {
          // Fallback final
          langToUse = "es"
        }

        // 3) Aplicar idioma global de la UI
        i18n.changeLanguage(langToUse)

        // 4) Habilitamos /me por si en el futuro se necesita refetch automático
        setEnabledMe(true)

        // 5) Navegación manteniendo el dominio de la URL
        if (dominio) {
          // cliente a raíz, resto a dashboard
          const isClienteRole =
            (me?.role_name ?? "").toLowerCase() === "cliente"
          navigate({
            to: isClienteRole ? "/$dominio/" : "/$dominio/planning/dashboard",
            params: { dominio },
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
    // NO tocamos ui_lang: preferencia de idioma para la próxima sesión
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

export { isLoggedIn, isCliente2 }
export default useAuth
