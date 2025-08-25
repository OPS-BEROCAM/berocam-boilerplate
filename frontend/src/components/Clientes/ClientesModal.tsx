import {
  Button,
  Dialog,
  Field,
  Input,
  Select,
  createListCollection,
  Flex,
  Grid,
  Text,
} from "@chakra-ui/react"
import { useEffect } from "react"
import { Controller, SubmitHandler, useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import {
  ClientesService,
  TipoCliente,
  ContactosService,
} from "@/client"
import type { ClienteCreate, ClienteUpdate, ClienteOut } from "@/client"
import { useQueryClient } from "@tanstack/react-query"
import { toaster } from "@/components/ui/toaster"
 

const schema = z.object({
  tipo_cliente: z.enum(["persona", "empresa"]),
  tipo_documento: z.string().min(1, "Campo requerido"),
  numero_documento: z.string().min(1, "Campo requerido"),
  nacionalidad: z.string().optional(),
  nombre: z.string().min(1, "Campo requerido"),
  apellido_1: z.string().optional(),
  apellido_2: z.string().optional(),
  sexo: z.string().optional(),
  fecha_nacimiento: z.string().optional(),
  telefono: z.string().min(5, "Campo requerido"),
  email: z.email(),
})

type FormData = z.infer<typeof schema>

type ClienteModalProps = {
  isOpen: boolean
  onClose: () => void
  initialData?: ClienteOut
  /** Si se pasa, tras crear el cliente se crea también Contacto(user_id, cliente_id) */
  linkWithUserId?: string
  /** Callback al guardar correctamente (crear/editar) */
  onSaved?: (cliente: ClienteOut) => void
}

const tipoClienteOptions = createListCollection({
  items: [
    { label: "Persona", value: "persona" },
    { label: "Empresa", value: "empresa" },
  ],
})

const documentosPersona = createListCollection({
  items: [
    { label: "Cédula", value: "cédula" },
    { label: "Pasaporte", value: "pasaporte" },
    { label: "DNI", value: "DNI" },
  ],
})

const documentosEmpresa = createListCollection({
  items: [{ label: "RNC", value: "rnc" }],
})

function getDefaultDocument(tipo: "persona" | "empresa") {
  return tipo === "empresa" ? "rnc" : "cédula"
}

export function ClienteModal({
  isOpen,
  onClose,
  initialData,
  linkWithUserId,
  onSaved,
}: ClienteModalProps) {
  const queryClient = useQueryClient()
   
  // Declaramos el form
  const form = useForm<FormData>({
    resolver: zodResolver(schema),
    defaultValues: initialData
      ? {
        tipo_cliente: (initialData.tipo_cliente as any) ?? "persona",
        tipo_documento:
          initialData.tipo_documento ??
          getDefaultDocument((initialData.tipo_cliente as any) ?? "persona"),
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
        numero_documento: "",
        nombre: "",
        telefono: "",
        email: "",
        nacionalidad: "",
        apellido_1: "",
        apellido_2: "",
        sexo: "",
        fecha_nacimiento: "",
      },
  })

  const {
    register,
    control,
    watch,
    reset,
    setValue,
    formState: { errors },
  } = form

  const tipoCliente = watch("tipo_cliente")

  // Cambia tipo_documento por defecto al cambiar tipo_cliente
  useEffect(() => {
    setValue("tipo_documento", getDefaultDocument(tipoCliente as any))
  }, [tipoCliente, setValue])

  // Rehidratar valores cada vez que se abre/cambian props
  useEffect(() => {
    if (!isOpen) return
    if (initialData) {
      reset({
        tipo_cliente: (initialData.tipo_cliente as any) ?? "persona",
        tipo_documento:
          initialData.tipo_documento ??
          getDefaultDocument((initialData.tipo_cliente as any) ?? "persona"),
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
  }, [isOpen, initialData, reset])

  const onSubmit: SubmitHandler<FormData> = async (data) => {
    try {
      if (initialData?.id) {
        // UPDATE
        const updatePayload: ClienteUpdate = {
          ...data,
          tipo_cliente: data.tipo_cliente as TipoCliente, 
          id: initialData.id,
          fecha_alta: initialData.fecha_alta,
          empresa_id: initialData.empresa_id,
          nacionalidad: data.nacionalidad ?? null,
          apellido_1: data.apellido_1 ?? null,
          apellido_2: data.apellido_2 ?? null,
          sexo: data.sexo ?? null,
          fecha_nacimiento: data.fecha_nacimiento ?? null,
        } 

        const updated = await ClientesService.clientesActualizarCliente(
          initialData.id,
          updatePayload
        )
        toaster.create({ type: "success", title: "Cliente actualizado" })
        await queryClient.invalidateQueries({ queryKey: ["clientes"] })
        onSaved?.(updated as any)
        onClose()
        return
      }

      // CREATE
      const createPayload: ClienteCreate = {
        ...data,
        tipo_cliente: data.tipo_cliente as TipoCliente,
        nacionalidad: data.nacionalidad ?? null,
        apellido_1: data.apellido_1 ?? null,
        apellido_2: data.apellido_2 ?? null,
        sexo: data.sexo ?? null,
        fecha_nacimiento: data.fecha_nacimiento ?? null,
      }
      const created = await ClientesService.clientesCrearCliente(createPayload)

      // Vincular contacto si se pidió
      if (linkWithUserId) {
        try {
          await ContactosService.contactosCrearContacto({
            user_id: linkWithUserId,
            cliente_id: String((created as any).id),
            principal: true,
          } as any)
        } catch (e: any) {
          // Ignorar 409 (ya existe)
          if ((e?.response?.status ?? e?.status) !== 409) throw e
        }
      }

      toaster.create({ type: "success", title: "Cliente creado" })
      await queryClient.invalidateQueries({ queryKey: ["clientes"] })
      onSaved?.(created as any)
      onClose()
    } catch (error: any) {
      // Mensaje de error unificado y más informativo
      const rawDetail =
        error?.body?.detail ??
        error?.response?.data?.detail ??
        error?.message ??
        "Error al guardar cliente"

      const detail =
        typeof rawDetail === "string"
          ? rawDetail
          : Array.isArray(rawDetail)
          ? rawDetail.map((d: any) => d?.msg ?? JSON.stringify(d)).join(", ")
          : JSON.stringify(rawDetail)

      toaster.create({
        type: "error",
        title: "Error al guardar cliente",
        description: detail,
      })
      console.error(error)
    }
  }

  return (
    <Dialog.Root open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Backdrop />
      <Dialog.Positioner>
        <Dialog.Content maxW="6xl" bg="white">
          <Dialog.Header>
            <Dialog.Title>{initialData ? "Editar Cliente" : "Nuevo Cliente"}</Dialog.Title>
          </Dialog.Header>

          {/* Si algo fuese mal, que no quede vacío */}
          {!isOpen ? (
            <Text px={6} py={4}>Cargando…</Text>
          ) : (
            <form id="cliente-form" onSubmit={form.handleSubmit(onSubmit)}>
              <Dialog.Body>
                <Grid templateColumns={{ base: "1fr", md: "repeat(3, 1fr)" }} gap={4}>
                  {/* Tipo cliente */}
                  <Field.Root invalid={!!errors.tipo_cliente}>
                    <Field.Label>Tipo de cliente</Field.Label>
                    <Controller
                      control={control}
                      name="tipo_cliente"
                      render={({ field }) => (
                        <Select.Root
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

                  {/* Tipo documento */}
                  <Field.Root invalid={!!errors.tipo_documento}>
                    <Field.Label>Tipo de documento</Field.Label>
                    <Controller
                      name="tipo_documento"
                      control={control}
                      render={({ field }) => {
                        const docs =
                          (watch("tipo_cliente") as any) === "empresa"
                            ? documentosEmpresa
                            : documentosPersona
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

                  <Field.Root invalid={!!errors.numero_documento}>
                    <Field.Label>Número de documento</Field.Label>
                    <Input {...register("numero_documento")} />
                    <Field.ErrorText>{errors.numero_documento?.message}</Field.ErrorText>
                  </Field.Root>

                  <Field.Root>
                    <Field.Label>Nacionalidad</Field.Label>
                    <Input {...register("nacionalidad")} />
                  </Field.Root>

                  <Field.Root invalid={!!errors.nombre}>
                    <Field.Label>Nombre</Field.Label>
                    <Input {...register("nombre")} />
                    <Field.ErrorText>{errors.nombre?.message}</Field.ErrorText>
                  </Field.Root>

                  {(watch("tipo_cliente") as any) === "persona" && (
                    <>
                      <Field.Root>
                        <Field.Label>Primer apellido</Field.Label>
                        <Input {...register("apellido_1")} />
                      </Field.Root>
                      <Field.Root>
                        <Field.Label>Segundo apellido</Field.Label>
                        <Input {...register("apellido_2")} />
                      </Field.Root>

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

                  <Field.Root invalid={!!errors.telefono}>
                    <Field.Label>Teléfono</Field.Label>
                    <Input {...register("telefono")} />
                    <Field.ErrorText>{errors.telefono?.message}</Field.ErrorText>
                  </Field.Root>

                  <Field.Root invalid={!!errors.email}>
                    <Field.Label>Email</Field.Label>
                    <Input {...register("email")} />
                    <Field.ErrorText>{errors.email?.message}</Field.ErrorText>
                  </Field.Root>
                </Grid>
              </Dialog.Body>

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
            </form>
          )}
        </Dialog.Content>
      </Dialog.Positioner>
    </Dialog.Root>
  )
}
