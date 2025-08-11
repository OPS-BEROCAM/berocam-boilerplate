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

// UTILIDADES/CLIENTE (tuyas)
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { Field } from "../ui/field" // wrapper de label+error
import { EmpresasService, MediaService } from "@/client"
import { useDominio } from "@/hooks/useDominio"
import type {
  EmpresaOut,
  EmpresaUpdate,
  UploadResponse,
  Body_media_media_upload,
} from "@/client"

// ICONOS (recomendado en v3: react-icons / lucide-react)
import { AiOutlineUpload, AiOutlineDelete } from "react-icons/ai"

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
 * Formulario de datos generales y branding de la empresa — **Chakra UI v3**.
 *
 * 
 * Flujo de logo:
 * - Al pulsar el `IconButton` de subir, se abre el selector de archivos.
 * - Se muestra preview local con `URL.createObjectURL` pero **no se sube** aún.
 * - Al guardar:
 *    1) Si hay logo pendiente → se sube (`MediaService.mediaMediaUpload`).
 *    2) Se hace PATCH de empresa con `logo_url` (nuevo o existente) + resto de campos.
 *
 * Edición / Habilitar Guardar:
 * - Cambiar logo o color marca el formulario como editado (`logo_changed` / `color_changed`).
 * - `Guardar` se habilita si hay `isDirty` **o** cualquiera de esos flags.
 */
