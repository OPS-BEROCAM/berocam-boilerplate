import {
  Table,
  Flex,
  Spinner,
  IconButton,
} from "@chakra-ui/react"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useTranslation } from "react-i18next"

import { PhoneDisplay } from "@/components/ui/PhoneDisplay"
import { FaEdit as EditIcon, FaTrash as DeleteIcon } from "react-icons/fa"

import { useCuentasUsuario } from "@/hooks/useCuentasUsuario"
import useCustomToast from "@/hooks/useCustomToast"
import { CuentasService, type CuentaOut } from "@/client"

type ClientesTableProps = {
  onEditarCuenta: (cuenta: CuentaOut) => void
}

export function ClientesTable({ onEditarCuenta }: ClientesTableProps) {
  const { t } = useTranslation("userSettings")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { data: cuentas, isLoading, isError } = useCuentasUsuario()
  const deleteCuenta = useMutation({
    mutationFn: async (cuentaId: string) => {
      await CuentasService.cuentasEliminarCuenta(cuentaId)
    },
    onSuccess: async () => {
      showSuccessToast(t("clientsTable.messages.deleteSuccess"))
      await queryClient.invalidateQueries({ queryKey: ["cuentas"] })
    },
    onError: (error: any) => {
      const detail =
        error?.body?.detail ??
        error?.response?.data?.detail ??
        error?.detail ??
        error?.message ??
        t("clientsTable.messages.deleteError")

      const description =
        typeof detail === "string" ? detail : JSON.stringify(detail)

      showErrorToast(description)
    },
  })

  if (isLoading) return <Spinner />

  if (isError)
    return <p>{t("clientsTable.messages.loadingError")}</p>

  if (!cuentas || cuentas.length === 0)
    return <p>{t("clientsTable.messages.empty")}</p>

  return (
    <Table.Root>
      <Table.Header>
        <Table.Row>
          <Table.ColumnHeader>
            {t("clientsTable.columns.fullName")}
          </Table.ColumnHeader>
          <Table.ColumnHeader>
            {t("clientsTable.columns.document")}
          </Table.ColumnHeader>
          <Table.ColumnHeader>
            {t("clientsTable.columns.email")}
          </Table.ColumnHeader>
          <Table.ColumnHeader>
            {t("clientsTable.columns.phone")}
          </Table.ColumnHeader>
          <Table.ColumnHeader>
            {t("clientsTable.columns.actions")}
          </Table.ColumnHeader>
        </Table.Row>
      </Table.Header>
      <Table.Body>
        {cuentas.map((c) => (
          <Table.Row key={c.id}>
            <Table.Cell>
              {[c.nombre, c.apellido_1, c.apellido_2]
                .filter(Boolean)
                .join(" ")}
            </Table.Cell>
            <Table.Cell>{c.numero_documento ?? "—"}</Table.Cell>
            <Table.Cell>{c.email ?? "—"}</Table.Cell>
            <Table.Cell>
              <PhoneDisplay value={c.telefono} />
            </Table.Cell>
            <Table.Cell>
              <Flex gap={2}>
                <IconButton
                  aria-label={t("clientsTable.aria.edit")}
                  onClick={() => onEditarCuenta(c)}
                >
                  <EditIcon style={{ width: "1em", height: "1em" }} />
                </IconButton>
                <IconButton
                  aria-label={t("clientsTable.aria.delete")}
                  colorScheme="red"
                  onClick={() => {
                    const ok = window.confirm(
                      t("clientsTable.messages.deleteConfirm"),
                    )
                    if (!ok) return
                    deleteCuenta.mutate(c.id)
                  }}
                  loading={deleteCuenta.isPending}
                >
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
