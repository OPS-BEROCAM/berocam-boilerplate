import { defineRecipe } from "@chakra-ui/react"

export const buttonRecipe = defineRecipe({
  base: {
    fontWeight: "bold",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    colorPalette: "brand",
  },
  variants: {
    variant: {
            solid: {
        bg: "{colors.brand.500}",
        color: "white",
        _hover: {
          bg: "{colors.brand.600}",
        },
        _active: {
          bg: "{colors.brand.700}",
        },
      },
      ghost: {
        bg: "transparent",
        _hover: {
          bg: "gray.100",
        },
      },
    },
  },
})
