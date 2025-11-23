import {
  Button,
  Dialog,
  Field,
  Input,
  Select,
  Switch,
  createListCollection,
  Flex,
  Grid,
  Text,
} from "@chakra-ui/react"
import { useEffect, useMemo } from "react"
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
import { parsePhoneNumberFromString } from "libphonenumber-js"
import { PhoneField } from "@/components/ui/PhoneField"
import { useTranslation } from "react-i18next"

// -----------------------------
// Utilidades de normalización
// -----------------------------
const toStrOrNull = (v: unknown): string | null =>
  typeof v === "string" && v.trim() !== "" ? v.trim() : null

const toDateStrOrNull = (v: unknown): string | null =>
  typeof v === "string" && v.trim() !== "" ? v : null

function getDefaultDocument(tipo: "persona" | "empresa") {
  return tipo === "empresa" ? "rnc" : "cédula"
}

type FormValues = {
  factura_oficial?: boolean
  tipo_cliente: "persona" | "empresa"
  tipo_documento?: string
  numero_documento?: string
  nacionalidad?: string
  nombre: string
  apellido_1?: string
  apellido_2?: string
  sexo?: string
  fecha_nacimiento?: string
  telefono?: string
  email: string
}

type ClienteModalProps = {
  isOpen: boolean
  onClose: () => void
  initialData?: ClienteOut
  linkWithUserId?: string
  onSaved?: (cliente: ClienteOut) => void
}

