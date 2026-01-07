import {
  Box,
  Button,
  Container,
  Flex,
  Grid,
  GridItem,
  Input,
  Textarea,
  Text,
  Image,
  HStack,
  IconButton,
  Spacer,
} from "@chakra-ui/react"
import { useEffect, useMemo, useRef, useState } from "react"
import { useForm, type SubmitHandler } from "react-hook-form"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"

// UTILIDADES/CLIENTE
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { Field } from "../ui/field"
import { EmpresasService, MediaService } from "@/client"
import { useDominio } from "@/hooks/useDominio"
import type {
  EmpresaOut,
  EmpresaUpdate,
  UploadResponse,
  Body_media_media_upload,
} from "@/client"

// ICONOS
import { AiOutlineUpload, AiOutlineDelete } from "react-icons/ai"

const TIMEZONE_OPTIONS = [
  "UTC",
  "Europe/Madrid",
  "Europe/Lisbon",
  "Europe/Paris",
  "Europe/London",
  "America/Santo_Domingo",
  "America/Mexico_City",
  "America/Bogota",
  "America/Caracas",
  "America/Lima",
  "America/Argentina/Buenos_Aires",
  "America/Sao_Paulo",
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Los_Angeles",
]

type Props = {
  /** Empresa actual a editar (datos iniciales y logo actual). */
  empresa: EmpresaOut
  /** Callback opcional al terminar de guardar. */
  onUpdated?: (e: EmpresaOut) => void
}

/** Modelo del formulario (React Hook Form). */
type FormValues = {
  dominio: string
  nombre: string
  email_contacto?: string | null
  telefono?: string | null
  timezone: string
  color_primario?: string | null
  restricciones_generales_cobertura?: string | null
  /**
   * Flags ocultos para habilitar "Guardar" aunque no se hayan tocado otros inputs:
   * - logo_changed: el usuario seleccionó un nuevo logo (preview local).
   * - color_changed: el usuario cambió el color (picker o texto).
   */
  logo_changed: boolean
  color_changed: boolean
}

/**
 * Formulario de datos generales y branding de la empresa.
 */
