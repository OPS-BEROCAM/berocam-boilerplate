// routes/$dominio/help_request.tsx
// -------------------------------------------------------------
// ✔ Scroll VERTICAL en la lista cuando haga falta (overflowY="auto").
// ✔ HORIZONTAL: móvil/tablet (base–md): PERMITIDO; desktop (lg+): OCULTO.
// ✔ Desktop: SIN TRUNCADO. Contenido envuelve (word-break/white-space).
// ✔ Tabla ocupa 100% en desktop; en móvil/ipad tiene minW para permitir X-scroll.
// ✔ Toggle de filtros con texto + unicode (► / ▼), sin icon libraries.
// ✔ Chakra UI v3: Collapsible (no existe Collapse).
// ✔ Paginación fija abajo; su contenedor admite X-scroll en pantallas pequeñas.
// ✔ TanStack Router: paginación en querystring (page).
// -------------------------------------------------------------

import {
  Box,
  Button,
  Collapsible,
  Container,
  EmptyState,
  Flex,
  Heading,
  HStack,
  Input,
  Table,
  Text,
  VStack,
  chakra,
} from "@chakra-ui/react"
import { useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { createRoute, useNavigate } from "@tanstack/react-router"
import { z } from "zod"

import { HelpRequestsService } from "@/client"
import { HelpRequestActionMenu } from "@/components/Common/HelpRequestActionMenu"
import AddItem from "@/components/Items/AddItem"
import PendingItems from "@/components/Pending/PendingItems"
import {
  PaginationItems,
  PaginationNextTrigger,
  PaginationPrevTrigger,
  PaginationRoot,
} from "@/components/ui/pagination"
import { DominioLayoutRoute } from "./_layout"

/* -------------------------------------------------------------
   Búsqueda en URL (paginación)
------------------------------------------------------------- */
const itemsSearchSchema = z.object({
  page: z.number().catch(1),
})

/* -------------------------------------------------------------
   Helpers base
------------------------------------------------------------- */
const HtmlSelect = chakra("select")
const PER_PAGE = 5

function getHRQueryOptions({ page }: { page: number }) {
  return {
    queryFn: () =>
      HelpRequestsService.helpRequestsListHelpRequests(
        undefined, // userQ
        undefined, // canal
        undefined, // rango fecha
        true,      // solo abiertas (ejemplo)
        "created_at",
        "desc",
        PER_PAGE,
        (page - 1) * PER_PAGE
      ),
    queryKey: ["helpRequests", { page, perPage: PER_PAGE }],
  }
}

/* -------------------------------------------------------------
   Tipos de filtros (UI)
------------------------------------------------------------- */
type SessionFilters = {
  userQ?: string
  canal?: string | "all"
  from?: string // YYYY-MM-DD (local)
  to?: string   // YYYY-MM-DD (local)
}

/** YYYY-MM-DD en zona local del cliente */
function todayLocalYMD(): string {
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, "0")
  const d = String(now.getDate()).padStart(2, "0")
  return `${y}-${m}-${d}`
}

/* -------------------------------------------------------------
   Ruta (declarada antes de hooks que la usan)
------------------------------------------------------------- */
export const DominioHelpRequestsRoute = createRoute({
  path: "/help_request",
  component: HelpRequest,
  getParentRoute: () => DominioLayoutRoute,
  validateSearch: (search) => itemsSearchSchema.parse(search),
})

