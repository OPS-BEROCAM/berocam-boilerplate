import {
  Button,
  Dialog,
  Field,
  Input,
  Select,
  createListCollection,
  Flex,
  Grid,
} from "@chakra-ui/react"
import { useEffect } from "react"
import { Controller, SubmitHandler, useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { ClientesService, TipoCliente } from "@/client"
import type { ClienteCreate, ClienteUpdate, ClienteOut } from "@/client"
import { useQueryClient } from "@tanstack/react-query"
import { toaster } from "@/components/ui/toaster"
 

const schema = z.object({
  tipo_cliente: z.enum(["persona", "empresa"]),
  tipo_documento: z.string().min(1, "Campo requerido"),
  numero_documento: z.string().min(1),
  nacionalidad: z.string().optional(),
  nombre: z.string().min(1),
  apellido_1: z.string().optional(),
  apellido_2: z.string().optional(),
  sexo: z.string().optional(),
  fecha_nacimiento: z.string().optional(),
  telefono: z.string().min(5),
  email: z.email(),
})

type FormData = z.infer<typeof schema>

type ClienteModalProps = {
  isOpen: boolean
  onClose: () => void
  initialData?: ClienteOut
}

const tipoClienteOptions = createListCollection({
  items: [
    { label: "Persona", value: "persona" },
    { label: "Empresa", value: "empresa" },
  ],
})

const documentosPersona = createListCollection({
  items: [
    { label: "Cedula", value: "cédula" },
    { label: "Pasaporte", value: "pasaporte" },
  ],
})

const documentosEmpresa = createListCollection({
  items: [{ label: "RNC", value: "rnc" }],
})

function getDefaultDocument(tipo: "persona" | "empresa") {
  return tipo === "empresa" ? "rnc" : "cédula"
}

export function ClienteModal({ isOpen, onClose, initialData }: ClienteModalProps) {
  const queryClient = useQueryClient()
   
  // Declaramos el form
  const form = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: initialData
      ? {
          tipo_cliente: initialData.tipo_cliente ?? "persona",
          tipo_documento:
            initialData.tipo_documento ?? getDefaultDocument(initialData.tipo_cliente ?? "persona"),
          numero_documento: initialData.numero_documento ?? "",
          nombre: initialData.nombre ?? "",
          telefono: initialData.telefono ?? "",
          email: initialData.email ?? "",
          nacionalidad: initialData.nacionalidad ?? "",
          apellido_1: initialData.apellido_1 ?? "",
          apellido_2: initialData.apellido_2 ?? "",
          sexo: initialData.sexo ?? "",
          fecha_nacimiento: initialData.fecha_nacimiento
            ? new Date(initialData.fecha_nacimiento).toISOString().split("T")[0]
            : "",
        }
      : {
          tipo_cliente: "persona",
          tipo_documento: "cédula",
        },
  })

  const { register, control, watch, reset, setValue, formState: { errors } } = form
  const tipoCliente = watch("tipo_cliente")

  // Si cambia el tipo de cliente, actualiza el tipo de documento por defecto
  useEffect(() => {
    setValue("tipo_documento", getDefaultDocument(tipoCliente))
  }, [tipoCliente, setValue])

  // Reseteo con datos iniciales cuando cambian
  useEffect(() => {
   if (isOpen) {
    if (initialData) {
      // Editar cliente
      reset({
        tipo_cliente: initialData.tipo_cliente ?? "persona",
        tipo_documento:
          initialData.tipo_documento ?? getDefaultDocument(initialData.tipo_cliente ?? "persona"),
        numero_documento: initialData.numero_documento ?? "",
        nombre: initialData.nombre ?? "",
        telefono: initialData.telefono ?? "",
        email: initialData.email ?? "",
        nacionalidad: initialData.nacionalidad ?? "",
        apellido_1: initialData.apellido_1 ?? "",
        apellido_2: initialData.apellido_2 ?? "",
        sexo: initialData.sexo ?? "",
        fecha_nacimiento: initialData.fecha_nacimiento
          ? new Date(initialData.fecha_nacimiento).toISOString().split("T")[0]
          : "",
      })
    } else {
      // Nuevo cliente: resetear con valores por defecto
      reset({
        tipo_cliente: "persona",
        tipo_documento: "cédula",
        numero_documento: "",
        nombre: "",
        telefono: "",
        email: "",
        nacionalidad: "",
        apellido_1: "",
        apellido_2: "",
        sexo: "",
        fecha_nacimiento: "",
      })
    }
  }
}, [isOpen, initialData, reset])

  // Submit handler tipado correctamente
  const onSubmit: SubmitHandler<FormData> = async (data) => {
    try {
      if (initialData?.id) {
        await ClientesService.clientesActualizarCliente(initialData.id, {
          ...data,
          id: initialData.id,
          fecha_alta: initialData.fecha_alta,
          empresa_id: initialData.empresa_id,
          nacionalidad: data.nacionalidad ?? null,
          apellido_1: data.apellido_1 ?? null,
          apellido_2: data.apellido_2 ?? null,
          sexo: data.sexo ?? null,
          fecha_nacimiento: data.fecha_nacimiento ?? null,
        } as ClienteUpdate)

        toaster.create({ type: "success", title: "Cliente actualizado" })
      } else {
        const sanitizedData: ClienteCreate = {
          ...data,
          tipo_cliente: data.tipo_cliente as TipoCliente,
          nacionalidad: data.nacionalidad ?? null,
          apellido_1: data.apellido_1 ?? null,
          apellido_2: data.apellido_2 ?? null,
          sexo: data.sexo ?? null,
          fecha_nacimiento: data.fecha_nacimiento ?? null,
          
        }
        await ClientesService.clientesCrearClienteConContacto(sanitizedData)
        toaster.create({ type: "success", title: "Cliente creado" })
      }
      await queryClient.invalidateQueries({ queryKey: ["clientes"] })
      onClose()
    } 
    catch (error: any) {
      
      const detail = error?.body?.detail || error?.message || "Error inesperado"

      toaster.create({
        type: "error",
        title: "Error al guardar cliente",
        description: typeof detail === "string" ? detail : JSON.stringify(detail),
      })
}
  }

  return (
    <Dialog.Root open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Backdrop />
      <Dialog.Positioner>
        <Dialog.Content maxW="6xl">
          <Dialog.Header>
            <Dialog.Title>{initialData ? "Editar Cliente" : "Nuevo Cliente"}</Dialog.Title>
          </Dialog.Header>

          <form id="cliente-form" onSubmit={form.handleSubmit(onSubmit)}>
            <Dialog.Body>
              {/* GRID DE 3 COLUMNAS */}
              <Grid templateColumns={{ base: "1fr", md: "repeat(3, 1fr)" }} gap={4}>
                {/* TIPO CLIENTE */}
                <Field.Root invalid={!!errors.tipo_cliente}>
                  <Field.Label>Tipo de cliente</Field.Label>
                  <Controller
                    control={control}
                    name="tipo_cliente"
                    render={({ field }) => (
                      <Select.Root
                        name={field.name}
                        value={field.value ? [field.value] : []}
                        onValueChange={({ value }) => field.onChange(value[0] || "")}
                        onInteractOutside={() => field.onBlur()}
                        collection={tipoClienteOptions}
                      >
                        <Select.HiddenSelect />
                        <Select.Control>
                          <Select.Trigger>
                            <Select.ValueText placeholder="Selecciona tipo" />
                          </Select.Trigger>
                          <Select.IndicatorGroup>
                            <Select.Indicator />
                          </Select.IndicatorGroup>
                        </Select.Control>
                        <Select.Positioner>
                          <Select.Content>
                            {tipoClienteOptions.items.map((item) => (
                              <Select.Item key={item.value} item={item}>
                                {item.label}
                                <Select.ItemIndicator />
                              </Select.Item>
                            ))}
                          </Select.Content>
                        </Select.Positioner>
                      </Select.Root>
                    )}
                  />
                  <Field.ErrorText>{errors.tipo_cliente?.message}</Field.ErrorText>
                </Field.Root>

                {/* TIPO DOCUMENTO */}
                <Field.Root invalid={!!errors.tipo_documento}>
                  <Field.Label>Tipo de documento</Field.Label>
                  <Controller
                    name="tipo_documento"
                    control={control}
                    render={({ field }) => {
                      const docs = tipoCliente === "empresa" ? documentosEmpresa : documentosPersona
                      return (
                        <Select.Root
                          value={field.value ? [field.value] : []}
                          onValueChange={({ value }) => field.onChange(value[0] || "")}
                          onInteractOutside={() => field.onBlur()}
                          collection={docs}
                        >
                          <Select.HiddenSelect />
                          <Select.Control>
                            <Select.Trigger>
                              <Select.ValueText placeholder="Selecciona documento" />
                            </Select.Trigger>
                            <Select.IndicatorGroup>
                              <Select.Indicator />
                            </Select.IndicatorGroup>
                          </Select.Control>
                          <Select.Positioner>
                            <Select.Content>
                              {docs.items.map((item) => (
                                <Select.Item key={item.value} item={item}>
                                  {item.label}
                                  <Select.ItemIndicator />
                                </Select.Item>
                              ))}
                            </Select.Content>
                          </Select.Positioner>
                        </Select.Root>
                      )
                    }}
                  />
                  <Field.ErrorText>{errors.tipo_documento?.message}</Field.ErrorText>
                </Field.Root>

                <Field.Root>
                  <Field.Label>Número de documento</Field.Label>
                  <Input {...register("numero_documento")} />
                </Field.Root>

                <Field.Root>
                  <Field.Label>Nacionalidad</Field.Label>
                  <Input {...register("nacionalidad")} />
                </Field.Root>

                {/* FILA: NOMBRE Y APELLIDOS */}
                <Field.Root>
                  <Field.Label>Nombre</Field.Label>
                  <Input {...register("nombre")} />
                </Field.Root>

                {tipoCliente === "persona" && (
                  <>
                    <Field.Root>
                      <Field.Label>Primer apellido</Field.Label>
                      <Input {...register("apellido_1")} />
                    </Field.Root>
                    <Field.Root>
                      <Field.Label>Segundo apellido</Field.Label>
                      <Input {...register("apellido_2")} />
                    </Field.Root>
                  </>
                )}

                {tipoCliente === "persona" && (
                  <>
                    <Field.Root>
                      <Field.Label>Sexo</Field.Label>
                      <Input {...register("sexo")} />
                    </Field.Root>
                    <Field.Root>
                      <Field.Label>Fecha de nacimiento</Field.Label>
                      <Input type="date" {...register("fecha_nacimiento")} />
                    </Field.Root>
                  </>
                )}

                <Field.Root>
                  <Field.Label>Teléfono</Field.Label>
                  <Input {...register("telefono")} />
                </Field.Root>

                <Field.Root>
                  <Field.Label>Email</Field.Label>
                  <Input {...register("email")} />
                </Field.Root>
              </Grid>
            </Dialog.Body>
          </form>

          {/* FOOTER */}
          <Dialog.Footer>
            <Flex w="100%" justify="flex-end" gap={2}>
              <Button variant="outline" onClick={onClose}>
                Cancelar
              </Button>
              <Button type="submit" form="cliente-form" colorScheme="teal">
                Guardar
              </Button>
            </Flex>
          </Dialog.Footer>
        </Dialog.Content>
      </Dialog.Positioner>
    </Dialog.Root>
  )
}
