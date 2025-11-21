import {
  Button,
  Container,
  Flex,
  useDisclosure,
} from "@chakra-ui/react"
import { useState } from "react"
import type { ClienteOut } from "@/client"
import { ClienteModal } from "@/components/Clientes/ClientesModal"
import { ClientesTable } from "@/components/Clientes/ClientesTable"
import { useTranslation } from "react-i18next"


export function ClientesPage() {
  const { t } = useTranslation("userSettings")

  const { open, onOpen, onClose } = useDisclosure()
  const [clienteSeleccionado, setClienteSeleccionado] = useState<ClienteOut | undefined>()

  const abrirNuevoCliente = () => {
    setClienteSeleccionado(undefined)
    onOpen()
  }

  const abrirEdicionCliente = (cliente: ClienteOut) => {
    setClienteSeleccionado(cliente)
    onOpen()
  }

  return (
    <Container maxW="full">
      <Flex justifyContent="space-between" alignItems="center" pt={12}>
       {/* <Heading size="lg">Datos de clientes gestionados</Heading> */}
        <Button colorScheme="teal" onClick={abrirNuevoCliente}>
          {t("clientsTable.button.newBilling")}
        </Button>
      </Flex>

      <ClientesTable onEditarCliente={abrirEdicionCliente} />

      <ClienteModal
        isOpen={open}
        onClose={onClose}
        initialData={clienteSeleccionado}
      />
    </Container>
  )
}
