// src/components/settings/LanguageSelector.tsx
import React, { useEffect, useState } from "react"
import { Box, Text, HStack, NativeSelect } from "@chakra-ui/react"
import { useQueryClient, useMutation } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"

import i18n, { SUPPORTED_LANGS } from "@/i18n"
type SupportedLang = (typeof SUPPORTED_LANGS)[number]

import type { UserPublic } from "@/client"
import { UsersService } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"

const LANG_LABELS: Record<SupportedLang, string> = {
  es: "Español",
  en: "English",
  fr: "Français",
}

export const LanguageSelector: React.FC = () => {
  const { t, i18n: i18nextInstance } = useTranslation("settings")
  const queryClient = useQueryClient()
  const toast = useCustomToast()

  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])

  // Función para calcular el idioma "real" en cada momento
  const computeLang = (): SupportedLang => {
    // 1) Lo que venga del usuario (cuando el schema lo incluya)
    const userLang = (currentUser as any)?.language as
      | SupportedLang
      | undefined
    if (userLang && SUPPORTED_LANGS.includes(userLang)) return userLang

    // 2) Idioma actual de i18n (incluye lo elegido en el login)
    const i18nLang = (i18nextInstance.language || "").slice(0, 2) as
      | SupportedLang
    if (SUPPORTED_LANGS.includes(i18nLang)) return i18nLang

    // 3) Lo último guardado en localStorage (por si acaso)
    if (typeof window !== "undefined") {
      const stored = window.localStorage.getItem("ui_lang") as
        | SupportedLang
        | null
      if (stored && SUPPORTED_LANGS.includes(stored)) return stored
    }

    // 4) Navegador
    const navLang = (navigator.language || "").slice(0, 2) as SupportedLang
    if (SUPPORTED_LANGS.includes(navLang)) return navLang

    // 5) Fallback
    return "es"
  }

  const [selectedLang, setSelectedLang] = useState<SupportedLang>(computeLang)

  // 🔄 Mantener el selector sincronizado con i18n y con currentUser
  useEffect(() => {
    setSelectedLang(computeLang())
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentUser, i18nextInstance.language])

  const updateLanguageMutation = useMutation({
    mutationFn: (lang: SupportedLang) =>
      UsersService.usersUpdateLanguageMe({ language: lang }),
    onSuccess: (updatedUser) => {
      // Actualizamos la caché de currentUser con el usuario devuelto
      queryClient.setQueryData(["currentUser"], updatedUser)
      toast.showSuccessToast(
        t("profile.languageChanged", "Language updated successfully"),
      )
    },
    onError: () => {
      toast.showErrorToast(
        t(
          "profile.languageChangeError",
          "Error updating language. Please try again.",
        ),
      )
    },
  })

  const handleChangeLanguage = (lang: SupportedLang) => {
    setSelectedLang(lang)

    // Cambia idioma en i18n
    i18n.changeLanguage(lang)

    // Guárdalo también en localStorage para login anónimo
    if (typeof window !== "undefined") {
      window.localStorage.setItem("ui_lang", lang)
    }

    // Persiste en backend
    updateLanguageMutation.mutate(lang)
  }

  return (
    <Box>
      <Text mb={1} fontWeight="medium">
        {t("profile.languageLabel", "Interface language")}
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
              "This language will be used for the interface texts.",
            )}
          </Text>
        </Box>
      </HStack>
    </Box>
  )
}

export default LanguageSelector
