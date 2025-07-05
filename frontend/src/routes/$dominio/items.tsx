import {
  Container,
  EmptyState,
  Flex,
  Heading,
  Table,
  VStack,
} from "@chakra-ui/react"
import { useQuery } from "@tanstack/react-query"
import { createRoute, useNavigate } from "@tanstack/react-router"
import { z } from "zod"
import { FiSearch } from "react-icons/fi"

import { ItemsService } from "@/client"
import { ItemActionsMenu } from "@/components/Common/ItemActionsMenu"
import AddItem from "@/components/Items/AddItem"
import PendingItems from "@/components/Pending/PendingItems"
import {
  PaginationItems,
  PaginationNextTrigger,
  PaginationPrevTrigger,
  PaginationRoot,
} from "@/components/ui/pagination"
import { DominioLayoutRoute } from "./_layout"

const itemsSearchSchema = z.object({
  page: z.number().catch(1),
})

const PER_PAGE = 5

function getItemsQueryOptions({ page }: { page: number }) {
  return {
    queryFn: () =>
      ItemsService.itemsReadItems((page - 1) * PER_PAGE, PER_PAGE),
    queryKey: ["items", { page }],
  }
}

function ItemsTable() {
  const navigate = useNavigate({ from: DominioItemsRoute.fullPath })
  const { page } = DominioItemsRoute.useSearch()

  const { data, isLoading, isPlaceholderData } = useQuery({
    ...getItemsQueryOptions({ page }),
    placeholderData: (prevData) => prevData,
  })

  type ItemsSearch = z.infer<typeof itemsSearchSchema>
  const setPage = (page: number) =>
    navigate({
      search: (prev:ItemsSearch) => ({ ...prev, page }),
    })

  const items = data?.data.slice(0, PER_PAGE) ?? []
  const count = data?.count ?? 0

  if (isLoading) return <PendingItems />

  if (items.length === 0) {
    return (
      <EmptyState.Root>
        <EmptyState.Content>
          <EmptyState.Indicator>
            <FiSearch />
          </EmptyState.Indicator>
          <VStack textAlign="center">
            <EmptyState.Title>No se han registrado solicitudes</EmptyState.Title>
            <EmptyState.Description>
              Solicite a través del chatbot
            </EmptyState.Description>
          </VStack>
        </EmptyState.Content>
      </EmptyState.Root>
    )
  }

  return (
    <>
      <Table.Root size={{ base: "sm", md: "md" }}>
        <Table.Header>
          <Table.Row>
            <Table.ColumnHeader w="sm">ID</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Título</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Descripción</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Estado</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Comentarios</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Acciones</Table.ColumnHeader>
          </Table.Row>
        </Table.Header>
        <Table.Body>
          {items.map((item) => (
            <Table.Row key={item.id} opacity={isPlaceholderData ? 0.5 : 1}>
              <Table.Cell truncate maxW="sm">{item.id}</Table.Cell>
              <Table.Cell truncate maxW="sm">{item.title}</Table.Cell>
              <Table.Cell color={!item.description ? "gray" : "inherit"} wordBreak="break-word" maxW="10%">
                {item.description || "N/A"}
              </Table.Cell>
              <Table.Cell color={!item.status ? "gray" : "inherit"} wordBreak="break-word" maxW="10%">
                {item.status || "N/A"}
              </Table.Cell>
              <Table.Cell color={!item.comments ? "gray" : "inherit"} wordBreak="break-word" maxW="10%">
                {item.comments || "N/A"}
              </Table.Cell>
              <Table.Cell>
                <ItemActionsMenu item={item} />
              </Table.Cell>
            </Table.Row>
          ))}
        </Table.Body>
      </Table.Root>
      <Flex justifyContent="flex-end" mt={4}>
        <PaginationRoot count={count} pageSize={PER_PAGE} onPageChange={({ page }) => setPage(page)}>
          <Flex>
            <PaginationPrevTrigger />
            <PaginationItems />
            <PaginationNextTrigger />
          </Flex>
        </PaginationRoot>
      </Flex>
    </>
  )
}

function Items() {
  return (
    <Container maxW="full">
      <Heading size="lg" pt={12}>
        Solicitudes
      </Heading>
      <AddItem />
      <ItemsTable />
    </Container>
  )
}

export const DominioItemsRoute = createRoute({
  path: "/items",
  component: Items,
  getParentRoute: () => DominioLayoutRoute,
  validateSearch: (search) => itemsSearchSchema.parse(search),
})
