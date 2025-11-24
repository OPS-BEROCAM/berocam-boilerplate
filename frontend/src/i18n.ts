import i18n from "i18next"
import { initReactI18next } from "react-i18next"

// COMMON
import esCommon from "./translations/es/components/common.json"
import enCommon from "./translations/en/components/common.json"
import frCommon from "./translations/fr/components/common.json"

// USER SETTINGS
import esUserSettings from "./translations/es/components/userSettings.json"
import enUserSettings from "./translations/en/components/userSettings.json"
import frUserSettings from "./translations/fr/components/userSettings.json"

// EMPRESA SETTINGS
import esEmpresaSettings from "./translations/es/components/empresaSettings.json"
import enEmpresaSettings from "./translations/en/components/empresaSettings.json"
import frEmpresaSettings from "./translations/fr/components/empresaSettings.json"

// PROMPT BLOCKS
import esPromptBlocks from "./translations/es/components/promptBlocks.json"
import enPromptBlocks from "./translations/en/components/promptBlocks.json"
import frPromptBlocks from "./translations/fr/components/promptBlocks.json"

// RUTA $DOMINIO
import es$dominio from "./translations/es/routes/$dominio.json"
import en$dominio from "./translations/en/routes/$dominio.json"
import fr$dominio from "./translations/fr/routes/$dominio.json"

// NUEVO: FUNCTIONS CATALOG
import esFunctionsCatalog from "./translations/es/components/functionsCatalog.json"
import enFunctionsCatalog from "./translations/en/components/functionsCatalog.json"
import frFunctionsCatalog from "./translations/fr/components/functionsCatalog.json"

// NUEVO: GLOBAL SETTINGS
import esGlobalSettings from "./translations/es/components/globalSettings.json"
import enGlobalSettings from "./translations/en/components/globalSettings.json"
import frGlobalSettings from "./translations/fr/components/globalSettings.json"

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
        $dominio: es$dominio,
        functionsCatalog: esFunctionsCatalog,   // 👈 añadido
        globalSettings: esGlobalSettings        // 👈 añadido
      },
      en: {
        common: enCommon,
        userSettings: enUserSettings,
        empresaSettings: enEmpresaSettings,
        promptBlocks: enPromptBlocks,
        $dominio: en$dominio,
        functionsCatalog: enFunctionsCatalog,   // 👈 añadido
        globalSettings: enGlobalSettings        // 👈 añadido
      },
      fr: {
        common: frCommon,
        userSettings: frUserSettings,
        empresaSettings: frEmpresaSettings,
        promptBlocks: frPromptBlocks,
        $dominio: fr$dominio,
        functionsCatalog: frFunctionsCatalog,   // 👈 añadido
        globalSettings: frGlobalSettings        // 👈 añadido
      }
    },
    ns: [
      "common",
      "userSettings",
      "empresaSettings",
      "promptBlocks",
      "$dominio",
      "functionsCatalog",   // 👈 añadido
      "globalSettings"      // 👈 añadido
    ],
    defaultNS: "common",
    interpolation: { escapeValue: false },
  })

export default i18n
