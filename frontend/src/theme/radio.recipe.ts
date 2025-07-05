// frontend/src/theme/radio.recipe.ts
import { defineRecipe } from "@chakra-ui/react";

export const radioRecipe = defineRecipe({
  base: {
    colorPalette: "brand", // intenta usar la paleta
    backgroundColor: "{colors.brand.50}",  // por defecto
    borderColor: "{colors.brand.500}",
    _checked: {
      backgroundColor: "{colors.brand.500}",
      borderColor: "{colors.brand.600}",
    },
    _hover: {
      backgroundColor: "{colors.brand.100}",
    },
  },
});
