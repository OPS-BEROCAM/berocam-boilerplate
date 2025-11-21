// src/i18n.ts
import i18n from "i18next"
import { initReactI18next } from "react-i18next"

import esCommon from "./translations/es/components/common.json"
import enCommon from "./translations/en/components/common.json"
import frCommon from "./translations/fr/components/common.json"

import esUserSettings from "./translations/es/components/userSettings.json"
import enUserSettings from "./translations/en/components/userSettings.json"
import frUserSettings from "./translations/fr/components/userSettings.json"

import esEmpresaSettings from "./translations/es/components/empresaSettings.json"
import enEmpresaSettings from "./translations/en/components/empresaSettings.json"
import frEmpresaSettings from "./translations/fr/components/empresaSettings.json"

import esPromptBlocks from "./translations/es/components/promptBlocks.json"
import enPromptBlocks from "./translations/en/components/promptBlocks.json"
import frPromptBlocks from "./translations/fr/components/promptBlocks.json"

import es$dominio from "./translations/es/routes/$dominio.json"
import en$dominio from "./translations/en/routes/$dominio.json"
import fr$dominio from "./translations/fr/routes/$dominio.json"


export const SUPPORTED_LANGS = ["es", "en", "fr"] as const
export type SupportedLang = (typeof SUPPORTED_LANGS)[number]

function getInitialLang(): SupportedLang {
  if (typeof window !== "undefined") {
    const stored = window.localStorage.getItem("ui_lang") as SupportedLang | null
    if (stored && SUPPORTED_LANGS.includes(stored)) return stored

    const nav = (window.navigator.language || "").slice(0, 2) as SupportedLang
    if (SUPPORTED_LANGS.includes(nav)) return nav
  }
  return "es"
}

i18n
  .use(initReactI18next)
  .init({
    lng: getInitialLang(),
    fallbackLng: "es",
    supportedLngs: SUPPORTED_LANGS,
    resources: {
      es: {
        common: esCommon,
        userSettings: esUserSettings,
        empresaSettings: esEmpresaSettings,
        promptBlocks: esPromptBlocks,
        $dominio: es$dominio        
      },
      en: {
        common: enCommon,
        userSettings: enUserSettings,
        empresaSettings: enEmpresaSettings,
        promptBlocks: enPromptBlocks,
        $dominio: en$dominio
      },
      fr: {
        common: frCommon,
        userSettings: frUserSettings,
        empresaSettings: frEmpresaSettings,
        promptBlocks: frPromptBlocks,
        $dominio: fr$dominio
      },
    },
    ns: ["common", "userSettings", "empresaSettings", "promptBlocks", "$dominio"],
    defaultNS: "common",
    interpolation: { escapeValue: false },
  })

export default i18n
