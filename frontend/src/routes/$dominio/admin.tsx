import { useEffect, useMemo, useState } from "react"
import {
  Badge,
  Button,
  Box,
  Container,
  Flex,
  Heading,
  HStack,
  Icon,
  Input,
  Table,
  Text,
} from "@chakra-ui/react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createRoute, redirect, useNavigate } from "@tanstack/react-router"
import { searchSchema } from "@/hooks/usePaginatedNavigate" 
import { UsersService, type UserPublic } from "@/client"
import { FiChevronDown, FiSearch } from "react-icons/fi"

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

type SortDirection = "asc" | "desc"
type SortKey = "full_name" | "email" | "telefono" | "role" | "status"
type SortState = { key: SortKey; direction: SortDirection } | null

function getUsersQueryOptions({ page, q }: { page: number; q?: string }) {
  return {
    queryFn: () =>
      UsersService.usersReadUsers((page - 1) * PER_PAGE, PER_PAGE, q || undefined),
    queryKey: ["users", { page, q }],
  }
}

function UsersTable() {
  const navigate = useNavigate({ from: DominioAdminRoute.fullPath })
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])
  const isPlatformAdmin = currentUser?.role_name === "platform_admin"
  const [sort, setSort] = useState<SortState>(null)
   
   
  const { page, q } = DominioAdminRoute.useSearch() as { page: number; q?: string }
  const normalizedQuery = (q ?? "").trim()
  const [searchDraft, setSearchDraft] = useState(normalizedQuery)

  const { data, isLoading, isPlaceholderData } = useQuery({
    ...getUsersQueryOptions({ page, q: normalizedQuery || undefined }),
    placeholderData: (prevData) => prevData,
  })
   
 
  const { dominio } = DominioAdminRoute.useParams()

  const { setPage } = usePaginatedNavigate() 

  useEffect(() => {
    setSearchDraft(normalizedQuery)
  }, [normalizedQuery])

  const applySearch = (nextQuery: string) => {
    navigate({
      search: (prev) => ({
        ...prev,
        q: nextQuery,
        page: 1,
      }),
    })
  }


  const users = data?.data.slice(0, PER_PAGE) ?? []
  const count = data?.count ?? 0

  const usersSorted = useMemo(() => {
    if (!sort) return users

    const direction = sort.direction === "asc" ? 1 : -1
    const getValue = (user: UserPublic) => {
      switch (sort.key) {
        case "full_name":
          return user.full_name ?? ""
        case "email":
          return user.email ?? ""
        case "telefono":
          return user.telefono_contacto ?? ""
        case "role":
          return user.role_name ?? ""
        case "status":
          return user.is_active ? 1 : 0
        default:
          return ""
      }
    }

    return [...users].sort((a, b) => {
      const aValue = getValue(a)
      const bValue = getValue(b)

      if (typeof aValue === "number" && typeof bValue === "number") {
        if (aValue === bValue) return 0
        return (aValue - bValue) * direction
      }

      const aText = String(aValue).trim().toLowerCase()
      const bText = String(bValue).trim().toLowerCase()
      if (aText === bText) return 0
      return (
        aText.localeCompare(bText, undefined, { numeric: true, sensitivity: "base" }) *
        direction
      )
    })
  }, [users, sort])

  const toggleSort = (key: SortKey) => {
    setSort((current) => {
      if (!current || current.key !== key) return { key, direction: "asc" }
      if (current.direction === "asc") return { key, direction: "desc" }
      return null
    })
  }

  const getAriaSort = (key: SortKey) => {
    if (!sort || sort.key !== key) return "none"
    return sort.direction === "asc" ? "ascending" : "descending"
  }

  const SortHeader = ({
    label,
    sortKey,
  }: {
    label: string
    sortKey: SortKey
  }) => {
    const isActive = sort?.key === sortKey
    const direction = isActive ? sort.direction : null

    return (
      <Button
        variant="ghost"
        size="xs"
        w="full"
        justifyContent="flex-start"
        onClick={() => toggleSort(sortKey)}
        px={1}
      >
        <HStack gap={1}>
          <Text as="span">{label}</Text>
          <Icon
            as={FiChevronDown}
            opacity={isActive ? 1 : 0.35}
            transform={direction === "asc" ? "rotate(180deg)" : "none"}
            transition="transform 0.2s, opacity 0.2s"
          />
        </HStack>
      </Button>
    )
  }

  if (isLoading) return <PendingUsers />

  return (
    
    <>
      <Flex
        gap={3}
        alignItems={{ base: "stretch", md: "end" }}
        flexWrap="wrap"
        mb={4}
      >
        <Box maxW="360px" w="100%">
          <Text mb={1} color="gray.600" fontSize="sm">
            Buscar usuarios
          </Text>
          <Box position="relative">
            <Box
              position="absolute"
              left="10px"
              top="50%"
              transform="translateY(-50%)"
              pointerEvents="none"
            >
              <FiSearch />
            </Box>
            <Input
              pl="32px"
              placeholder="Nombre, teléfono o email"
              value={searchDraft}
              onChange={(e) => setSearchDraft(e.currentTarget.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  applySearch(searchDraft.trim())
                }
              }}
              size="sm"
              borderColor="gray.300"
              autoComplete="off"
            />
          </Box>
        </Box>
        <HStack gap={2}>
          <Button size="sm" variant="solid" onClick={() => applySearch(searchDraft.trim())}>
            <HStack gap={2}>
              <Icon as={FiSearch} />
              <span>Buscar</span>
            </HStack>
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              setSearchDraft("")
              applySearch("")
            }}
          >
            Limpiar
          </Button>
        </HStack>
      </Flex>

      <Table.Root size={{ base: "sm", md: "md" }}>
        <Table.Header>
          <Table.Row>
            <Table.ColumnHeader w="sm" aria-sort={getAriaSort("full_name")}>
              <SortHeader label="Nombre completo" sortKey="full_name" />
            </Table.ColumnHeader>
            <Table.ColumnHeader w="sm" aria-sort={getAriaSort("email")}>
              <SortHeader label="Email" sortKey="email" />
            </Table.ColumnHeader>
            <Table.ColumnHeader w="sm" aria-sort={getAriaSort("telefono")}>
              <SortHeader label="Teléfono" sortKey="telefono" />
            </Table.ColumnHeader>
            <Table.ColumnHeader w="sm" aria-sort={getAriaSort("role")}>
              <SortHeader label="Rol" sortKey="role" />
            </Table.ColumnHeader>
            <Table.ColumnHeader w="sm" aria-sort={getAriaSort("status")}>
              <SortHeader label="Estado" sortKey="status" />
            </Table.ColumnHeader>
            <Table.ColumnHeader w="sm">Acciones</Table.ColumnHeader>
          </Table.Row>
        </Table.Header>
        <Table.Body>
          {usersSorted?.map((user) => (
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