/* -------------------------------------------------------------
   Barra de filtros (colapsable con Chakra v3 Collapsible)
------------------------------------------------------------- */
function FilterBar({
  value,
  onChange,
  onSubmit,
  onReset,
  isOpen,
}: {
  value: SessionFilters
  onChange: (f: SessionFilters) => void
  onSubmit: () => void
  onReset: () => void
  isOpen: boolean
}) {
  const v = value || {}

  return (
    <Collapsible.Root open={isOpen}>
      <Collapsible.Content>
        <Box
          py={3}
          display="grid"
          gridTemplateColumns={{ base: "1fr", md: "2fr 1fr 1fr 1fr auto" }}
          gap={3}
          alignItems="end"
        >
          {/* Búsqueda */}
          <Box>
            <Text mb={1} color="gray.600" fontSize="sm">
              Usuario
            </Text>
            <Input
              placeholder="Nombre, email, teléfono..."
              value={v.userQ ?? ""}
              onChange={(e) =>
                onChange({ ...v, userQ: (e.target as HTMLInputElement).value })
              }
              size="sm"
              borderColor="gray.300"
            />
          </Box>

          {/* Canal */}
          <Box>
            <Text mb={1} color="gray.600" fontSize="sm">
              Canal
            </Text>
            <HtmlSelect
              value={v.canal ?? "all"}
              onChange={(e) =>
                onChange({
                  ...v,
                  canal: (e.target as HTMLSelectElement).value as any,
                })
              }
              p={2}
              borderWidth="1px"
              borderRadius="md"
              borderColor="gray.300"
              width="100%"
            >
              <option value="all">Todos</option>
              <option value="whatsapp">WhatsApp</option>
              <option value="web">Web</option>
              <option value="voz">Voz</option>
              <option value="email">Email</option>
            </HtmlSelect>
          </Box>

          {/* Desde */}
          <Box>
            <Text mb={1} color="gray.600" fontSize="sm">
              Desde (fecha)
            </Text>
            <Input
              type="date"
              value={v.from ?? ""}
              onChange={(e) =>
                onChange({ ...v, from: (e.target as HTMLInputElement).value })
              }
              size="sm"
              borderColor="gray.300"
            />
          </Box>

          {/* Hasta */}
          <Box>
            <Text mb={1} color="gray.600" fontSize="sm">
              Hasta (fecha)
            </Text>
            <Input
              type="date"
              value={v.to ?? ""}
              onChange={(e) =>
                onChange({ ...v, to: (e.target as HTMLInputElement).value })
              }
              size="sm"
              borderColor="gray.300"
            />
          </Box>

          {/* Acciones */}
          <HStack gap={2} justifyContent={{ base: "flex-start", md: "flex-end" }}>
            <Button size="sm" variant="solid" onClick={onSubmit}>
              Buscar
            </Button>
            <Button size="sm" variant="ghost" onClick={onReset}>
              Limpiar
            </Button>
          </HStack>
        </Box>

        {/* Separador ligero (sin Divider) */}
        <Box w="full" borderTopWidth="1px" borderColor="gray.200" />
      </Collapsible.Content>
    </Collapsible.Root>
  )
}

