"use client"

import { Combobox, Field, useFilter, useListCollection } from "@chakra-ui/react"
import { Controller, useFormContext } from "react-hook-form"
import { useMemo } from "react"

interface ComboBoxProps {
  name: string
  label: string
  options: { id: string | number; descripcion: string }[]
  isRequired?: boolean
  defaultValue?: string
  placeholder?: string
  description?: string
  disabled?: boolean
  onChangeExtra?: (value: string) => void
}

/**
 * ComboBox reutilizable con filtrado en vivo (typeahead), construido sobre
 * el componente Combobox de Chakra UI v3 e integrado con React Hook Form.
 *
 * Permite seleccionar un valor de una lista de opciones con búsqueda insensible
 * a mayúsculas y acentos, mostrando solo las coincidencias a medida que se escribe.
 * Se renderiza dentro de un `Field.Root` para mantener la estructura y estilos
 * nativos de Chakra UI, incluyendo:
 *  - Field.Label: etiqueta del campo.
 *  - Field.HelperText: texto descriptivo opcional.
 *  - Field.ErrorText: mensajes de validación y error.
 *
 * Props:
 *  - name: nombre del campo en el formulario (usado por RHF).
 *  - label: texto de la etiqueta visible.
 *  - options: array de objetos { id, descripcion } para las opciones.
 *  - isRequired?: marca el campo como obligatorio (por defecto false).
 *  - defaultValue?: valor inicial del campo (string).
 *  - placeholder?: texto de ayuda dentro del input (por defecto "Selecciona una opción").
 *  - description?: texto descriptivo mostrado como `Field.HelperText`.
 *  - disabled?: deshabilita el control (por defecto false).
 *  - onChangeExtra?: callback adicional ejecutado al cambiar la selección.
 *
 * Comportamiento:
 *  - Filtra las opciones en tiempo real usando `useFilter` y `useListCollection`.
 *  - Integra validación y control de estado a través de `Controller` y `useFormContext` de RHF.
 *  - Muestra indicador de selección, botón para limpiar y lista desplegable con opciones filtradas.
 */
export function ComboBox({
  name,
  label,
  options,
  isRequired = false,
  defaultValue = "",
  placeholder = "Selecciona una opción",
  description,
  disabled = false,
  onChangeExtra,
}: ComboBoxProps) {
  const { control, formState: { errors } } = useFormContext()
  const error = (errors as any)[name]?.message as string | undefined

  const items = useMemo(
    () => options.map(o => ({ label: o.descripcion, value: String(o.id) })),
    [options]
  )
  const { contains } = useFilter({ sensitivity: "base" })
  const { collection, filter } = useListCollection({ initialItems: items, filter: contains })

  return (
    <Field.Root invalid={!!error} required={isRequired}>
      <Field.Label htmlFor={name}>{label}</Field.Label>

      <Controller
        name={name}
        control={control}
        defaultValue={defaultValue}
        rules={{ required: isRequired }}
        render={({ field }) => (
          <Combobox.Root
            collection={collection}
            onInputValueChange={(e) => filter(e.inputValue ?? "")}
            disabled={disabled}
            width="100%"
          >
            <Combobox.Control>
              <Combobox.Input
                id={name}
                placeholder={placeholder}
                value={
                  collection.items.find((it) => it.value === String(field.value ?? ""))?.label ?? ""
                }
              />
              <Combobox.IndicatorGroup>
                <Combobox.ClearTrigger />
                <Combobox.Trigger />
              </Combobox.IndicatorGroup>
            </Combobox.Control>

            <Combobox.Positioner>
              <Combobox.Content>
                <Combobox.Empty>No se encontraron resultados</Combobox.Empty>
                {collection.items.map((item) => (
                  <Combobox.Item
                    key={item.value}
                    item={item}
                    onPointerDown={() => {
                      field.onChange(item.value)
                      onChangeExtra?.(item.value)
                      filter("") // opcional: limpia el filtro tras seleccionar
                    }}
                  >
                    {item.label}
                    <Combobox.ItemIndicator />
                  </Combobox.Item>
                ))}
              </Combobox.Content>
            </Combobox.Positioner>
          </Combobox.Root>
        )}
      />

      {description && <Field.HelperText>{description}</Field.HelperText>}
      {error && <Field.ErrorText>{error}</Field.ErrorText>}
    </Field.Root>
  )
}
