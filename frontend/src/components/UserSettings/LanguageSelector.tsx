// src/components/UserSettings/LanguageSelector.tsx
import React, { useMemo, useState, useEffect } from "react"
import { Box, Text, HStack, NativeSelect } from "@chakra-ui/react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"

import i18n, { SUPPORTED_LANGS } from "@/i18n"
import type { UserPublic } from "@/client"
import { UsersService } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { useEmpresaPublica } from "@/hooks/useEmpresaPublica"

type SupportedLang = (typeof SUPPORTED_LANGS)[number]

const LANG_LABELS: Record<SupportedLang, string> = {
  es: "Español",
  en: "English",
  fr: "Français",
}

export const LanguageSelector: React.FC = () => {
  const { t } = useTranslation("settings")
  const queryClient = useQueryClient()
  const toast = useCustomToast()
  const { data: empresa } = useEmpresaPublica()

  const currentUser = queryClient.getQueryData<UserPublic | null>([
    "currentUser",
  ])

  const initialLang: SupportedLang = useMemo(() => {
    // 1) idioma guardado en el propio usuario
    const userLang = (currentUser as any)?.language as
      | SupportedLang
      | undefined
    if (userLang && SUPPORTED_LANGS.includes(userLang)) return userLang

    // 2) lo que haya en localStorage (ui_lang), si existe
    let stored: string | null = null
    if (typeof window !== "undefined") {
      stored = window.localStorage.getItem("ui_lang")
    }
    const storedLang = stored?.slice(0, 2) as SupportedLang | undefined
    if (storedLang && SUPPORTED_LANGS.includes(storedLang)) return storedLang

    // 3) idioma por defecto de la empresa 
    const empresaLang = empresa?.default_language as SupportedLang | undefined
    if (empresaLang && SUPPORTED_LANGS.includes(empresaLang)) return empresaLang

    // 4) idioma actual de i18next
    const i18nLang = (i18n.language || "").slice(0, 2) as SupportedLang
    if (SUPPORTED_LANGS.includes(i18nLang)) return i18nLang

    // 5) navegador
    const navLang = (navigator.language || "").slice(0, 2) as SupportedLang
    if (SUPPORTED_LANGS.includes(navLang)) return navLang

    // 6) fallback
    return "es"
  }, [currentUser, empresa])

  const [selectedLang, setSelectedLang] = useState<SupportedLang>(initialLang)

  // Mantener el selector sincronizado si cambia initialLang (por ejemplo, tras login)
  useEffect(() => {
    setSelectedLang(initialLang)
  }, [initialLang])

  const updateLanguageMutation = useMutation({
    mutationFn: (lang: SupportedLang) =>
      UsersService.usersUpdateLanguageMe({ language: lang }),
    onSuccess: (updatedUser) => {
      const u = updatedUser as UserPublic

      // 🔁 Actualizamos el currentUser pero conservando dominio / role_name / full_name si vienen nulos
      queryClient.setQueryData<UserPublic | null>(
        ["currentUser"],
        (old) => {
          if (!old) return u

          return {
            ...old,
            ...u,
            dominio: old.dominio ?? u.dominio ?? undefined,
            role_name: u.role_name ?? old.role_name ?? undefined,
            full_name: u.full_name ?? old.full_name ?? undefined,
          }
        },
      )

      toast.showSuccessToast(
        t("profile.languageChanged", "Language updated successfully"),
      )
    },
    onError: () => {
      toast.showErrorToast(
        t(
          "profile.languageChangeError",
          "No se ha podido actualizar el idioma",
        ),
      )
    },
  })

  const handleChangeLanguage = (lang: SupportedLang) => {
    setSelectedLang(lang)
    i18n.changeLanguage(lang)

    if (typeof window !== "undefined") {
      window.localStorage.setItem("ui_lang", lang)
    }

    updateLanguageMutation.mutate(lang)
  }

  return (
    <Box>
      <Text mb={1} fontWeight="medium">
        {t("profile.languageLabel", "Idioma de la interfaz")}
      </Text>
      <HStack align="flex-start">
        <Box flex="1">
          <NativeSelect.Root>
            <NativeSelect.Field
              value={selectedLang}
              onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
                handleChangeLanguage(e.target.value as SupportedLang)
              }
            >
              {SUPPORTED_LANGS.map((lng) => (
                <option key={lng} value={lng}>
                  {LANG_LABELS[lng]}
                </option>
              ))}
            </NativeSelect.Field>
            <NativeSelect.Indicator />
          </NativeSelect.Root>
          <Text mt={1} fontSize="xs" color="gray.500">
            {t(
              "profile.languageHelp",
              "Este idioma se aplicará a los textos de la interfaz.",
            )}
          </Text>
        </Box>
      </HStack>
    </Box>
  )
}

export default LanguageSelector
