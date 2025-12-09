import {
  Button,
  Container,
  Flex,
  useDisclosure,
} from "@chakra-ui/react"
import { useState } from "react"
import type { CuentaOut } from "@/client"
import { CuentaModal } from "@/components/Clientes/ClientesModal"
import { ClientesTable } from "@/components/Clientes/ClientesTable"
import { useTranslation } from "react-i18next"


export function ClientesPage() {
  const { t } = useTranslation("userSettings")

  const { open, onOpen, onClose } = useDisclosure()
  const [cuentaSeleccionada, setCuentaSeleccionada] = useState<CuentaOut | undefined>()

  const abrirNuevaCuenta = () => {
    setCuentaSeleccionada(undefined)
    onOpen()
  }

  const abrirEdicionCuenta = (cuenta: CuentaOut) => {
    setCuentaSeleccionada(cuenta)
    onOpen()
  }

  return (
    <Container maxW="full">
      <Flex justifyContent="space-between" alignItems="center" pt={12}>
       {/* <Heading size="lg">Datos de cuentas gestionadas</Heading> */}
        <Button colorScheme="teal" onClick={abrirNuevaCuenta}>
          {t("clientsTable.button.newBilling")}
        </Button>
      </Flex>

      <ClientesTable onEditarCuenta={abrirEdicionCuenta} />

      <CuentaModal
        isOpen={open}
        onClose={onClose}
        initialData={cuentaSeleccionada}
      />
    </Container>
  )
}
