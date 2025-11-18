// src/i18n.ts
import i18n from "i18next"
import { initReactI18next } from "react-i18next"

import esCommon from "./translations/es/components/common.json"
import enCommon from "./translations/en/components/common.json"
import frCommon from "./translations/fr/components/common.json"

import es$dominio from "./translations/es/routes/$dominio.json"
import en$dominio from "./translations/en/routes/$dominio.json"
import fr$dominio from "./translations/fr/routes/$dominio.json"



export const SUPPORTED_LANGS = ["es", "en", "fr"] as const

i18n
  .use(initReactI18next)
  .init({
    lng: "es",
    fallbackLng: "es",
    supportedLngs: SUPPORTED_LANGS,
    resources: {
      es: {
        common: esCommon,
        $dominio: es$dominio        
      },
      en: {
        common: enCommon,
        $dominio: en$dominio
      },
      fr: {
        common: frCommon,
        $dominio: fr$dominio
      },
    },
    ns: ["common", "$dominio"],
    defaultNS: "common",
    interpolation: { escapeValue: false },
  })

export default i18n