export function ClienteModal({
  isOpen,
  onClose,
  initialData,
  linkWithUserId,
  onSaved,
}: ClienteModalProps) {
  const { t } = useTranslation("userSettings")
  const queryClient = useQueryClient()

  // -----------------------------
  // Zod schema con i18n
  // -----------------------------
  const schema = useMemo(
    () =>
      z
        .object({
          factura_oficial: z.boolean().optional(),
          tipo_cliente: z.enum(["persona", "empresa"]),
          tipo_documento: z.string().optional(),
          numero_documento: z.string().optional(),
          nacionalidad: z.string().optional(),
          nombre: z
            .string()
            .min(1, t("clientModal.validation.required")),
          apellido_1: z.string().optional(),
          apellido_2: z.string().optional(),
          sexo: z.string().optional(),
          fecha_nacimiento: z.string().optional(),
          telefono: z.string().optional(), // opcional
          email: z
            .string()
            .email(t("clientModal.validation.email")),
        })
        .superRefine((val, ctx) => {
          // Reglas de factura oficial
          if (val.factura_oficial) {
            if (!val.tipo_documento?.trim()) {
              ctx.addIssue({
                code: z.ZodIssueCode.custom,
                path: ["tipo_documento"],
                message: t(
                  "clientModal.validation.officialInvoiceDocTypeRequired",
                ),
              })
            }
            if (!val.numero_documento?.trim()) {
              ctx.addIssue({
                code: z.ZodIssueCode.custom,
                path: ["numero_documento"],
                message: t(
                  "clientModal.validation.officialInvoiceDocNumberRequired",
                ),
              })
            }
            if (
              val.tipo_cliente === "empresa" &&
              (val.tipo_documento ?? "").toLowerCase() !== "rnc"
            ) {
              ctx.addIssue({
                code: z.ZodIssueCode.custom,
                path: ["tipo_documento"],
                message: t(
                  "clientModal.validation.officialInvoiceCompanyMustBeRnc",
                ),
              })
            }
          }

          // Validación de teléfono (opcional, pero si viene, que sea válido)
          if (val.telefono && val.telefono.trim() !== "") {
            const raw = val.telefono.trim()
            try {
              const phone = parsePhoneNumberFromString(raw)
              if (!phone || !phone.isValid()) {
                ctx.addIssue({
                  code: z.ZodIssueCode.custom,
                  path: ["telefono"],
                  message: t("clientModal.validation.phoneInvalid"),
                })
              }
            } catch {
              ctx.addIssue({
                code: z.ZodIssueCode.custom,
                path: ["telefono"],
                message: t("clientModal.validation.phoneInvalid"),
              })
            }
          }
        }),
    [t],
  )

  const tipoClienteOptions = useMemo(
    () =>
      createListCollection({
        items: [
          {
            label: t("clientModal.options.clientType.person"),
            value: "persona",
          },
          {
            label: t("clientModal.options.clientType.company"),
            value: "empresa",
          },
        ],
      }),
    [t],
  )

  const documentosPersona = useMemo(
    () =>
      createListCollection({
        items: [
          {
            label: t("clientModal.options.documentType.cedula"),
            value: "cédula",
          },
          {
            label: t("clientModal.options.documentType.passport"),
            value: "pasaporte",
          },
          {
            label: t("clientModal.options.documentType.dni"),
            value: "DNI",
          },
        ],
      }),
    [t],
  )

  const documentosEmpresa = useMemo(
    () =>
      createListCollection({
        items: [
          {
            label: t("clientModal.options.documentType.rnc"),
            value: "rnc",
          },
        ],
      }),
    [t],
  )

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: initialData
      ? {
          factura_oficial: (initialData as any).factura_oficial ?? false,
          tipo_cliente: (initialData.tipo_cliente as any) ?? "persona",
          tipo_documento:
            initialData.tipo_documento ??
            getDefaultDocument(
              (initialData.tipo_cliente as any) ?? "persona",
            ),
          numero_documento: initialData.numero_documento ?? "",
          nombre: initialData.nombre ?? "",
          telefono: initialData.telefono ?? undefined,
          email: initialData.email ?? "",
          nacionalidad: initialData.nacionalidad ?? "",
          apellido_1: initialData.apellido_1 ?? "",
          apellido_2: initialData.apellido_2 ?? "",
          sexo: initialData.sexo ?? "",
          fecha_nacimiento: initialData.fecha_nacimiento
            ? new Date(initialData.fecha_nacimiento)
                .toISOString()
                .split("T")[0]
            : undefined,
        }
      : {
          factura_oficial: false,
          tipo_cliente: "persona",
          tipo_documento: "cédula",
          numero_documento: "",
          nombre: "",
          telefono: undefined,
          email: "",
          nacionalidad: "",
          apellido_1: "",
          apellido_2: "",
          sexo: "",
          fecha_nacimiento: undefined,
        },
  })

  const {
    register,
    control,
    watch,
    reset,
    setValue,
    getValues,
    setError,
    formState: { errors, isSubmitting },
  } = form

  const tipoCliente = watch("tipo_cliente")
  const facturaObligatoria = watch("factura_oficial")

  // Cambia documento por defecto al cambiar tipo_cliente
  useEffect(() => {
    const current = getValues("tipo_documento")
    if (tipoCliente === "empresa") {
      if ((current ?? "").toLowerCase() !== "rnc") {
        setValue("tipo_documento", "rnc")
      }
    } else {
      if (!current || (current ?? "").toLowerCase() === "rnc") {
        setValue("tipo_documento", "cédula")
      }
    }
  }, [tipoCliente, setValue, getValues])

  // Si se activa factura y es empresa, forzar RNC
  useEffect(() => {
    if (facturaObligatoria && tipoCliente === "empresa") {
      setValue("tipo_documento", "rnc")
    }
  }, [facturaObligatoria, tipoCliente, setValue])

  // Rehidratar cuando se abre/cambian props
  useEffect(() => {
    if (!isOpen) return
    if (initialData) {
      reset({
        factura_oficial: (initialData as any).factura_oficial ?? false,
        tipo_cliente: (initialData.tipo_cliente as any) ?? "persona",
        tipo_documento:
          initialData.tipo_documento ??
          getDefaultDocument(
            (initialData.tipo_cliente as any) ?? "persona",
          ),
        numero_documento: initialData.numero_documento ?? "",
        nombre: initialData.nombre ?? "",
        telefono: initialData.telefono ?? undefined,
        email: initialData.email ?? "",
        nacionalidad: initialData.nacionalidad ?? "",
        apellido_1: initialData.apellido_1 ?? "",
        apellido_2: initialData.apellido_2 ?? "",
        sexo: initialData.sexo ?? "",
        fecha_nacimiento: initialData.fecha_nacimiento
          ? new Date(initialData.fecha_nacimiento)
              .toISOString()
              .split("T")[0]
          : undefined,
      })
    } else {
      reset({
        factura_oficial: false,
        tipo_cliente: "persona",
        tipo_documento: "cédula",
        numero_documento: "",
        nombre: "",
        telefono: undefined,
        email: "",
        nacionalidad: "",
        apellido_1: "",
        apellido_2: "",
        sexo: "",
        fecha_nacimiento: undefined,
      })
    }
  }, [isOpen, initialData, reset])

  const onSubmit: SubmitHandler<FormValues> = async (data) => {
    try {
      if (initialData?.id) {
        // UPDATE
        const updatePayload: ClienteUpdate = {
          ...data,
          tipo_cliente: data.tipo_cliente as TipoCliente,
          id: initialData.id,
          fecha_alta: initialData.fecha_alta,
          empresa_id: initialData.empresa_id,
          nacionalidad: toStrOrNull(data.nacionalidad),
          apellido_1: toStrOrNull(data.apellido_1),
          apellido_2: toStrOrNull(data.apellido_2),
          sexo: toStrOrNull(data.sexo),
          fecha_nacimiento: toDateStrOrNull(data.fecha_nacimiento),
          telefono: toStrOrNull(data.telefono),
          factura_oficial: !!data.factura_oficial,
          tipo_documento: toStrOrNull(data.tipo_documento),
          numero_documento: toStrOrNull(data.numero_documento),
        }

        const updated = await ClientesService.clientesActualizarCliente(
          initialData.id,
          updatePayload,
        )
        toaster.create({
          type: "success",
          title: t("clientModal.messages.successUpdate"),
        })
        await queryClient.invalidateQueries({ queryKey: ["clientes"] })
        onSaved?.(updated as any)
        onClose()
        return
      }

      // CREATE
      const createPayload: ClienteCreate = {
        ...data,
        tipo_cliente: data.tipo_cliente as TipoCliente,
        nacionalidad: toStrOrNull(data.nacionalidad),
        apellido_1: toStrOrNull(data.apellido_1),
        apellido_2: toStrOrNull(data.apellido_2),
        sexo: toStrOrNull(data.sexo),
        fecha_nacimiento: toDateStrOrNull(data.fecha_nacimiento),
        telefono: toStrOrNull(data.telefono),
        factura_oficial: !!data.factura_oficial,
        tipo_documento: toStrOrNull(data.tipo_documento),
        numero_documento: toStrOrNull(data.numero_documento),
      }

      const created = await ClientesService.clientesCrearCliente(createPayload)

      if (linkWithUserId) {
        try {
          await ContactosService.contactosCrearContacto({
            user_id: linkWithUserId,
            cliente_id: String((created as any).id),
            principal: true,
          } as any)
        } catch (e: any) {
          if ((e?.response?.status ?? e?.status) !== 409) throw e
        }
      }

      toaster.create({
        type: "success",
        title: t("clientModal.messages.successCreate"),
      })
      await queryClient.invalidateQueries({ queryKey: ["clientes"] })
      onSaved?.(created as any)
      onClose()
    } catch (error: any) {
      // --- Extraer detalle de error de distintas fuentes posibles ---
      const rawDetail =
        error?.body?.detail ??
        error?.response?.data?.detail ??
        error?.detail ??
        error?.message ??
        t("clientModal.messages.saveErrorTitle")

      // --- Si es un array (como devuelve FastAPI 422) ---
      if (Array.isArray(rawDetail)) {
        let anyFieldError = false

        for (const err of rawDetail) {
          const loc = err?.loc ?? err?.location
          const msg = err?.msg ?? err?.message ?? "Valor no válido"

          if (Array.isArray(loc)) {
            // Ej: ["body", "numero_telefono"] o ["body", "cliente", "numero_telefono"]
            const fieldName =
              (loc.includes("body")
                ? loc[loc.length - 1]
                : loc[1]) ?? loc[loc.length - 1]

            if (fieldName && fieldName in getValues()) {
              anyFieldError = true

              // --- Mapear códigos del backend a mensajes legibles ---
              let friendlyMsg = msg
              if (msg === "PHONE_INVALID") {
                friendlyMsg = t("clientModal.validation.phoneInvalid")
              } else if (msg === "value_error.phone") {
                friendlyMsg = t(
                  "clientModal.validation.phoneFormatInvalid",
                )
              }

              // --- Asignar error al campo correspondiente ---
              setError(fieldName as keyof FormValues, {
                type: "server",
                message: friendlyMsg,
              })
            }
          }
        }

        if (anyFieldError) {
          // Ya mostramos los mensajes bajo cada campo, no hace falta toast genérico
          return
        }
      }

      // --- Si no es un array, fallback: toast genérico ---
      const detail =
        typeof rawDetail === "string"
          ? rawDetail
          : Array.isArray(rawDetail)
          ? rawDetail
              .map((d: any) => d?.msg ?? JSON.stringify(d))
              .join(", ")
          : JSON.stringify(rawDetail)

      toaster.create({
        type: "error",
        title: t("clientModal.messages.saveErrorTitle"),
        description: detail,
      })

      console.error(error)
    }
  }

  return (
    <Dialog.Root
      open={isOpen}
      onOpenChange={(open) => !open && onClose()}
    >
      <Dialog.Backdrop />
      <Dialog.Positioner>
        <Dialog.Content maxW="6xl" bg="white">
          <Dialog.Header>
            <Dialog.Title>
              {initialData
                ? t("clientModal.title.edit")
                : t("clientModal.title.create")}
            </Dialog.Title>
          </Dialog.Header>

          {!isOpen ? (
            <Text px={6} py={4}>
              {t("clientModal.loading")}
            </Text>
          ) : (
            <form
              id="cliente-form"
              onSubmit={form.handleSubmit(onSubmit)}
            >
              <Dialog.Body>
                <fieldset
                  disabled={isSubmitting}
                  style={{ border: 0, padding: 0, margin: 0 }}
                >
                  <Grid
                    templateColumns={{
                      base: "1fr",
                      md: "repeat(3, 1fr)",
                    }}
                    gap={4}
                  >
                    {/* Tipo cliente */}
                    <Field.Root invalid={!!errors.tipo_cliente}>
                      <Field.Label>
                        {t("clientModal.fields.clientType")}
                      </Field.Label>
                      <Controller
                        control={control}
                        name="tipo_cliente"
                        render={({ field }) => (
                          <Select.Root
                            value={field.value ? [field.value] : []}
                            onValueChange={({ value }) =>
                              field.onChange(value[0] || "")
                            }
                            onInteractOutside={() => field.onBlur()}
                            collection={tipoClienteOptions}
                          >
                            <Select.HiddenSelect />
                            <Select.Control>
                              <Select.Trigger>
                                <Select.ValueText
                                  placeholder={t(
                                    "clientModal.fields.clientTypePlaceholder",
                                  )}
                                />
                              </Select.Trigger>
                              <Select.IndicatorGroup>
                                <Select.Indicator />
                              </Select.IndicatorGroup>
                            </Select.Control>
                            <Select.Positioner>
                              <Select.Content>
                                {tipoClienteOptions.items.map(
                                  (item) => (
                                    <Select.Item
                                      key={item.value}
                                      item={item}
                                    >
                                      {item.label}
                                      <Select.ItemIndicator />
                                    </Select.Item>
                                  ),
                                )}
                              </Select.Content>
                            </Select.Positioner>
                          </Select.Root>
                        )}
                      />
                      <Field.ErrorText>
                        {errors.tipo_cliente?.message}
                      </Field.ErrorText>
                    </Field.Root>

                    {/* Tipo documento */}
                    <Field.Root invalid={!!errors.tipo_documento}>
                      <Field.Label>
                        {t("clientModal.fields.documentType")}
                      </Field.Label>
                      <Controller
                        name="tipo_documento"
                        control={control}
                        render={({ field }) => {
                          const docs =
                            (watch("tipo_cliente") as any) ===
                            "empresa"
                              ? documentosEmpresa
                              : documentosPersona
                          return (
                            <Select.Root
                              value={field.value ? [field.value] : []}
                              onValueChange={({ value }) =>
                                field.onChange(value[0] || "")
                              }
                              onInteractOutside={() => field.onBlur()}
                              collection={docs}
                            >
                              <Select.HiddenSelect />
                              <Select.Control>
                                <Select.Trigger>
                                  <Select.ValueText
                                    placeholder={t(
                                      "clientModal.fields.documentTypePlaceholder",
                                    )}
                                  />
                                </Select.Trigger>
                                <Select.IndicatorGroup>
                                  <Select.Indicator />
                                </Select.IndicatorGroup>
                              </Select.Control>
                              <Select.Positioner>
                                <Select.Content>
                                  {docs.items.map((item) => (
                                    <Select.Item
                                      key={item.value}
                                      item={item}
                                    >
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
                      <Field.ErrorText>
                        {errors.tipo_documento?.message}
                      </Field.ErrorText>
                    </Field.Root>

                    {/* Número de documento */}
                    <Field.Root invalid={!!errors.numero_documento}>
                      <Field.Label>
                        {t("clientModal.fields.documentNumber")}
                      </Field.Label>
                      <Input
                        {...register("numero_documento", {
                          setValueAs: (v) =>
                            typeof v === "string" &&
                            v.trim() === ""
                              ? undefined
                              : v,
                        })}
                      />
                      <Field.ErrorText>
                        {errors.numero_documento?.message}
                      </Field.ErrorText>
                    </Field.Root>

                    {/* Factura oficial */}
                    <Field.Root>
                      <Field.Label>
                        {t("clientModal.fields.officialInvoice")}
                      </Field.Label>
                      <Controller
                        name="factura_oficial"
                        control={control}
                        render={({ field }) => (
                          <Switch.Root
                            checked={!!field.value}
                            onCheckedChange={(v: any) =>
                              field.onChange(
                                typeof v === "boolean"
                                  ? v
                                  : v?.checked,
                              )
                            }
                            onBlur={field.onBlur}
                          >
                            <Switch.HiddenInput name={field.name} />
                            <Switch.Control>
                              <Switch.Thumb />
                            </Switch.Control>
                            <Switch.Label ml="2">
                              {t(
                                "clientModal.fields.officialInvoiceToggle",
                              )}
                            </Switch.Label>
                          </Switch.Root>
                        )}
                      />
                      <Field.HelperText>
                        {t(
                          "clientModal.fields.officialInvoiceHelper",
                        )}
                      </Field.HelperText>
                    </Field.Root>

                    {/* Nacionalidad */}
                    <Field.Root>
                      <Field.Label>
                        {t("clientModal.fields.nationality")}
                      </Field.Label>
                      <Input
                        {...register("nacionalidad", {
                          setValueAs: (v) =>
                            typeof v === "string" &&
                            v.trim() === ""
                              ? undefined
                              : v,
                        })}
                      />
                    </Field.Root>

                    {/* Nombre */}
                    <Field.Root invalid={!!errors.nombre}>
                      <Field.Label>
                        {t("clientModal.fields.firstName")}
                      </Field.Label>
                      <Input {...register("nombre")} />
                      <Field.ErrorText>
                        {errors.nombre?.message}
                      </Field.ErrorText>
                    </Field.Root>

                    {/* Campos solo para persona */}
                    {(watch("tipo_cliente") as any) === "persona" && (
                      <>
                        <Field.Root>
                          <Field.Label>
                            {t("clientModal.fields.lastName1")}
                          </Field.Label>
                          <Input
                            {...register("apellido_1", {
                              setValueAs: (v) =>
                                typeof v === "string" &&
                                v.trim() === ""
                                  ? undefined
                                  : v,
                            })}
                          />
                        </Field.Root>
                        <Field.Root>
                          <Field.Label>
                            {t("clientModal.fields.lastName2")}
                          </Field.Label>
                          <Input
                            {...register("apellido_2", {
                              setValueAs: (v) =>
                                typeof v === "string" &&
                                v.trim() === ""
                                  ? undefined
                                  : v,
                            })}
                          />
                        </Field.Root>

                        <Field.Root>
                          <Field.Label>
                            {t("clientModal.fields.gender")}
                          </Field.Label>
                          <Input
                            {...register("sexo", {
                              setValueAs: (v) =>
                                typeof v === "string" &&
                                v.trim() === ""
                                  ? undefined
                                  : v,
                            })}
                          />
                        </Field.Root>

                        <Field.Root>
                          <Field.Label>
                            {t("clientModal.fields.birthDate")}
                          </Field.Label>
                          <Input
                            type="date"
                            {...register("fecha_nacimiento", {
                              setValueAs: (v) =>
                                typeof v === "string" &&
                                v.trim() === ""
                                  ? undefined
                                  : v,
                            })}
                          />
                        </Field.Root>
                      </>
                    )}

                    {/* Teléfono */}
                    <PhoneField
                      control={control}
                      name="telefono"
                      label={t("clientModal.fields.phone")}
                      defaultCountry="do"
                    />

                    {/* Email */}
                    <Field.Root invalid={!!errors.email}>
                      <Field.Label>
                        {t("clientModal.fields.email")}
                      </Field.Label>
                      <Input {...register("email")} />
                      <Field.ErrorText>
                        {errors.email?.message}
                      </Field.ErrorText>
                    </Field.Root>
                  </Grid>
                </fieldset>
              </Dialog.Body>

              <Dialog.Footer>
                <Flex w="100%" justify="flex-end" gap={2}>
                  <Button
                    variant="outline"
                    onClick={onClose}
                    disabled={isSubmitting}
                  >
                    {t("clientModal.buttons.cancel")}
                  </Button>
                  <Button
                    type="submit"
                    form="cliente-form"
                    colorScheme="teal"
                    disabled={isSubmitting}
                    aria-busy={isSubmitting}
                  >
                    {isSubmitting
                      ? t("clientModal.buttons.saving")
                      : t("clientModal.buttons.save")}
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
