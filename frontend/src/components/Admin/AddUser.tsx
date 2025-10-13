import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Controller, FormProvider, type SubmitHandler, useForm } from "react-hook-form"
import { useEffect, useState } from "react"
import {
  Button,
  DialogActionTrigger,
  DialogTitle,
  Flex,
  Input,
  Text,
  VStack,
  Spinner,
} from "@chakra-ui/react"
import { RolesService } from "@/client/services/RolesService"
import { type UserCreate, UsersService } from "@/client"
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
  DialogRoot,
  DialogTrigger,
} from "../ui/dialog"
import { Field } from "../ui/field"

interface UserCreateForm extends UserCreate {
  confirm_password: string
  nombre: string
  apellido_1: string
  apellido_2: string
  // Asegúrate de que role_id sea string | "" para casar con tu ComboBox
  role_id?: string
}

const AddUser = () => {
  const [optionsRoles, setOptionsRoles] = useState<{ id: string; descripcion: string }[]>([])
  const [loadingRoles, setLoadingRoles] = useState(true)
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()

  useEffect(() => {
    RolesService.rolesGetRoles()
      .then((data) => {
        const roles = data.map((role: any) => ({
          id: role.id,
          descripcion: role.name,
        }))
        setOptionsRoles(roles)
        setLoadingRoles(false)
      })
      .catch(() => setLoadingRoles(false))
  }, [])

  const methods = useForm<UserCreateForm>({
    mode: "onChange",            // antes: "onBlur"
    reValidateMode: "onChange",
    criteriaMode: "all",
    shouldUnregister: true,
    defaultValues: {
      email: "",
      password: "",
      confirm_password: "",
      nombre: "",
      apellido_1: "",
      apellido_2: "",
      role_id: "",               // coherente con tu ComboBox (string vacío)
      is_active: false,
    },
  })

  const {
    control,
    register,
    handleSubmit,
    reset,
    getValues,
    watch,
    trigger,
    formState: { errors, isValid, isSubmitting },
  } = methods

  // Revalida confirm_password cuando cambia password (sin necesidad de tabular)
  const password = watch("password")
  useEffect(() => {
    if (password !== undefined) {
      void trigger("confirm_password")
    }
  }, [password, trigger])

  // Abre siempre con formulario limpio
  useEffect(() => {
    if (isOpen) {
      reset(
        {
          email: "",
          password: "",
          confirm_password: "",
          nombre: "",
          apellido_1: "",
          apellido_2: "",
          role_id: "",
          is_active: false,
        },
        {
          keepDirty: false,
          keepTouched: false,
          keepErrors: false,
          keepIsValid: false,
        }
      )
    }
  }, [isOpen, reset])

  const mutation = useMutation({
    mutationFn: (data: UserCreateForm) =>
      UsersService.usersCreateUser({
        email: data.email,
        password: data.password,
        nombre: data.nombre,
        apellido_1: data.apellido_1,
        apellido_2: data.apellido_2,
        role_id: data.role_id,          // tu ComboBox pone el id como string
        is_active: data.is_active,
      }),
    onSuccess: () => {
      showSuccessToast("Usuario creado correctamente.")
      reset()
      setIsOpen(false)
    },
    onError: (err: ApiError) => {
      handleError(err)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] })
    },
  })

  const onSubmit: SubmitHandler<UserCreateForm> = (data) => {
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
        <Button value="add-user" my={4}>Añade Usuario</Button>
      </DialogTrigger>

      <DialogContent>
        <FormProvider {...methods}>
          <form onSubmit={handleSubmit(onSubmit)}>
            <DialogHeader>
              <DialogTitle>Añade Usuario</DialogTitle>
            </DialogHeader>

            <DialogBody>
              <Text mb={4}>Completa la información del nuevo usuario.</Text>
              <VStack gap={4}>
                <Field required invalid={!!errors.email} errorText={errors.email?.message} label="Email">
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

                <Field required invalid={!!errors.nombre} errorText={errors.nombre?.message} label="Nombre">
                  <Input
                    id="nombre"
                    {...register("nombre", { required: "Nombre es obligatorio" })}
                    placeholder="Nombre"
                    type="text"
                  />
                </Field>

                <Field
                  required
                  invalid={!!errors.apellido_1}
                  errorText={errors.apellido_1?.message}
                  label="Primer apellido"
                >
                  <Input
                    id="apellido_1"
                    {...register("apellido_1", { required: "Primer apellido es obligatorio" })}
                    placeholder="Primer apellido"
                    type="text"
                  />
                </Field>

                <Field label="Segundo apellido">
                  <Input
                    id="apellido_2"
                    {...register("apellido_2")}
                    placeholder="Segundo apellido"
                    type="text"
                  />
                </Field>

                <Field required invalid={!!errors.password} errorText={errors.password?.message} label="Password">
                  <Input
                    id="password"
                    {...register("password", {
                      required: "Password es obligatoria",
                      minLength: { value: 8, message: "Mínimo 8 caracteres" },
                    })}
                    placeholder="Password"
                    type="password"
                  />
                </Field>

                <Field
                  required
                  invalid={!!errors.confirm_password}
                  errorText={errors.confirm_password?.message}
                  label="Confirmar Password"
                >
                  <Input
                    id="confirm_password"
                    {...register("confirm_password", {
                      required: "Confirme la password",
                      validate: (value) =>
                        value === getValues().password || "Las passwords no coinciden",
                    })}
                    placeholder="Confirmar password"
                    type="password"
                  />
                </Field>
              </VStack>

              <Flex mt={4} direction="column" gap={4}>
                {loadingRoles ? (
                  <Flex justify="center"><Spinner /></Flex>
                ) : (
                  <ComboBox
                    name="role_id"
                    label="Rol"
                    options={optionsRoles}
                    isRequired
                    defaultValue=""     // explícito (coherente con defaultValues.role_id)
                  />
                )}

                <Controller
                  control={control}
                  name="is_active"
                  render={({ field }) => (
                    <Field>
                      <Checkbox
                        checked={field.value}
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
              <Button
                variant="solid"
                type="submit"
                disabled={!isValid || isSubmitting || mutation.isPending}
                loading={isSubmitting || mutation.isPending}>
  
                Guardar
              </Button>
            </DialogFooter>
          </form>
        </FormProvider>
        <DialogCloseTrigger />
      </DialogContent>
    </DialogRoot>
  )
}

export default AddUser


