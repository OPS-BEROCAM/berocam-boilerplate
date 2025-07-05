"use client"

import {
  Combobox,
  useFilter,
  useListCollection,
} from "@chakra-ui/react"
import { useFormContext, Controller } from "react-hook-form"
import { useMemo } from "react"
import { Field } from "./field"

interface ComboBoxProps {
  name: string
  label: string
  options: { id: string; descripcion: string }[]
  isRequired?: boolean
}

export const ComboBox = ({
  name,
  label,
  options,
  isRequired = false,
}: ComboBoxProps) => {
  console.log('Redibidos:',options)
  const {
    control,
    formState: { errors },
  } = useFormContext()

  const error = errors[name]?.message as string | undefined

  // Asegura que la colección se actualiza si cambian las opciones
  const items = useMemo(() => {
    return options.map((opt) => ({
      label: opt.descripcion,
      value: String(opt.id),
    }))
  }, [options])

  const { contains } = useFilter({ sensitivity: "base" })

  const { collection, filter } = useListCollection({
    initialItems: items,
    filter: contains,
  
  })
  console.log("Items renderizados:", collection.items)
  return (
    <Field
      id={name}
      label={label}
      required={isRequired}
      errorText={error}
      invalid={!!error}
    >
      <Controller
        name={name}
        control={control}
        rules={{ required: isRequired }}
        render={({ field }) => (
          <Combobox.Root
            collection={collection}
            onInputValueChange={(e) => {
              if (e.inputValue === "") {
                filter("") // Mostrar todos si el campo está vacío
              } else {
                filter(e.inputValue)
              }
            }}
            width="100%"
          >
          <Combobox.Control>
            <Combobox.Input
                placeholder="Selecciona una opción"
                value={
                  collection.items.find((item) => item.value === String(field.value))
                    ?.label ?? ""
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
                      onPointerDown={() => field.onChange(item.value)}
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
    </Field>
  )
}
