import {
  Table,
  Flex,
  Spinner,
  IconButton,
} from "@chakra-ui/react"

import { PhoneDisplay } from "@/components/ui/PhoneDisplay"

import { FaEdit as EditIcon, FaTrash as DeleteIcon } from "react-icons/fa"

import { useClientesUsuario } from "@/hooks/useClientesUsuario"
 
import type { ClienteOut } from "@/client"

type ClientesTableProps = {
  onEditarCliente: (cliente: ClienteOut) => void
}

export function ClientesTable({ onEditarCliente }: ClientesTableProps) {
  const { data: cliente, isLoading, isError } = useClientesUsuario()
 

  if (isLoading) return <Spinner />
  if (isError)  return <p>Error al cargar los datos.</p>
  else if (!cliente || cliente.length == 0 ) return <p>No hay ninguna acuenta asociada todavía.</p>
  else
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
        {cliente.map((c) => (
          <Table.Row key={c.id}>
            <Table.Cell>
              {[c.nombre, c.apellido_1, c.apellido_2].filter(Boolean).join(" ")}
            </Table.Cell>
            <Table.Cell>{c.numero_documento ?? "—"}</Table.Cell>
            <Table.Cell>{c.email ?? "—"}</Table.Cell>
            <Table.Cell>  <PhoneDisplay value={c.telefono } /> </Table.Cell>
            <Table.Cell>
              <Flex gap={2}>
                <IconButton aria-label="Editar" onClick={() => onEditarCliente(c)}>
                  <EditIcon style={{ width: "1em", height: "1em" }} />
                </IconButton>
                <IconButton aria-label="Eliminar" colorScheme="red" onClick={() => {/* confirm */}}>
                  <DeleteIcon style={{ width: "1em", height: "1em" }} />
                </IconButton>
              </Flex>
            </Table.Cell>
          </Table.Row>
        ))}
      </Table.Body>
    </Table.Root>
  )
}