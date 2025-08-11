import { createSystem, defaultConfig } from "@chakra-ui/react"
import { buttonRecipe } from "./theme/button.recipe"
import { radioRecipe } from "./theme/radio.recipe";
import { TinyColor } from "@ctrl/tinycolor"


function generateShades(base: string) {
  const baseColor = new TinyColor(base)
  return {
    50: { value: baseColor.clone().lighten(45).toHexString() },
    100: { value: baseColor.clone().lighten(35).toHexString() },
    200: { value: baseColor.clone().lighten(25).toHexString() },
    300: { value: baseColor.clone().lighten(15).toHexString() },
    400: { value: baseColor.clone().lighten(5).toHexString() },
    500: { value: baseColor.toHexString() },
    600: { value: baseColor.clone().darken(5).toHexString() },
    700: { value: baseColor.clone().darken(15).toHexString() },
    800: { value: baseColor.clone().darken(25).toHexString() },
    900: { value: baseColor.clone().darken(35).toHexString() },
  }
}
export function buildSystem(colorBase: string) {
  const brandShades = generateShades(colorBase)

  return createSystem(defaultConfig, {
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
          brand: brandShades,
          ui: {
            main: { value: brandShades[500].value },
          },
        },
      },
      recipes: {
        button: buttonRecipe,
        radio: radioRecipe,
      },
    },
  })
}