/* -------------------------------------------------------------
   Tabla de items (scroll vertical; X responsive para móvil/tablet)
------------------------------------------------------------- */
function ItemsTable() {
  const HOY = useMemo(() => todayLocalYMD(), [])

  const [fDraft, setFDraft] = useState<SessionFilters>({
    canal: "all",
    from: HOY,
    to: HOY,
  })
  const [fApplied, setFApplied] = useState<SessionFilters>({
    canal: "all",
    from: HOY,
    to: HOY,
  })

  const [filtersOpen, setFiltersOpen] = useState(true)
  const applyFilters = () => setFApplied(fDraft)
  const resetFilters = () => {
    const base = { canal: "all" as const, userQ: "", from: HOY, to: HOY }
    setFDraft(base)
    setFApplied(base)
  }

  const navigate = useNavigate({ from: DominioHelpRequestsRoute.fullPath })
  const { page } = DominioHelpRequestsRoute.useSearch()
  type ItemsSearch = z.infer<typeof itemsSearchSchema>
  const setPage = (nextPage: number) =>
    navigate({ search: (prev: ItemsSearch) => ({ ...prev, page: nextPage }) })

  const { data, isLoading, isPlaceholderData } = useQuery({
    ...getHRQueryOptions({ page }),
    placeholderData: (prev) => prev,
  })

  const items = data?.data ?? []
  const count = data?.count ?? 0

  if (isLoading) return <PendingItems />

  return (
    <Flex direction="column" gap={2} h="full">
      {/* Toggle filtros (solo texto) */}
      <HStack justify="space-between" align="center">
        <Button
          size="sm"
          variant="ghost"
          p={0}
          h="auto"
          minW="unset"
          fontWeight="normal"
          textDecoration="underline"
          onClick={() => setFiltersOpen((s) => !s)}
        >
          {filtersOpen ? "▼ Ocultar filtros" : "► Mostrar filtros"}
        </Button>
      </HStack>

      {/* Barra de filtros */}
      <FilterBar
        value={fDraft}
        onChange={setFDraft}
        onSubmit={() => {
          setPage(1)
          applyFilters()
        }}
        onReset={() => {
          setPage(1)
          resetFilters()
        }}
        isOpen={filtersOpen}
      />

      {/* Contenedor de la lista:
          - Vertical: auto (aparece si hay overflow).
          - Horizontal:
              base–md: auto  (permite X-scroll en móvil/iPad)  ★
              lg+:    hidden (sin X-scroll en desktop)         ★
      */}
      <Box
        flex="1 1 0"
        minH={0}
        overflowY="auto"
        overflowX={{ base: "auto", md: "auto", lg: "hidden" }}  // ★
        borderWidth="1px"
        borderRadius="md"
      >
        {items.length === 0 ? (
          <EmptyState.Root>
            <EmptyState.Content>
              <VStack textAlign="center">
                <EmptyState.Title>
                  No se han registrado nuevas solicitudes
                </EmptyState.Title>
                <EmptyState.Description>
                  La actividad del chatbot está controlada
                </EmptyState.Description>
              </VStack>
            </EmptyState.Content>
          </EmptyState.Root>
        ) : (
          // En pantallas pequeñas damos una anchura mínima para que
          // aparezca el scroll horizontal y no se "corten" columnas.  ★
          <Box minW={{ base: "720px", md: "880px", lg: "100%" }}>          {/* ★ */}
            <Table.Root
              size={{ base: "sm", md: "md" }}
              w={{ base: "max-content", md: "max-content", lg: "100%" }}   // ★
              tableLayout="auto"
            >
              {/* Cabecera sticky */}
              <Table.Header position="sticky" top={0} zIndex={1} bg="white">
                <Table.Row>
                  <Table.ColumnHeader>Fecha de Creación</Table.ColumnHeader>
                  <Table.ColumnHeader>Usuario</Table.ColumnHeader>
                  <Table.ColumnHeader>Descripción</Table.ColumnHeader>
                  <Table.ColumnHeader>Estado</Table.ColumnHeader>
                  <Table.ColumnHeader>Comentarios</Table.ColumnHeader>
                  <Table.ColumnHeader>Acciones</Table.ColumnHeader>
                </Table.Row>
              </Table.Header>

              <Table.Body>
                {items.map((item: any) => (
                  <Table.Row key={item.id} opacity={isPlaceholderData ? 0.5 : 1}>
                    <Table.Cell whiteSpace="normal" wordBreak="break-word">
                      {item.created_at}
                    </Table.Cell>
                    <Table.Cell whiteSpace="normal" wordBreak="break-word">
                      {item.kind}
                    </Table.Cell>
                    <Table.Cell
                      color={!item.summary ? "gray" : "inherit"}
                      whiteSpace="normal"
                      wordBreak="break-word"
                    >
                      {item.summary || "N/A"}
                    </Table.Cell>
                    <Table.Cell
                      color={!item.status ? "gray" : "inherit"}
                      whiteSpace="normal"
                      wordBreak="break-word"
                    >
                      {item.status || "N/A"}
                    </Table.Cell>
                    <Table.Cell
                      color={!item.comments ? "gray" : "inherit"}
                      whiteSpace="normal"
                      wordBreak="break-word"
                    >
                      {item.comments || "N/A"}
                    </Table.Cell>
                    <Table.Cell>
                      <HelpRequestActionMenu item={item} />
                    </Table.Cell>
                  </Table.Row>
                ))}
              </Table.Body>
            </Table.Root>
          </Box>
        )}
      </Box>

      {/* Paginación fija al fondo visible.
         En pantallas pequeñas dejamos X-scroll en la propia fila
         de paginación para que no se oculten los indicadores.       ★ */}
      <Box
        flexShrink={0}
        position="sticky"
        bottom={0}
        bg="white"
        borderTopWidth="1px"
        py={2}
        zIndex={1}
      >
        <Box overflowX={{ base: "auto", md: "auto", lg: "visible" }} whiteSpace="nowrap"> {/* ★ */}
          <Flex justifyContent="flex-end" minW="fit-content">
            <PaginationRoot
              count={count}
              pageSize={PER_PAGE}
              onPageChange={({ page }) => setPage(page)}
            >
              <Flex>
                <PaginationPrevTrigger />
                <PaginationItems />
                <PaginationNextTrigger />
              </Flex>
            </PaginationRoot>
          </Flex>
        </Box>
      </Box>
    </Flex>
  )
}

/* -------------------------------------------------------------
   Página (layout de altura completa)
------------------------------------------------------------- */
function HelpRequest() {
  return (
    <Container maxW="full" px={{ base: 3, md: 6 }} h="100dvh">
      <Flex direction="column" gap={3} h="full" minH={0}>
        <Heading size="lg" pt={2}>
          Solicitudes de ayuda
        </Heading>

        <AddItem />
        <ItemsTable />
      </Flex>
    </Container>
  )
}

export default HelpRequest
