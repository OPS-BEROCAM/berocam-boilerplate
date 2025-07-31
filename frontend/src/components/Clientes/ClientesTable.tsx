import {
  Table,
  Flex,
  Spinner,
  IconButton,
} from "@chakra-ui/react"

 
import { FaEdit as EditIcon, FaTrash as DeleteIcon } from "react-icons/fa"

import { useClientesUsuario } from "@/hooks/useClientesUsuario"
 
import type { ClienteOut } from "@/client"

type ClientesTableProps = {
  onEditarCliente: (cliente: ClienteOut) => void
}

export function ClientesTable({ onEditarCliente }: ClientesTableProps) {
  const { data: cliente, isLoading, isError } = useClientesUsuario()
 

  if (isLoading) return <Spinner />
  if (isError || !cliente) return <p>Error al cargar los datos.</p>
  console.log("Componente IconButton:",IconButton)  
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
        <Table.Row key={cliente?.id}>
          <Table.Cell>
            {[cliente?.nombre, cliente?.apellido_1, cliente?.apellido_2]
              .filter(Boolean)
              .join(" ")}
          </Table.Cell>
          <Table.Cell>{cliente?.numero_documento ?? "—"}</Table.Cell>
          <Table.Cell>{cliente?.email ?? "—"}</Table.Cell>
          <Table.Cell>{cliente?.telefono ?? "—"}</Table.Cell>
          <Table.Cell>
            <Flex gap={2}>
              <IconButton
                aria-label="Editar"
                onClick={() => onEditarCliente(cliente)}
                
              >
              <EditIcon  style={{ width: "1em", height: "1em" } } />
              </IconButton>
              <IconButton
                aria-label="Eliminar"
                colorScheme="red"
                onClick={() => {
                  // aquí podrías lanzar confirmación y eliminación
                }}
              >
              <DeleteIcon style={{ width: "1em", height: "1em" } }/>
              </IconButton>
            </Flex>
          </Table.Cell>
        </Table.Row>
      </Table.Body>
    </Table.Root>
  )
}