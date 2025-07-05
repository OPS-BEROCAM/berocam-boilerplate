import {
  Box,
  Button,
  Container,
  Flex,
  Heading,
  Input,
  Text,
} from "@chakra-ui/react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { type SubmitHandler, useForm } from "react-hook-form"

import {
  type ApiError,
  type ClienteUpdate,
  ClientesService,
} from "@/client"
import useAuth from "@/hooks/useAuth"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { Field } from "../ui/field"

const ClienteInformation = () => {
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()
  const [editMode, setEditMode] = useState(false)
  const { user } = useAuth()  // recuperas el usuario actual

  // 🔍 Cargar cliente del usuario actual
  const { data: cliente, isLoading } = useQuery<ClienteUpdate>({
    queryKey: ["cliente", user?.id],
    queryFn: () => ClientesService.clientesObtenerClientePorUsuario(user!.id),
    enabled: !!user,
  })

  const {
    register,
    handleSubmit,
    reset,
    getValues,
    formState: { isSubmitting,  isDirty },
  } = useForm<ClienteUpdate>({
    mode: "onBlur",
    criteriaMode: "all",
    defaultValues: {
      nombre: cliente?.nombre,
      apellido_1: cliente?.apellido_1,
      email: cliente?.email,
    },
  })

  const toggleEditMode = () => setEditMode(!editMode)

  const mutation = useMutation({
    mutationFn: (data: ClienteUpdate) =>
      ClientesService.clientesActualizarCliente(cliente!.id, data ),
    onSuccess: () => {
      showSuccessToast("Cliente actualizado correctamente.")
      queryClient.invalidateQueries({ queryKey: ["cliente", user?.id] })
    },
    onError: (err: ApiError) => handleError(err),
  })

  const onSubmit: SubmitHandler<ClienteUpdate> = async (data) => {
    mutation.mutate(data)
  }

  const onCancel = () => {
    reset()
    toggleEditMode()
  }

  if (isLoading) return <Text>Cargando datos...</Text>
  if (!cliente) return <Text>No se encontró el cliente.</Text>

  return (
    <Container maxW="full">
      <Heading size="sm" py={4}>
        Datos del cliente
      </Heading>
      <Box
        w={{ sm: "full", md: "sm" }}
        as="form"
        onSubmit={handleSubmit(onSubmit)}
      >
        <Field label="Nombre">
          {editMode ? (
            <Input {...register("nombre", { maxLength: 50 })} type="text" />
          ) : (
            <Text py={2}>{cliente.nombre || "N/A"}</Text>
          )}
        </Field>
        <Field mt={4} label="Primer apellido">
          {editMode ? (
            <Input {...register("apellido_1")} type="text" />
          ) : (
            <Text py={2}>{cliente.apellido_1 || "N/A"}</Text>
          )}
        </Field>
        <Field mt={4} label="Email">
          {editMode ? (
            <Input {...register("email")} type="email" />
          ) : (
            <Text py={2}>{cliente.email || "N/A"}</Text>
          )}
        </Field>
        <Flex mt={4} gap={3}>
          <Button
            variant="solid"
            onClick={toggleEditMode}
            type={editMode ? "submit" : "button"}
            loading={editMode && isSubmitting}
            disabled={editMode && (!isDirty || !getValues("email"))}
          >
            {editMode ? "Guardar" : "Editar"}
          </Button>
          {editMode && (
            <Button variant="subtle" onClick={onCancel} disabled={isSubmitting}>
              Cancelar
            </Button>
          )}
        </Flex>
      </Box>
    </Container>
  )
}

export default ClienteInformation
