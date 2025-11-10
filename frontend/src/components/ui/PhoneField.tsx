// src/components/form/PhoneField.tsx
import {
  Field,
} from "@chakra-ui/react"
import {
  Controller,
  type Control,
  type FieldValues,
  type FieldPath,
} from "react-hook-form"
import { PhoneInput } from "react-international-phone"
import "react-international-phone/style.css"

type PhoneFieldProps<TFieldValues extends FieldValues> = {
  control: Control<TFieldValues>
  name: FieldPath<TFieldValues>
  label?: string
  /**
   * Código de país por defecto (ISO2 en minúsculas): "do", "es", etc.
   */
  defaultCountry?: string
}

export function PhoneField<TFieldValues extends FieldValues>({
  control,
  name,
  label = "Teléfono",
  defaultCountry = "do",
}: PhoneFieldProps<TFieldValues>) {
  return (
    <Controller
      control={control}
      name={name}
      render={({ field, fieldState }) => (
        <Field.Root invalid={!!fieldState.error}>
          <Field.Label>{label}</Field.Label>

          <PhoneInput
            defaultCountry={defaultCountry}
            value={(field.value as string | undefined) ?? ""}
            onChange={(value) => field.onChange(value)}
            onBlur={field.onBlur}
            placeholder="Introduce el número"
            
            disableCountryGuess={false}
            // opcional: limitar países
            // countries={['do', 'es', 'us']}
            // preferredCountries={['do', 'es']}
          />

          <Field.ErrorText>{fieldState.error?.message}</Field.ErrorText>
        </Field.Root>
      )}
    />
  )
}
