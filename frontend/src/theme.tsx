import { createSystem, defaultConfig } from "@chakra-ui/react"
import { buttonRecipe } from "./theme/button.recipe"
import { radioRecipe } from "./theme/radio.recipe";

export const system = createSystem(defaultConfig, {
  globalCss: {
    html: {
      fontSize: "16px",
    },
    body: {
      fontSize: "0.875rem",
      margin: 0,
      padding: 0,
    },
    ".main-link": {
      color: "ui.main",
      fontWeight: "bold",
    },
  },
  theme: {
    tokens: {
      colors: {
        // Paleta completa para componentes como botones, alerts, badges, etc.
        brand: {
          50:  { value: "#e6f2ff" }, // muy claro
          100: { value: "#cce4ff" },
          200: { value: "#99c9ff" },
          300: { value: "#66adff" },
          400: { value: "#3392ff" },
          500: { value: "#0081ff" }, // color principal
          600: { value: "#006ad6" },
          700: { value: "#0054ad" },
          800: { value: "#003d85" },
          900: { value: "#00265c" }, // más oscuro
        },
        teal: {
          50:  { value: "#e6f2ff" }, // muy claro
          100: { value: "#cce4ff" },
          200: { value: "#99c9ff" },
          300: { value: "#66adff" },
          400: { value: "#3392ff" },
          500: { value: "#0081ff" }, // color principal
          600: { value: "#006ad6" },
          700: { value: "#0054ad" },
          800: { value: "#003d85" },
          900: { value: "#00265c" }, // más oscuro
        },
        // Token individual para uso general (textos, enlaces, iconos, etc.)
        ui: {
          main: { value: "#0081FF" },
        },
      },
    },
    recipes: {
      button: buttonRecipe,
      radio: radioRecipe, 
    },
  },
})
