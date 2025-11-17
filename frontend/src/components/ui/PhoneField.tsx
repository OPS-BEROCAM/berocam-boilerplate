// src/components/form/PhoneField.tsx
import { Field } from "@chakra-ui/react"
import {
  Controller,
  type Control,
  type FieldValues,
  type FieldPath,
} from "react-hook-form"
import { PhoneInput } from "react-international-phone"
import "react-international-phone/style.css"

type BaseProps = {
  label?: string
  /**
   * Código de país por defecto (ISO2 en minúsculas): "do", "es", etc.
   */
  defaultCountry?: string
}

/**
 * Modo react-hook-form
 */
type PhoneFieldRHFProps<TFieldValues extends FieldValues> = BaseProps & {
  control: Control<TFieldValues>
  name: FieldPath<TFieldValues>
}

/**
 * Modo controlado clásico (sin react-hook-form)
 */
type PhoneFieldControlledProps = BaseProps & {
  value: string
  onChange: (value: string) => void
  error?: string
  onBlur?: () => void
}

/**
 * Unión de modos:
 * - con `control` + `name` -> RHF
 * - con `value` + `onChange` -> controlado
 */
export type PhoneFieldProps<TFieldValues extends FieldValues> =
  | PhoneFieldRHFProps<TFieldValues>
  | PhoneFieldControlledProps

function isRHFProps<TFieldValues extends FieldValues>(
  props: PhoneFieldProps<TFieldValues>
): props is PhoneFieldRHFProps<TFieldValues> {
  // Si tiene `control`, asumimos modo RHF (mantiene compatibilidad con lo que ya usas)
  return "control" in props
}

export function PhoneField<TFieldValues extends FieldValues = FieldValues>(
  props: PhoneFieldProps<TFieldValues>
) {
  const {
    label = "Teléfono",
    defaultCountry = "do",
  } = props

  // ===== MODO REACT-HOOK-FORM (comportamiento actual) =====
  if (isRHFProps(props)) {
    const { control, name } = props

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

  // ===== MODO CONTROLADO CLÁSICO (value + onChange) =====
  const { value, onChange, error, onBlur } = props

  return (
    <Field.Root invalid={!!error}>
      <Field.Label>{label}</Field.Label>

      <PhoneInput
        defaultCountry={defaultCountry}
        value={value ?? ""}
        onChange={(val) => onChange(val)}
        onBlur={onBlur}
        placeholder="Introduce el número"
        disableCountryGuess={false}
        // opcional: limitar países
        // countries={['do', 'es', 'us']}
        // preferredCountries={['do', 'es']}
      />

      <Field.ErrorText>{error}</Field.ErrorText>
    </Field.Root>
  )
}