export const EmpresaGeneralBrandingForm = ({ empresa, onUpdated }: Props) => {
  const dominioRuta = useDominio()
  const [editMode, setEditMode] = useState(false)

  const { t } = useTranslation("empresaSettings")

  // Estado local de logo (antes de subir)
  const [pendingLogoFile, setPendingLogoFile] = useState<File | null>(null)
  const [pendingLogoPreviewUrl, setPendingLogoPreviewUrl] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  // React Hook Form
  const {
    register,
    handleSubmit,
    reset,
    setValue,
    formState,
    watch,
  } = useForm<FormValues>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      dominio: "",
      nombre: "",
      email_contacto: "",
      telefono: "",
      timezone: "UTC",
      color_primario: empresa.color_primario ?? "#0081FF",
      restricciones_generales_cobertura: "",
      logo_changed: false,
      color_changed: false,
    },
  })

  const { isSubmitting, isDirty, errors } = formState
  const logoChanged = watch("logo_changed")
  const colorChanged = watch("color_changed")
  const colorValue = watch("color_primario") ?? "#0081FF"
  const allTimezones = useMemo(() => {
    try {
      const supported =
        typeof Intl !== "undefined" &&
        typeof (Intl as any).supportedValuesOf === "function"
          ? (Intl as any).supportedValuesOf("timeZone")
          : null
      let list =
        Array.isArray(supported) && supported.length > 0
          ? supported
          : TIMEZONE_OPTIONS
      if (!list.includes("UTC")) {
        list = ["UTC", ...list]
      }
      return list
    } catch {
      return TIMEZONE_OPTIONS
    }
  }, [])
  // Sincroniza valores cuando cambia `empresa`
  useEffect(() => {
    const safeTimezone =
      allTimezones.includes(empresa.timezone ?? "") ? empresa.timezone ?? "UTC" : "UTC"
    reset({
      dominio: empresa.dominio ?? "",
      nombre: empresa.nombre ?? "",
      email_contacto: empresa.email_contacto ?? "",
      telefono: empresa.telefono ?? "",
      timezone: safeTimezone,
      color_primario: empresa.color_primario ?? "#0081FF",
      restricciones_generales_cobertura: empresa.restricciones_generales_cobertura ?? "",
      logo_changed: false,
      color_changed: false,
    })
    // Limpieza de la URL temporal
    if (pendingLogoPreviewUrl) URL.revokeObjectURL(pendingLogoPreviewUrl)
    setPendingLogoFile(null)
    setPendingLogoPreviewUrl(null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [empresa, reset])

  const toggleEdit = () => setEditMode((v) => !v)

  // Mutación: guardar cambios
  const mutation = useMutation({
    mutationFn: async (data: EmpresaUpdate) => {
      let newLogoBlobName: string | undefined

      // 1) Subir logo si hay uno pendiente
      if (pendingLogoFile) {
        const formData: Body_media_media_upload = {
          is_logo: true,
          file: pendingLogoFile,
        }

        const resp: UploadResponse = await MediaService.mediaMediaUpload(formData)
        newLogoBlobName = resp.blob_name
      }

      // 2) PATCH con logo (nuevo o existente) + resto de campos
      const payload: EmpresaUpdate = {
        ...data,
        logo_url: newLogoBlobName ?? empresa.logo_url ?? null,
      }

      return EmpresasService.empresasActualizarEmpresa(empresa.id, payload)
    },
    onSuccess: (updated) => {
      showSuccessToast(t("empresaGeneralBranding.toastUpdated"))
      setEditMode(false)

      // Limpia recursos temporales
      if (pendingLogoPreviewUrl) URL.revokeObjectURL(pendingLogoPreviewUrl)
      setPendingLogoFile(null)
      setPendingLogoPreviewUrl(null)

      onUpdated?.(updated as unknown as EmpresaOut)
      // Refresca cache principal por dominio
      queryClient.setQueryData(["empresa", dominioRuta], updated)

      // Resetea flags ocultos
      setValue("logo_changed", false, { shouldDirty: false })
      setValue("color_changed", false, { shouldDirty: false })
      console.log("Fuerza cambio de logo con cache bust")
      setCacheBust(Date.now())
    },
    onError: handleError,
    onSettled: () => {
      // Refresca queries
      queryClient.invalidateQueries({ queryKey: ["empresa", dominioRuta] })
      queryClient.invalidateQueries({ queryKey: ["empresaByDominio", dominioRuta] })
    },
  })

  const onSubmit: SubmitHandler<FormValues> = (data) => {
    mutation.mutate({
      dominio: data.dominio,
      nombre: data.nombre,
      email_contacto: data.email_contacto || null,
      telefono: data.telefono || null,
      timezone: data.timezone || "UTC",
      color_primario: data.color_primario || null,
      restricciones_generales_cobertura:
        data.restricciones_generales_cobertura || null,
      // logo_url se resuelve en la mutación tras posible subida
    } as EmpresaUpdate)
  }

  const onCancel = () => {
    reset()
    if (pendingLogoPreviewUrl) URL.revokeObjectURL(pendingLogoPreviewUrl)
    setPendingLogoFile(null)
    setPendingLogoPreviewUrl(null)
    toggleEdit()
  }

  // Origen del logo (preview local o blob del backend)
  // añade un “cache bust” opcional para ver la imagen tras sobrescribir el logo
  const [cacheBust, setCacheBust] = useState<number>(0)

  const apiBase = import.meta.env.VITE_API_URL
  const logoSrc = useMemo(() => {
    if (pendingLogoPreviewUrl) return pendingLogoPreviewUrl
    console.log("Obteniendo logo de empresa:", empresa.logo_url, "id:", empresa.id)
    if (empresa.logo_url) {
      const base = `${apiBase}/api/v1/${dominioRuta}/media/file/${encodeURI(
        empresa.logo_url,
      )}`
      console.log("Logo URL base:", base, "cacheBust:", cacheBust)
      return cacheBust ? `${base}?v=${cacheBust}` : base
    }
    return ""
  }, [pendingLogoPreviewUrl, empresa.logo_url, dominioRuta, cacheBust])

  // Handlers de logo
  const openFilePicker = () => fileInputRef.current?.click()

  /** Al escoger un logo */
  const onLogoPicked: React.ChangeEventHandler<HTMLInputElement> = (e) => {
    const f = e.target.files?.[0]
    if (!f) return
    if (pendingLogoPreviewUrl) URL.revokeObjectURL(pendingLogoPreviewUrl)

    setPendingLogoFile(f)
    setPendingLogoPreviewUrl(URL.createObjectURL(f))
    setValue("logo_changed", true, { shouldDirty: true, shouldTouch: true })
    e.currentTarget.value = ""
  }

  /** Al quitar el logo pendiente */
  const clearPendingLogo = () => {
    if (pendingLogoPreviewUrl) URL.revokeObjectURL(pendingLogoPreviewUrl)
    setPendingLogoFile(null)
    setPendingLogoPreviewUrl(null)
    setValue("logo_changed", true, { shouldDirty: true })
  }

  // Guardar habilitado si hay cambios en RHF o en los flags de logo/color
  const canSave = editMode && (isDirty || logoChanged || colorChanged)

  return (
    <Container maxW="full" py={2} h="100%" overflowY="auto">
      <Box as="form" onSubmit={handleSubmit(onSubmit)}>
        <Grid
          templateColumns={{
            base: "1fr",
            md: "repeat(3, minmax(0, 1fr))",
          }}
          gap={4}
          mt={2}
        >
          {/* Dominio */}
          <GridItem colSpan={{ base: 1, md: 1 }}>
            <Field
              label={t("empresaGeneralBranding.labels.domain")}
              invalid={!!errors.dominio}
              errorText={errors.dominio?.message}
            >
              {editMode ? (
                <Input
                  {...register("dominio", {
                    required: t("empresaGeneralBranding.errors.domainRequired"),
                  })}
                />
              ) : (
                <Text py={2}>
                  {empresa.dominio || t("empresaGeneralBranding.text.na")}
                </Text>
              )}
            </Field>
          </GridItem>

          {/* Nombre */}
          <GridItem colSpan={{ base: 1, md: 1 }}>
            <Field
              label={t("empresaGeneralBranding.labels.name")}
              invalid={!!errors.nombre}
              errorText={errors.nombre?.message}
            >
              {editMode ? (
                <Input
                  {...register("nombre", {
                    required: t("empresaGeneralBranding.errors.nameRequired"),
                  })}
                />
              ) : (
                <Text py={2}>
                  {empresa.nombre || t("empresaGeneralBranding.text.na")}
                </Text>
              )}
            </Field>
          </GridItem>

          {/* Email */}
          <GridItem colSpan={{ base: 1, md: 1 }}>
            <Field label={t("empresaGeneralBranding.labels.contactEmail")}>
              {editMode ? (
                <Input {...register("email_contacto")} type="email" />
              ) : (
                <Text py={2}>
                  {empresa.email_contacto ||
                    t("empresaGeneralBranding.text.na")}
                </Text>
              )}
            </Field>
          </GridItem>

          {/* Teléfono */}
          <GridItem colSpan={{ base: 1, md: 1 }}>
            <Field label={t("empresaGeneralBranding.labels.phone")}>
              {editMode ? (
                <Input {...register("telefono")} />
              ) : (
                <Text py={2}>
                  {empresa.telefono || t("empresaGeneralBranding.text.na")}
                </Text>
              )}
            </Field>
          </GridItem>

          {/* Timezone */}
          <GridItem colSpan={{ base: 1, md: 1 }}>
            <Field
              label={t("empresaGeneralBranding.timezone", { defaultValue: "Zona horaria" })}
              invalid={!!errors.timezone}
              errorText={errors.timezone?.message}
            >
              {editMode ? (
                <>
                  <Input
                    list="timezone-options"
                    {...register("timezone", {
                      required: t("empresaGeneralBranding.errors.timezoneRequired", {
                        defaultValue: "La zona horaria es obligatoria",
                      }),
                      validate: (val) =>
                        allTimezones.includes(val) ||
                        t("empresaGeneralBranding.errors.timezoneInvalid", {
                          defaultValue: "Elige una zona horaria válida",
                        }),
                    })}
                    placeholder="Selecciona o escribe para buscar"
                  />
                  <datalist id="timezone-options">
                    {allTimezones.map((tz: string) => (
                      <option key={tz} value={tz} />
                    ))}
                  </datalist>
                </>
              ) : (
                <Text py={2}>{empresa.timezone || "UTC"}</Text>
              )}
              <Text mt={1} fontSize="xs" color="gray.500">
                {t("empresaGeneralBranding.timezoneHelper", {
                  defaultValue: "Usa un identificador IANA, p. ej. America/Santo_Domingo",
                })}
              </Text>
            </Field>
          </GridItem>

          {/* Logo */}
          <GridItem>
            <Field label={t("empresaGeneralBranding.labels.logo")}>
              <Flex align="center">
                {/* Logo alineado a la izquierda */}
                {(() => {
                  console.log("Logo src:", logoSrc)
                  return logoSrc ? (
                    <Image
                      src={logoSrc}
                      alt="Logo"
                      maxH="84px"
                      objectFit="contain"
                    />
                  ) : (
                    <Text fontSize="sm" color="gray.500">
                      {t("empresaGeneralBranding.text.noLogo")}
                    </Text>
                  )
                })()}

                {/* Separa logo de la botonera a la derecha */}
                <Spacer minW={{ base: "5", md: "10" }} />

                {/* Botonera a la derecha (solo en modo edición) */}
                {editMode && (
                  <HStack gap={2}>
                    <IconButton
                      aria-label={t(
                        "empresaGeneralBranding.buttons.changeLogo",
                      )}
                      title={t("empresaGeneralBranding.buttons.changeLogo")}
                      variant="solid"
                      colorPalette="blue"
                      onClick={openFilePicker}
                    >
                      <AiOutlineUpload />
                    </IconButton>

                    {pendingLogoFile && (
                      <IconButton
                        aria-label={t(
                          "empresaGeneralBranding.buttons.clearPendingLogo",
                        )}
                        title={t(
                          "empresaGeneralBranding.buttons.clearPendingLogo",
                        )}
                        variant="ghost"
                        colorPalette="red"
                        onClick={clearPendingLogo}
                      >
                        <AiOutlineDelete />
                      </IconButton>
                    )}
                  </HStack>
                )}
              </Flex>

              {/* Input real de archivo (oculto) */}
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                style={{ display: "none" }}
                onChange={onLogoPicked}
              />

              {/* Campo oculto para RHF: marca cambio de logo */}
              <input type="hidden" {...register("logo_changed")} />
            </Field>
          </GridItem>

          {/* Color primario */}
          <GridItem>
            <Field label={t("empresaGeneralBranding.labels.primaryColor")}>
              {editMode ? (
                <Flex align="center" columnGap={3} rowGap={2} wrap="wrap">
                  <Input
                    type="color"
                    w="3rem"
                    p={0}
                    value={colorValue}
                    onChange={(e) => {
                      setValue("color_primario", e.target.value, {
                        shouldDirty: true,
                        shouldTouch: true,
                      })
                      setValue("color_changed", true, { shouldDirty: true })
                    }}
                  />
                  <Input
                    value={colorValue}
                    onChange={(e) => {
                      setValue("color_primario", e.target.value, {
                        shouldDirty: true,
                        shouldTouch: true,
                      })
                      setValue("color_changed", true, { shouldDirty: true })
                    }}
                  />
                </Flex>
              ) : (
                <Flex align="center" columnGap={3} py={2}>
                  <Box
                    w="20px"
                    h="20px"
                    bg={empresa.color_primario ?? "#0081FF"}
                    borderRadius="md"
                  />
                  <Text>
                    {empresa.color_primario ||
                      t("empresaGeneralBranding.text.na")}
                  </Text>
                </Flex>
              )}
              {/* Campo oculto para RHF: marca cambio de color */}
              <input type="hidden" {...register("color_changed")} />
            </Field>
          </GridItem>

          {/* Restricciones de cobertura */}
          <GridItem colSpan={{ base: 1, md: 2 }}>
            <Field
              label={t(
                "empresaGeneralBranding.labels.coverageRestrictions",
              )}
            >
              {editMode ? (
                <Textarea
                  {...register("restricciones_generales_cobertura")}
                  rows={4}
                />
              ) : (
                <Text py={2}>
                  {empresa.restricciones_generales_cobertura?.trim() ||
                    t("empresaGeneralBranding.text.na")}
                </Text>
              )}
            </Field>
          </GridItem>
        </Grid>

        {/* Acciones */}
        <Flex mt={4} columnGap={3} rowGap={2} wrap="wrap">
          <Button
            key={editMode ? "save" : "edit"}
            colorPalette="blue"
            variant="solid"
            type={editMode ? "submit" : "button"}
            onClick={
              editMode
                ? undefined
                : (e) => {
                    e.preventDefault()
                    e.stopPropagation()
                    setEditMode(true)
                  }
            }
            loading={isSubmitting}
            disabled={editMode && !canSave}
          >
            {editMode
              ? t("empresaGeneralBranding.buttons.save")
              : t("empresaGeneralBranding.buttons.edit")}
          </Button>

          {editMode && (
            <Button
              variant="ghost"
              onClick={onCancel}
              disabled={isSubmitting}
            >
              {t("empresaGeneralBranding.buttons.cancel")}
            </Button>
          )}
        </Flex>
      </Box>
    </Container>
  )
}
