// src/components/settings/LanguageSelector.tsx
import React, { useMemo, useState } from "react"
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
  const { t } = useTranslation("$dominio")
  const queryClient = useQueryClient()
  const toast = useCustomToast()

  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])

  const initialLang: SupportedLang = useMemo(() => {
    // 1) idioma guardado en user (si lo tienes)
    const userLang = (currentUser as any)?.language as SupportedLang | undefined
    if (userLang && SUPPORTED_LANGS.includes(userLang)) return userLang

    // 2) idioma actual de i18next
    const i18nLang = (i18n.language || "").slice(0, 2) as SupportedLang
    if (SUPPORTED_LANGS.includes(i18nLang)) return i18nLang

    // 3) idioma del navegador
    const navLang = (navigator.language || "").slice(0, 2) as SupportedLang
    if (SUPPORTED_LANGS.includes(navLang)) return navLang

    // 4) fallback
    return "es"
  }, [currentUser])

  const [selectedLang, setSelectedLang] = useState<SupportedLang>(initialLang)

  const updateLanguageMutation = useMutation({
    mutationFn: (lang: SupportedLang) =>
      UsersService.usersUpdateLanguageMe({
        language: lang,
      }),
    // usamos la variable `lang` que hemos enviado, no nos fiamos de la respuesta
    onSuccess: (_data, lang) => {
      // Cambiar idioma en i18next y en el selector
      i18n.changeLanguage(lang)
      setSelectedLang(lang)

      // Refrescar currentUser desde /users/me sin tocarlo a mano
      queryClient.invalidateQueries({ queryKey: ["currentUser"] })

      toast.showSuccessToast(
        t("profile.languageChanged", "Idioma actualizado correctamente")
      )
    },
    onError: () => {
      // si falla, volvemos al idioma que tenía el usuario antes
      const userLang = (currentUser as any)?.language as SupportedLang | undefined
      if (userLang && SUPPORTED_LANGS.includes(userLang)) {
        setSelectedLang(userLang)
        i18n.changeLanguage(userLang)
      }

      toast.showErrorToast(
        t(
          "profile.languageChangeError",
          "No se ha podido actualizar el idioma. Inténtalo de nuevo."
        )
      )
    },
  })

  const handleChangeLanguage = (lang: SupportedLang) => {
    // reflejamos inmediatamente la elección
    setSelectedLang(lang)
    // y pedimos al backend que lo guarde
    updateLanguageMutation.mutate(lang)
  }

  return (
    <Box>
      <Text mb={1} fontWeight="medium">
        {t("profile.languageLabel", "Idioma de la interfaz")}
      </Text>
      <HStack align="flex-start">
        <Box flex="1">
          {/* Chakra NativeSelect: Root admite `disabled` */}
          <NativeSelect.Root disabled={updateLanguageMutation.isPending}>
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
              "Este idioma se aplicará a los textos de la interfaz."
            )}
          </Text>
        </Box>
      </HStack>
    </Box>
  )
}

export default LanguageSelector
