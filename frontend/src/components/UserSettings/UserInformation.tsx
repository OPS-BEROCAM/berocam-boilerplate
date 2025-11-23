import {
  Box,
  Button,
  Container,
  Flex,
  Input,
  Text,
} from "@chakra-ui/react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useEffect, useState } from "react"
import { type SubmitHandler, useForm } from "react-hook-form"

import {
  type ApiError,
  type UserUpdateMe,
  UsersService,
} from "@/client"
import useAuth from "@/hooks/useAuth"
import useCustomToast from "@/hooks/useCustomToast"
import { emailPattern, handleError } from "@/utils"
import { Field } from "../ui/field"

import { PhoneDisplay } from "@/components/ui/PhoneDisplay"
import { PhoneField } from "@/components/ui/PhoneField"
import { useTranslation } from "react-i18next"

interface UserUpdateForm extends UserUpdateMe {
  telefono_contacto?: string | null
}

const UserInformation = () => {
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()
  const [editMode, setEditMode] = useState(false)
  const { user: currentUser } = useAuth()
  const { t } = useTranslation("userSettings")

  const {
    register,
    handleSubmit,
    reset,
    setError,
    clearErrors,
    formState: { errors },
    control,
    watch,
  } = useForm<UserUpdateForm>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      email: "",
      nombre: "",
      apellido_1: "",
      apellido_2: "",
      telefono_contacto: "",
    },
  })

  // Para mostrar el valor de teléfono en lectura aunque aún no se haya rehidratado currentUser
  const telefonoWatch = watch("telefono_contacto")

  // Función auxiliar para hidratar el formulario desde currentUser
  const hydrateFromCurrentUser = () => {
    if (!currentUser) return
    reset({
      email: currentUser.email || "",
      nombre: currentUser.nombre || "",
      apellido_1: currentUser.apellido_1 || "",
      apellido_2: currentUser.apellido_2 || "",
      telefono_contacto: (currentUser as any).telefono_contacto || "",
    })
    clearErrors("telefono_contacto")
  }

  useEffect(() => {
    if (currentUser) {
      hydrateFromCurrentUser()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentUser])

  const mutation = useMutation({
    mutationFn: (data: UserUpdateMe) =>
      UsersService.usersUpdateUserMe({
        email: data.email,
        nombre: data.nombre,
        apellido_1: data.apellido_1,
        apellido_2: data.apellido_2,
        telefono_contacto: (data as any).telefono_contacto,
      }),
    onSuccess: () => {
      showSuccessToast(t("userInformation.toasts.updateSuccess"))
      setEditMode(false)
    },
    onError: (err: ApiError | any) => {
      const rawDetail: any =
        err?.body?.detail ??
        err?.response?.data?.detail ??
        err?.detail ??
        err?.message

      let mapped = false

      // Mapeamos errores del backend al campo telefono_contacto si vienen como:
      // { loc: ["body", "telefono_contacto"], msg: "PHONE_INVALID", ... }
      if (Array.isArray(rawDetail)) {
        for (const e of rawDetail) {
          const loc = e?.loc ?? e?.location
          const msg = e?.msg ?? e?.message ?? t("userInformation.validation.invalidValue")

          if (Array.isArray(loc)) {
            const fieldName = loc[loc.length - 1] as keyof UserUpdateForm
            if (fieldName === "telefono_contacto") {
              mapped = true
              let friendly = msg
              if (msg === "PHONE_INVALID") {
                friendly = t("userInformation.validation.phoneInvalid")
              }
              setError("telefono_contacto", {
                type: "server",
                message: friendly,
              })
            }
          }
        }
      }

      if (!mapped) {
        handleError(err)
      }
    },
    onSettled: () => {
      // Refrescamos el currentUser para que en modo lectura se vea el nuevo valor
      queryClient.invalidateQueries({ queryKey: ["currentUser"] })
    },
  })

  const onSubmit: SubmitHandler<UserUpdateForm> = (data) => {
    mutation.mutate(data)
  }

  const onCancel = () => {
    hydrateFromCurrentUser()
    setEditMode(false)
  }

  // Qué teléfono mostramos en modo lectura:
  // 1) lo que hay en el form (por si no se ha rehidratado aún),
  // 2) o lo que viene de currentUser,
  // 3) o ""
  const telefonoToShow =
    telefonoWatch || (currentUser as any)?.telefono_contacto || ""

  const naLabel = t("userInformation.display.notAvailable")

  return (
    <Container maxW="full">
      <Box w={{ sm: "full", md: "sm" }}>
        <form onSubmit={handleSubmit(onSubmit)}>
          {/* Nombre + apellidos en una fila si cabe */}
          <Flex
            direction={{ base: "column", md: "row" }}
            gap={4}
            mt={4}
          >
            <Box flex={1}>
              <Field label={t("userInformation.fields.firstName")}>
                {editMode ? (
                  <Input {...register("nombre")} type="text" size="md" />
                ) : (
                  <Text py={2}>{currentUser?.nombre || naLabel}</Text>
                )}
              </Field>
            </Box>

            <Box flex={1}>
              <Field label={t("userInformation.fields.lastName1")}>
                {editMode ? (
                  <Input {...register("apellido_1")} type="text" size="md" />
                ) : (
                  <Text py={2}>{currentUser?.apellido_1 || naLabel}</Text>
                )}
              </Field>
            </Box>

            <Box flex={1}>
              <Field label={t("userInformation.fields.lastName2")}>
                {editMode ? (
                  <Input {...register("apellido_2")} type="text" size="md" />
                ) : (
                  <Text py={2}>{currentUser?.apellido_2 || naLabel}</Text>
                )}
              </Field>
            </Box>
          </Flex>

          {/* Teléfono de contacto */}
          <Flex
            direction={{ base: "column", md: "row" }}
            gap={4}
            mt={4}
          >
            <Box flex={1}>
              {editMode ? (
                <PhoneField
                  control={control}
                  name="telefono_contacto"
                  label={t("userInformation.fields.contactPhone")}
                  defaultCountry="do"
                />
              ) : telefonoToShow ? (
                <Field label={t("userInformation.fields.contactPhone")}>
                  <PhoneDisplay value={telefonoToShow} />
                </Field>
              ) : (
                <Field label={t("userInformation.fields.contactPhone")}>
                  <Text py={2}>{naLabel}</Text>
                </Field>
              )}
            </Box>
          </Flex>

          {/* Email */}
          <Flex
            direction={{ base: "column", md: "row" }}
            gap={4}
            mt={4}
          >
            <Box flex={1}>
              <Field
                label={t("userInformation.fields.email")}
                invalid={!!errors.email}
                errorText={errors.email?.message}
              >
                {editMode ? (
                  <Input
                    {...register("email", {
                      required: t("userInformation.validation.emailRequired"),
                      pattern: emailPattern,
                    })}
                    type="email"
                    size="md"
                  />
                ) : (
                  <Text py={2}>{currentUser?.email || naLabel}</Text>
                )}
              </Field>
            </Box>
          </Flex>

          {/* Botones */}
          <Flex mt={4} gap={3}>
            {!editMode && (
              <Button
                variant="solid"
                type="button"
                onClick={() => setEditMode(true)}
              >
                {t("userInformation.buttons.edit")}
              </Button>
            )}

            {editMode && (
              <>
                <Button
                  variant="solid"
                  type="submit"
                  loading={mutation.isPending}
                  disabled={mutation.isPending}
                >
                  {t("userInformation.buttons.save")}
                </Button>
                <Button
                  variant="subtle"
                  colorScheme="gray"
                  type="button"
                  onClick={onCancel}
                  disabled={mutation.isPending}
                >
                  {t("userInformation.buttons.cancel")}
                </Button>
              </>
            )}
          </Flex>
        </form>
      </Box>
    </Container>
  )
}

export default UserInformation
