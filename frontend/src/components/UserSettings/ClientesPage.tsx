import {
  Container,
  Flex,
  Heading,
  Button,
  useDisclosure,
  
} from "@chakra-ui/react"
import { useState } from "react"
import type { ClienteOut } from "@/client/ClienteOut"
import { useClientesUsuario } from "@/hooks/useClientesUsuario"
import { ClientesTable } from "@/components/Clientes/ClientesTable"
import { ClienteModal } from "@/components/Clientes/ClienteModal"

export function ClientesPage() {
  const { isOpen, onOpen, onClose } = useDisclosure()
  const [clienteSeleccionado, setClienteSeleccionado] = useState<ClienteOut | undefined>()
  const toast = useToast()

  const abrirNuevoCliente = () => {
    setClienteSeleccionado(undefined)
    onOpen()
  }

  const abrirEditarCliente = (cliente: ClienteOut) => {
    setClienteSeleccionado(cliente)
    onOpen()
  }

  const cerrarModal = () => {
    setClienteSeleccionado(undefined)
    onClose()
  }

  return (
    <Container maxW="full">
      <Flex justifyContent="space-between" alignItems="center" pt={12}>
        <Heading size="lg">Gestión de Clientes</Heading>
        <Button colorScheme="teal" onClick={abrirNuevoCliente}>
          Nuevo Cliente
        </Button>
      </Flex>

      <ClientesTable onEditarCliente={abrirEditarCliente} />

      <ClienteModal
        isOpen={isOpen}
        onClose={cerrarModal}
        initialData={clienteSeleccionado}
      />
    </Container>
  )
}