export const EmpresaGeneralBrandingForm = ({ empresa, onUpdated }: Props) => {
  const dominioRuta = useDominio()
  const [editMode, setEditMode] = useState(false)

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

  // Sincroniza valores cuando cambia `empresa`
  useEffect(() => {
    reset({
      dominio: empresa.dominio ?? "",
      nombre: empresa.nombre ?? "",
      email_contacto: empresa.email_contacto ?? "",
      telefono: empresa.telefono ?? "",
      color_primario: empresa.color_primario ?? "#0081FF",
      restricciones_generales_cobertura: empresa.restricciones_generales_cobertura ?? "",
      logo_changed: false,
      color_changed: false,
    })
    // Limpieza de la URL temporal
    if (pendingLogoPreviewUrl) URL.revokeObjectURL(pendingLogoPreviewUrl)
    setPendingLogoFile(null)
    setPendingLogoPreviewUrl(null)
  }, [empresa, reset])

  const toggleEdit = () => setEditMode(v => !v)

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
      showSuccessToast("Empresa actualizada.")
      setEditMode(false)

      // Limpia recursos temporales
      if (pendingLogoPreviewUrl) URL.revokeObjectURL(pendingLogoPreviewUrl)
      setPendingLogoFile(null)
      setPendingLogoPreviewUrl(null)

      onUpdated?.(updated as unknown as EmpresaOut)

      // Resetea flags ocultos
      setValue("logo_changed", false, { shouldDirty: false })
      setValue("color_changed", false, { shouldDirty: false })
      console.log("Fuerza cambio de logo con cache bust")
      setCacheBust(Date.now())
    },
    onError: handleError,
    onSettled: () => {
      // Refresca queries
      queryClient.invalidateQueries({ queryKey: ["empresa", empresa.id] })
      queryClient.invalidateQueries({ queryKey: ["empresaByDominio", empresa.dominio] })
    },
  })

  const onSubmit: SubmitHandler<FormValues> = (data) => {
    mutation.mutate({
      dominio: data.dominio,
      nombre: data.nombre,
      email_contacto: data.email_contacto || null,
      telefono: data.telefono || null,
      color_primario: data.color_primario || null,
      restricciones_generales_cobertura: data.restricciones_generales_cobertura || null,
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

const apiBase = import.meta.env.VITE_API_URL;
const logoSrc = useMemo(() => {
  if (pendingLogoPreviewUrl) return pendingLogoPreviewUrl
  console.log("Obteniendo logo de empresa:", empresa.logo_url, "id:", empresa.id)
  if (empresa.logo_url) {
    const base = `${apiBase}/api/v1/${dominioRuta}/media/file/${encodeURI(empresa.logo_url)}`
    console.log("Logo URL base:", base, "cacheBust:", cacheBust)
    return cacheBust ? `${base}?v=${cacheBust}` : base
  }
  return ""
}, [pendingLogoPreviewUrl, empresa.logo_url, dominioRuta, cacheBust])

  // Handlers de logo
  const openFilePicker = () => fileInputRef.current?.click()

  /** Al escoger un logo:
   * - Genera preview local.
   * - Marca "logo_changed" y el form como "dirty" para habilitar Guardar.
   * - Limpia el value del input file para poder re-elegir el mismo archivo si se desea.
   */
  const onLogoPicked: React.ChangeEventHandler<HTMLInputElement> = (e) => {
    const f = e.target.files?.[0]
    if (!f) return
    if (pendingLogoPreviewUrl) URL.revokeObjectURL(pendingLogoPreviewUrl)

    setPendingLogoFile(f)
    setPendingLogoPreviewUrl(URL.createObjectURL(f))
    setValue("logo_changed", true, { shouldDirty: true, shouldTouch: true })
    e.currentTarget.value = ""
  }

  /** Al quitar el logo pendiente:
   * - Revoca la URL temporal y limpia estado.
   * - Dejamos "logo_changed" en true para mantener habilitado "Guardar"
   *   (el usuario ha interactuado; si prefieres lo contrario, ponlo a false).
   */
  const clearPendingLogo = () => {
    if (pendingLogoPreviewUrl) URL.revokeObjectURL(pendingLogoPreviewUrl)
    setPendingLogoFile(null)
    setPendingLogoPreviewUrl(null)
    setValue("logo_changed", true, { shouldDirty: true })
  }

  // Guardar habilitado si hay cambios en RHF o en los flags de logo/color
  const canSave = editMode && (isDirty || logoChanged || colorChanged)

  return (
    <Container maxW="full" py={2}>
      <Box as="form" onSubmit={handleSubmit(onSubmit)}>
        <Grid templateColumns={{ base: "1fr", md: "1fr 1fr" }} gap={4} mt={2}>
          {/* Dominio */}
          <GridItem>
            <Field label="Dominio" invalid={!!errors.dominio} errorText={errors.dominio?.message}>
              {editMode ? (
                <Input {...register("dominio", { required: "Dominio obligatorio" })} />
              ) : (
                <Text py={2}>{empresa.dominio || "N/A"}</Text>
              )}
            </Field>
          </GridItem>

          {/* Nombre */}
          <GridItem>
            <Field label="Nombre" invalid={!!errors.nombre} errorText={errors.nombre?.message}>
              {editMode ? (
                <Input {...register("nombre", { required: "Nombre obligatorio" })} />
              ) : (
                <Text py={2}>{empresa.nombre || "N/A"}</Text>
              )}
            </Field>
          </GridItem>

          {/* Email */}
          <GridItem>
            <Field label="Email de contacto">
              {editMode ? (
                <Input {...register("email_contacto")} type="email" />
              ) : (
                <Text py={2}>{empresa.email_contacto || "N/A"}</Text>
              )}
            </Field>
          </GridItem>

          {/* Teléfono */}
          <GridItem>
            <Field label="Teléfono">
              {editMode ? (
                <Input {...register("telefono")} />
              ) : (
                <Text py={2}>{empresa.telefono || "N/A"}</Text>
              )}
            </Field>
          </GridItem>

          {/* Logo (izquierda) + botones (derecha) en la misma fila) */}
          <GridItem>
            <Field label="Logo de la empresa">
              <Flex align="center">
                {/* Logo alineado a la izquierda */}
                {(() => {
                  console.log("Logo src:", logoSrc)
                  return logoSrc ? (
                    <Image src={logoSrc} alt="Logo" maxH="84px" objectFit="contain" />
                  ) : (
                    <Text fontSize="sm" color="gray.500">Sin logo.</Text>
                  )
                })()}

                {/* Separa logo de la botonera a la derecha */}
                <Spacer minW={{ base: "5", md: "10" }} />

                {/* Botonera a la derecha (solo en modo edición) */}
                {editMode && (
                  <HStack gap={2}>
                    {/* Cambiar logo: SOLO icono (v3: children, no prop `icon`) */}
                    <IconButton
                      aria-label="Cambiar logo"
                      title="Cambiar logo"
                      variant="solid"
                      colorPalette="blue"   // v3: colorPalette (no colorScheme)
                      onClick={openFilePicker}
                    >
                      <AiOutlineUpload />
                    </IconButton>

                    {/* Quitar logo pendiente: SOLO icono */}
                    {pendingLogoFile && (
                      <IconButton
                        aria-label="Quitar logo pendiente"
                        title="Quitar logo pendiente"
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

          {/* Color primario: picker + texto sincronizados, marcando edición al cambiar */}
          <GridItem>
            <Field label="Color primario">
              {editMode ? (
                <Flex align="center" columnGap={3} rowGap={2} wrap="wrap">
                  {/* Picker: al cambiar, sincroniza y marca "color_changed" */}
                  <Input
                    type="color"
                    w="3rem"
                    p={0}
                    value={colorValue}
                    onChange={(e) => {
                      setValue("color_primario", e.target.value, { shouldDirty: true, shouldTouch: true })
                      setValue("color_changed", true, { shouldDirty: true })
                    }}
                  />
                  {/* Texto HEX: sincroniza y marca "color_changed" */}
                  <Input
                    value={colorValue}
                    onChange={(e) => {
                      setValue("color_primario", e.target.value, { shouldDirty: true, shouldTouch: true })
                      setValue("color_changed", true, { shouldDirty: true })
                    }}
                  />
                </Flex>
              ) : (
                <Flex align="center" columnGap={3} py={2}>
                  <Box w="20px" h="20px" bg={empresa.color_primario ?? "#0081FF"} borderRadius="md" />
                  <Text>{empresa.color_primario || "N/A"}</Text>
                </Flex>
              )}
              {/* Campo oculto para RHF: marca cambio de color */}
              <input type="hidden" {...register("color_changed")} />
            </Field>
          </GridItem>

          {/* Restricciones de cobertura */}
          <GridItem colSpan={{ base: 1, md: 2 }}>
            <Field label="Restricciones generales de cobertura">
              {editMode ? (
                <Textarea {...register("restricciones_generales_cobertura")} rows={4} />
              ) : (
                <Text py={2}>
                  {empresa.restricciones_generales_cobertura?.trim() || "N/A"}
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
  {editMode ? "Guardar" : "Editar"}
</Button>

          {editMode && (
            <Button
              variant="ghost"
              onClick={onCancel}
              disabled={isSubmitting}
            >
              Cancelar
            </Button>
          )}
        </Flex>
      </Box>
    </Container>
  )
}
