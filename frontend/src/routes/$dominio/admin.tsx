import {
  Badge,
  Container,
  Flex,
  Heading,
  Table,
} from "@chakra-ui/react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createRoute, redirect } from "@tanstack/react-router"
import { searchSchema } from "@/hooks/usePaginatedNavigate" 
import { UsersService, type UserPublic } from "@/client"

import AddUser from "@/components/Admin/AddUser"
import { UserActionsMenu } from "@/components/Common/UserActionsMenu"
import PendingUsers from "@/components/Pending/PendingUsers"
import {
  PaginationItems,
  PaginationNextTrigger,
  PaginationPrevTrigger,
  PaginationRoot,
} from "@/components/ui/pagination"

import { DominioLayoutRoute } from "./_layout" // ✅ layout padre
import { usePaginatedNavigate } from "@/hooks/usePaginatedNavigate"
import { PhoneDisplay } from "@/components/ui/PhoneDisplay"
import { RouteTemplate, isRouteAllowedForRole, mapRawRole, getHomeRouteForRole, } from "@/security/rolePermissions"


const PER_PAGE = 10

function getUsersQueryOptions({ page }: { page: number }) {
  return {
    queryFn: () =>
      UsersService.usersReadUsers((page - 1) * PER_PAGE, PER_PAGE),
    queryKey: ["users", { page }],
  }
}

function UsersTable() {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])
  const isPlatformAdmin = currentUser?.role_name === "platform_admin"
   
   
  const { page } = DominioAdminRoute.useSearch() as { page: number }

  const { data, isLoading, isPlaceholderData } = useQuery({
    ...getUsersQueryOptions({ page }),
    placeholderData: (prevData) => prevData,
  })
   
 
  const { dominio } = DominioAdminRoute.useParams()

  const { setPage } = usePaginatedNavigate() 


  const users = data?.data.slice(0, PER_PAGE) ?? []
  const count = data?.count ?? 0

  if (isLoading) return <PendingUsers />

  return (
    
    <>
      <Table.Root size={{ base: "sm", md: "md" }}>
        <Table.Header>
          <Table.Row>
            <Table.ColumnHeader w="sm">Nombre completo</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Email</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Teléfono</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Rol</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Estado</Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Acciones</Table.ColumnHeader>
          </Table.Row>
        </Table.Header>
        <Table.Body>
          {users?.map((user) => (
            <Table.Row key={user.id} opacity={isPlaceholderData ? 0.5 : 1}>
              <Table.Cell color={!user.full_name ? "gray" : "inherit"}>
                {user.full_name || "N/D"}
                {currentUser?.id === user.id && (
                  <Badge ml="1" colorScheme="teal">
                    You
                  </Badge>
                )}
              </Table.Cell>
              <Table.Cell truncate maxW="sm">
                {user.email}
              </Table.Cell>
              <Table.Cell truncate maxW="sm">
                  <PhoneDisplay value={user.telefono_contacto} />

              </Table.Cell>
              <Table.Cell>{user.role_name}</Table.Cell>
              <Table.Cell>{user.is_active ? "Active" : "Inactive"}</Table.Cell>
              <Table.Cell>
                {(() => {
                  console.log("📥 Props que se envían a UserActionsMenu:", {
                    user,
                    disabled: currentUser?.id === user.id
                  })
                  return null
                })()}
                <UserActionsMenu
                  user={user}
                  canAssignAdmin={isPlatformAdmin}
                  disabled={currentUser?.id === user.id}
                />
              </Table.Cell>
            </Table.Row>
          ))}
        </Table.Body>
      </Table.Root>
      <Flex justifyContent="flex-end" mt={4}>
        <PaginationRoot
          count={count}
          pageSize={PER_PAGE}
          onPageChange={({ page }) => setPage('/$dominio/admin',page, dominio)}
        >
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

function Admin() {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])
  const isPlatformAdmin = currentUser?.role_name === "platform_admin"
  return (
    <Container maxW="full">
      <Heading size="lg" pt={0}>
        Gestión de Usuarios
      </Heading>
      <AddUser canAssignAdmin={isPlatformAdmin} allowAdminRole={true} />
      <UsersTable />
    </Container>
  )
}



export const DominioAdminRoute = createRoute({
  path: "/admin", 
  component: Admin,
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
          const qc = context.queryClient
          const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
          const role = mapRawRole(currentUser?.role_name)
          if (!isRouteAllowedForRole(role, RouteTemplate.ADMIN_USERS)) {
            const to = getHomeRouteForRole(role)
            throw redirect({
              to,
              params: { dominio: params.dominio },
              replace: true,
            })
          }
        },
  validateSearch: (search) => searchSchema.parse(search),
})
