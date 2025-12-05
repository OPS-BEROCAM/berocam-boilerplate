// src/routes/$dominio/empresa/settings.tsx
import { useEffect, useState } from "react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  Container,
  Heading,
  Tabs,
  Box,
  Text,
  HStack,
  NativeSelect,
} from "@chakra-ui/react"
import { createRoute, redirect } from "@tanstack/react-router"
import { useTranslation } from "react-i18next"

import { EmpresaGeneralBrandingForm } from "@/components/EmpresaSettings/GeneralEmpresa"
import { EmpresaConfTecnicaForm } from "@/components/EmpresaSettings/EmpresaÇonfTecnica"
import PromptBlocksPage from "@/routes/$dominio/promt_blocks"
import EmpresaFunctionsTab from "@/components/EmpresaSettings/EmpresaFunctionTab"

import { useEmpresa } from "@/hooks/useEmpresa"
import { DominioLayoutRoute } from "./_layout"
import { EmpresasService, type UserPublic } from "@/client"
import useCustomToast from "@/hooks/useCustomToast"
import { SUPPORTED_LANGS } from "@/i18n"
import { RouteTemplate, isRouteAllowedForRole, mapRawRole, getHomeRouteForRole, } from "@/security/rolePermissions"


type SupportedLang = (typeof SUPPORTED_LANGS)[number]

const LANG_LABELS: Record<SupportedLang, string> = {
  es: "Español",
  en: "English",
  fr: "Français",
}

function EmpresaLanguageTab({ empresa }: { empresa: any }) {
  const queryClient = useQueryClient()
  const toast = useCustomToast()
  const { t } = useTranslation("$dominio")

  const initialLang: SupportedLang =
    (empresa?.default_language as SupportedLang) &&
    SUPPORTED_LANGS.includes(empresa.default_language as SupportedLang)
      ? (empresa.default_language as SupportedLang)
      : "es"

  const [selectedLang, setSelectedLang] =
    useState<SupportedLang>(initialLang)

  useEffect(() => {
    if (
      empresa?.default_language &&
      SUPPORTED_LANGS.includes(empresa.default_language as SupportedLang)
    ) {
      setSelectedLang(empresa.default_language as SupportedLang)
    }
  }, [empresa?.default_language])

  const updateLanguageMutation = useMutation({
    mutationFn: async (lang: SupportedLang) => {
      return EmpresasService.empresasActualizarEmpresa(
        empresa?.id as string,
        {
          default_language: lang,
        } as any,
      )
    },
    onSuccess: (updatedEmpresa) => {
      queryClient.setQueryData(["empresa"], updatedEmpresa)
      toast.showSuccessToast(t("empresaSettings.language.success"))
    },
    onError: () => {
      toast.showErrorToast(t("empresaSettings.language.error"))
    },
  })

  const handleChangeLanguage = (lang: SupportedLang) => {
    setSelectedLang(lang)
    updateLanguageMutation.mutate(lang)
  }

  return (
    <Box maxW="sm" py={2}>
      <Text mb={1} fontWeight="medium">
        {t("empresaSettings.language.defaultLabel")}
      </Text>
      <HStack align="flex-start">
        <Box flex="1">
          <NativeSelect.Root>
            <NativeSelect.Field
              value={selectedLang}
              onChange={(e) =>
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
            {t("empresaSettings.language.helper")}
          </Text>
        </Box>
      </HStack>
    </Box>
  )
}

const buildTabsConfig = (t: (key: string) => string) => [
  {
    value: "General",
    title: t("empresaSettings.tabs.general"),
    component: EmpresaGeneralBrandingForm,
  },
  {
    value: "Tecnica",
    title: t("empresaSettings.tabs.technical"),
    component: EmpresaConfTecnicaForm,
  },
  {
    value: "Prompts",
    title: t("empresaSettings.tabs.prompts"),
    component: (props: any) => (
      <PromptBlocksPage scope="default" empresaId={props.empresa?.id} />
    ),
  },

  {
    value: "Funciones",
    title: t("empresaSettings.tabs.functions"),
    component: EmpresaFunctionsTab,
  },

  {
    value: "Idioma",
    title: t("empresaSettings.tabs.language"),
    component: EmpresaLanguageTab,
  },
]

export const DominioSettingsEmpresaRoute = createRoute({
  path: "/empresa/settings",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
        const qc = context.queryClient
        const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
        const role = mapRawRole(currentUser?.role_name)
        if (!isRouteAllowedForRole(role, RouteTemplate.COMPANY_SETTINGS)) {
          const to = getHomeRouteForRole(role)
          throw redirect({
            to,
            params: { dominio: params.dominio },
            replace: true,
          })
        }
      },
  component: EmpresaSettings,
})

function EmpresaSettings() {
  const { data: empresa } = useEmpresa()
  
  const { t } = useTranslation("$dominio")

  if (!empresa) return null

  const tabsConfig = buildTabsConfig(t)

  return (
    <Container
      maxW="full"
      flex="1"
      minH={0}
      display="flex"
      flexDirection="column"
      py={2}
    >
      <Heading
        size="lg"
        textAlign={{ base: "center", md: "left" }}
        pb={4}
        flexShrink={0}
      >
        {t("empresaSettings.title")}
      </Heading>

      <Tabs.Root
        defaultValue="General"
        variant="subtle"
        display="flex"
        flexDirection="column"
        flex="1"
        minH={0}
      >
        <Tabs.List flexShrink={0}>
          {tabsConfig.map((tab) => (
            <Tabs.Trigger key={tab.value} value={tab.value}>
              {tab.title}
            </Tabs.Trigger>
          ))}
        </Tabs.List>

        {/* Zona de contenido: ocupa todo el hueco y no hace scroll */}
        <Box flex="1" minH={0} overflow="hidden" mt={3}>
          {tabsConfig.map((tab) => (
            <Tabs.Content
              key={tab.value}
              value={tab.value}
              h="100%"
              display="flex"
              flexDirection="column"
              overflow="hidden"
            >
              <tab.component empresa={empresa} />
            </Tabs.Content>
          ))}
        </Box>
      </Tabs.Root>
    </Container>
  )
}

export default EmpresaSettings
