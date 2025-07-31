import {
  Table,
  Badge,
  Button,
  Flex,
  Heading,
  Container,
  Spinner,
  IconButton,
} from "@chakra-ui/react"
import { EditIcon, DeleteIcon } from "@chakra-ui/icons"
import { useNavigate } from "@tanstack/react-router"
import useAuth from "@/hooks/useAuth"
import { useClientesUsuario}  from "@/hooks/useClientesUsuario"

export function ClientesTable() {
  const { data: cliente, isLoading, isError } = useClientesUsuario()
  const navigate = useNavigate()

  if (isLoading) return <Spinner />
  if (isError || !cliente) return <p>Error al cargar los datos.</p>

  return (
    <Table.Root>
      <Table.Header>
        <Table.Row>
          <Table.ColumnHeader>Nombre completo</Table.ColumnHeader>
          <Table.ColumnHeader>Documento</Table.ColumnHeader>
          <Table.ColumnHeader>Email</Table.ColumnHeader>
          <Table.ColumnHeader>Teléfono</Table.ColumnHeader>
          <Table.ColumnHeader>Acciones</Table.ColumnHeader>
        </Table.Row>
      </Table.Header>
      <Table.Body>
        <Table.Row key={cliente.id}>
          <Table.Cell>{[cliente.nombre, cliente.apellido_1, cliente.apellido_2].filter(Boolean).join(" ")}</Table.Cell>
          <Table.Cell>{cliente.numero_documento ?? "—"}</Table.Cell>
          <Table.Cell>{cliente.email ?? "—"}</Table.Cell>
          <Table.Cell>{cliente.telefono ?? "—"}</Table.Cell>
          <Table.Cell>
            <Flex gap={2}>
              <IconButton
                icon={<EditIcon />}
                aria-label="Editar"
                onClick={() => navigate({ to: "/clientes/editar", search: { id: cliente.id } })}
              />
              <IconButton
                icon={<DeleteIcon />}
                aria-label="Eliminar"
                colorScheme="red"
                onClick={() => {
                  // aquí podrías lanzar confirmación y eliminación
                }}
              />
            </Flex>
          </Table.Cell>
        </Table.Row>
      </Table.Body>
    </Table.Root>
  )
}
