import { useMutation, useQueryClient } from "@tanstack/react-query"
import { FormProvider, useForm, type SubmitHandler, Controller } from "react-hook-form"
import { useEffect, useState } from "react"
import {
  Button,
  DialogActionTrigger,
  DialogRoot,
  DialogTrigger,
  Flex,
  Input,
  Text,
  VStack,
  Spinner,
} from "@chakra-ui/react"
import { FaExchangeAlt } from "react-icons/fa"
import { type UserPublic, type UserUpdate, UsersService } from "@/client"
import type { ApiError } from "@/client/core/ApiError"
import useCustomToast from "@/hooks/useCustomToast"
import { emailPattern, handleError } from "@/utils"
import { Checkbox } from "../ui/checkbox"
import { ComboBox } from "../ui/combobox"
import {
  DialogBody,
  DialogCloseTrigger,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../ui/dialog"
import { Field } from "../ui/field"
import { RolesService } from "@/client/services/RolesService"
import { PhoneField } from "@/components/ui/PhoneField"

interface EditUserProps {
  user: UserPublic
  canAssignAdmin?: boolean
}

interface UserUpdateForm extends Omit<UserUpdate, "role_id"> {
  role_id: string
  confirm_password?: string
  nombre: string
  apellido_1?: string
  apellido_2?: string
  is_active: boolean
  telefono_contacto?: string | null
}

const EditUser = ({ user, canAssignAdmin = false }: EditUserProps) => {
  const [optionsRoles, setOptionsRoles] = useState<{ id: string; descripcion: string }[]>([])
  const [loadingRoles, setLoadingRoles] = useState(true)
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()
  const restrictedNames = ["platform_admin", "admin"]
  const userHasRestrictedRole = restrictedNames.includes(
    (user.role_name ?? "").toLowerCase(),
  )
  const roleFieldDisabled = !canAssignAdmin && userHasRestrictedRole

  const methods = useForm<UserUpdateForm>({
    mode: "onChange",
    criteriaMode: "all",
    defaultValues: {
      email: "",
      role_id: "",
      is_active: false,
      nombre: "",
      apellido_1: "",
      apellido_2: "",
      telefono_contacto: "",
      password: undefined,
      confirm_password: "",
    },
  })

  const {
    register,
    handleSubmit,
    reset,
    getValues,
    formState: { errors, isSubmitting },
    control,
    watch,
    setError,
  } = methods

  // Revalida confirm_password cuando cambia password
  const password = watch("password")
  useEffect(() => {
    if (password !== undefined) {
      methods.trigger("confirm_password")
    }
  }, [password, methods])

  useEffect(() => {
    RolesService.rolesGetRoles()
      .then((data) => {
        const roles = data.map((role: any) => ({
          id: role.id,
          descripcion: role.name,
        }))

        const restricted = ["platform_admin", "admin"]
        const userRole = (user.role_name ?? "").toLowerCase()
        const hasRestrictedRole = restricted.includes(userRole)

        const filtered = canAssignAdmin
          ? roles
          : roles.filter((r) => !restricted.includes(r.descripcion))

        // Si el usuario tiene un rol restringido y no somos platform_admin,
        // mantenemos la opción actual para evitar dejar el campo vacío.
        const finalOptions =
          !canAssignAdmin && hasRestrictedRole
            ? [
                ...filtered,
                ...roles.filter(
                  (r) =>
                    restricted.includes(r.descripcion) &&
                    r.descripcion.toLowerCase() === userRole,
                ),
              ]
            : filtered

        setOptionsRoles(finalOptions)
      })
      .finally(() => setLoadingRoles(false))
  }, [canAssignAdmin, user.role_name])

  useEffect(() => {
    if (isOpen && !loadingRoles) {
      reset({
        email: user.email,
        role_id: user.role_id ?? "",
        is_active: user.is_active ?? false,
        nombre: user.nombre ?? "",
        apellido_1: user.apellido_1 ?? "",
        apellido_2: user.apellido_2 ?? "",
        telefono_contacto: (user as any).telefono_contacto ?? "",
        password: undefined,
        confirm_password: "",
      })
    }
  }, [isOpen, user, loadingRoles, reset])

  const mutation = useMutation({
    mutationFn: (data: UserUpdateForm) =>
      UsersService.usersUpdateUser(user.id, {
        email: data.email,
        password: data.password || undefined,
        role_id: data.role_id,
        is_active: data.is_active,
        nombre: data.nombre,
        apellido_1: data.apellido_1,
        apellido_2: data.apellido_2,
        telefono_contacto: data.telefono_contacto ?? undefined,
      }),
    onSuccess: () => {
      showSuccessToast("Usuario actualizado correctamente.")
      reset()
      setIsOpen(false)
    },
    onError: (err: ApiError) => {
      // Intentar mapear errores de validación del backend a campos concretos
      const rawDetail: any =
        (err as any)?.body?.detail ??
        (err as any)?.response?.data?.detail ??
        (err as any)?.detail ??
        err.message

      if (Array.isArray(rawDetail)) {
        let anyFieldError = false

        for (const e of rawDetail) {
          const loc = e?.loc ?? e?.location
          const msg = e?.msg ?? e?.message ?? "Valor no válido"

          if (Array.isArray(loc)) {
            const fieldName = loc[loc.length - 1] as keyof UserUpdateForm

            if (fieldName && fieldName in getValues()) {
              anyFieldError = true

              let friendlyMsg = msg
              if (msg === "PHONE_INVALID") {
                friendlyMsg = "Número de teléfono no válido"
              }

              setError(fieldName, {
                type: "server",
                message: friendlyMsg,
              })
            }
          }
        }

        if (anyFieldError) {
          // Ya se muestran errores bajo los campos; no mostramos toast genérico
          return
        }
      }

      // Fallback genérico si no hay errores de campo mapeables
      handleError(err)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] })
    },
  })

  const onSubmit: SubmitHandler<UserUpdateForm> = (data) => {
    mutation.mutate(data)
  }

  return (
    <DialogRoot
      size={{ base: "xs", md: "md" }}
      placement="center"
      open={isOpen}
      onOpenChange={({ open }) => setIsOpen(open)}
    >
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm">
          <FaExchangeAlt fontSize="16px" />
          Editar Usuario
        </Button>
      </DialogTrigger>

      <DialogContent>
        <FormProvider {...methods}>
          <form onSubmit={handleSubmit(onSubmit)}>
            <DialogHeader>
              <DialogTitle>Editar Usuario</DialogTitle>
            </DialogHeader>

            <DialogBody>
              <Text mb={4}>Actualiza los datos del usuario.</Text>

              <VStack gap={4} align="stretch">
                {/* Email */}
                <Field
                  required
                  invalid={!!errors.email}
                  errorText={errors.email?.message}
                  label="Email"
                >
                  <Input
                    id="email"
                    {...register("email", {
                      required: "Email es obligatorio",
                      pattern: emailPattern,
                    })}
                    placeholder="Email"
                    type="email"
                  />
                </Field>

                {/* Teléfono de contacto */}
                <PhoneField
                  control={control}
                  name="telefono_contacto"
                  label="Teléfono de contacto"
                  defaultCountry="do"
                />

                {/* Nombre + apellidos en una sola línea (si cabe) */}
                <Flex
                  direction={{ base: "column", md: "row" }}
                  gap={4}
                  w="100%"
                >
                  <Field
                    required
                    invalid={!!errors.nombre}
                    errorText={errors.nombre?.message}
                    label="Nombre"
                    style={{ flex: 1 }}
                  >
                    <Input
                      id="nombre"
                      {...register("nombre", { required: "Nombre es obligatorio" })}
                      placeholder="Nombre"
                      type="text"
                    />
                  </Field>

                  <Field
                    invalid={!!errors.apellido_1}
                    errorText={errors.apellido_1?.message}
                    label="Primer apellido"
                    style={{ flex: 1 }}
                  >
                    <Input
                      id="apellido_1"
                      {...register("apellido_1")}
                      placeholder="Primer apellido"
                      type="text"
                    />
                  </Field>

                  <Field
                    invalid={!!errors.apellido_2}
                    errorText={errors.apellido_2?.message}
                    label="Segundo apellido"
                    style={{ flex: 1 }}
                  >
                    <Input
                      id="apellido_2"
                      {...register("apellido_2")}
                      placeholder="Segundo apellido"
                      type="text"
                    />
                  </Field>
                </Flex>

                {/* Password opcional + confirmación */}
                <Field
                  invalid={!!errors.password}
                  errorText={errors.password?.message}
                  label="Contraseña"
                >
                  <Input
                    id="password"
                    {...register("password", {
                      minLength: {
                        value: 8,
                        message: "La contraseña debe tener al menos 8 caracteres",
                      },
                    })}
                    placeholder="Nueva contraseña (opcional)"
                    type="password"
                  />
                </Field>

                <Field
                  invalid={!!errors.confirm_password}
                  errorText={errors.confirm_password?.message}
                  label="Confirmar contraseña"
                >
                  <Input
                    id="confirm_password"
                    {...register("confirm_password", {
                      validate: (value) =>
                        !value || value === getValues().password || "Las contraseñas no coinciden",
                    })}
                    placeholder="Confirmar nueva contraseña"
                    type="password"
                  />
                </Field>
              </VStack>

              <Flex mt={4} direction="column" gap={4}>
                {loadingRoles ? (
                  <Flex justify="center">
                    <Spinner />
                  </Flex>
                ) : (
                  <ComboBox
                    name="role_id"
                    label="Rol"
                    options={optionsRoles}
                    isRequired
                    placeholder="Escribe para buscar..."
                    description="Selecciona el rol principal del contacto"
                    disabled={roleFieldDisabled}
                  />
                )}

                <Controller
                  control={control}
                  name="is_active"
                  render={({ field }) => (
                    <Field>
                      <Checkbox
                        checked={field.value ?? false}
                        onCheckedChange={({ checked }) => field.onChange(checked)}
                      >
                        ¿Está activo?
                      </Checkbox>
                    </Field>
                  )}
                />
              </Flex>
            </DialogBody>

            <DialogFooter gap={2}>
              <DialogActionTrigger asChild>
                <Button variant="subtle" colorPalette="gray" disabled={isSubmitting}>
                  Cancelar
                </Button>
              </DialogActionTrigger>
              <Button variant="solid" type="submit" loading={isSubmitting}>
                Guardar
              </Button>
            </DialogFooter>
            <DialogCloseTrigger />
          </form>
        </FormProvider>
      </DialogContent>
    </DialogRoot>
  )
}

export default EditUser
