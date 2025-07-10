import {
  Box,
  Button,
  Container,
  Flex,
  Heading,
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

interface UserUpdateForm extends UserUpdateMe {}

const UserInformation = () => {
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()
  const [editMode, setEditMode] = useState(false)
  const { user: currentUser } = useAuth()

  const {
    register,
    handleSubmit,
    reset,
    formState: { isSubmitting, errors, isDirty },
  } = useForm<UserUpdateForm>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      email: "",
      nombre: "",
      apellido_1: "",
      apellido_2: "",
    },
  })

  useEffect(() => {
    if (currentUser) {
      reset({
        email: currentUser.email || "",
        nombre: currentUser.nombre || "",
        apellido_1: currentUser.apellido_1 || "",
        apellido_2: currentUser.apellido_2 || "",
      })
    }
  }, [currentUser, reset])

  const toggleEditMode = () => {
    setEditMode(!editMode)
  }

  const mutation = useMutation({
    mutationFn: (data: UserUpdateMe) =>
      UsersService.usersUpdateUserMe({
        email: data.email,
        nombre: data.nombre,
        apellido_1: data.apellido_1,
        apellido_2: data.apellido_2,
      }),
    onSuccess: () => {
      showSuccessToast("Usuario actualizado correctamente.")
      setEditMode(false)
    },
    onError: (err: ApiError) => {
      handleError(err)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["currentUser"] })
    },
  })

  const onSubmit: SubmitHandler<UserUpdateForm> = async (data) => {
    mutation.mutate(data)
  }

  const onCancel = () => {
    reset()
    toggleEditMode()
  }

  return (
    <Container maxW="full">
      <Heading size="sm" py={4}>
        Datos del usuario
      </Heading>
      <Box
        w={{ sm: "full", md: "sm" }}
        as="form"
        onSubmit={handleSubmit(onSubmit)}
      >
        <Flex
          direction={{ base: "column", md: "row" }}
          gap={4}
          mt={4}
        >
          <Box flex={1}>
            <Field label="Nombre">
              {editMode ? (
                <Input {...register("nombre")} type="text" size="md" />
              ) : (
                <Text py={2}>{currentUser?.nombre || "N/A"}</Text>
              )}
            </Field>
          </Box>

          <Box flex={1}>
            <Field label="Primer apellido">
              {editMode ? (
                <Input {...register("apellido_1")} type="text" size="md" />
              ) : (
                <Text py={2}>{currentUser?.apellido_1 || "N/A"}</Text>
              )}
            </Field>
          </Box>

          <Box flex={1}>
            <Field label="Segundo apellido">
              {editMode ? (
                <Input {...register("apellido_2")} type="text" size="md" />
              ) : (
                <Text py={2}>{currentUser?.apellido_2 || "N/A"}</Text>
              )}
            </Field>
          </Box>
        </Flex>

        <Flex
          direction={{ base: "column", md: "row" }}
          gap={4}
          mt={4}
        >


          <Box flex={1}>
            <Field
              label="Email"
              invalid={!!errors.email}
              errorText={errors.email?.message}
            >
              {editMode ? (
                <Input
                  {...register("email", {
                    required: "El correo es obligatorio",
                    pattern: emailPattern,
                  })}
                  type="email"
                  size="md"
                />
              ) : (
                <Text py={2}>{currentUser?.email || "N/A"}</Text>
              )}
            </Field>
          </Box>
        </Flex>

        <Flex mt={4} gap={3}>
          <Button
            variant="solid"
            onClick={toggleEditMode}
            type={editMode ? "button" : "submit"}
            loading={editMode ? isSubmitting : false}
            disabled={editMode ? !isDirty : false}
          >
            {editMode ? "Guardar" : "Editar"}
          </Button>
          {editMode && (
            <Button
              variant="subtle"
              colorScheme="gray"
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

export default UserInformation
