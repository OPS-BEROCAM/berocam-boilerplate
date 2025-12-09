// routes/$dominio/help_request.tsx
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
  Icon,
  Popover,
} from "@chakra-ui/react"
import { useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { createRoute, useNavigate, redirect } from "@tanstack/react-router"
import { z } from "zod"
import { useTranslation } from "react-i18next"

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
import { Checkbox } from "@/components/ui/checkbox"
import { DominioLayoutRoute } from "./_layout"
import { FiChevronDown, FiSearch } from "react-icons/fi"
import { RouteTemplate, isRouteAllowedForRole, mapRawRole, getHomeRouteForRole, } from "@/security/rolePermissions"
import type { UserPublic } from "@/client"

/* Paginación en querystring */
const itemsSearchSchema = z.object({
  page: z.number().catch(1),
})

/* Helpers */
const PER_PAGE = 5
function fmtDateTime(iso?: string) {
  if (!iso) return "—"
  try {
    return new Date(iso).toLocaleString()
  } catch {
    return iso
  }
}

function canalIdFromQuery(q?: string) {
  const s = (q ?? "").trim()
  return /^\d+$/.test(s) ? s : undefined
}

/* Filtros UI → firma autogenerada */
type SessionFilters = {
  sessionId?: string
  userQ?: string
  statuses?: Array<"pending" | "in_progress" | "closed">
  kinds?: Array<"user_request" | "bot_issue" | "notification">
  from?: string
  to?: string
}

function todayLocalYMD(): string {
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, "0")
  const d = String(now.getDate()).padStart(2, "0")
  return `${y}-${m}-${d}`
}

export const DominioHelpRequestsRoute = createRoute({
  path: "/help_request",
  component: HelpRequest,
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
        const qc = context.queryClient
        const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
        const role = mapRawRole(currentUser?.role_name)
        if (!isRouteAllowedForRole(role, RouteTemplate.HELP_REQUESTS)) {
          const to = getHomeRouteForRole(role)
          throw redirect({
            to,
            params: { dominio: params.dominio },
            replace: true,
          })
        }
      },
  validateSearch: (search) => itemsSearchSchema.parse(search),
})

/* Normalizadores */
const normStr = (v?: string) => {
  const s = (v ?? "").trim()
  return s.length ? s : undefined
}
const normArr = <T,>(v?: T[]) => (v && v.length ? v : undefined)

/* Query options con firma autogenerada */
function getHRQueryOptions({
  page,
  filters,
}: {
  page: number
  filters: SessionFilters
}) {
  const sessionId = normStr(filters.sessionId)
  const userQ = normStr(filters.userQ)
  const canalId = canalIdFromQuery(filters.userQ) // deducido del campo Usuario
  const statusIn = normArr(filters.statuses)
  const kindIn = normArr(filters.kinds)
  const dateFrom = normStr(filters.from)
  const dateTo = normStr(filters.to)

  return {
    queryFn: () =>
      HelpRequestsService.helpRequestsListHelpRequests(
        sessionId ?? null,
        userQ ?? null,
        canalId ?? null,
        (statusIn as Array<"pending" | "in_progress" | "closed"> | null) ?? null,
        (kindIn as Array<"user_request" | "bot_issue" | "notification"> | null) ?? null,
        false, // notClosed eliminado en la UI
        dateFrom ?? null,
        dateTo ?? null,
        "created_at",
        "desc",
        PER_PAGE,
        (page - 1) * PER_PAGE
      ),
    queryKey: [
      "helpRequests",
      {
        page,
        perPage: PER_PAGE,
        sessionId: sessionId ?? "",
        userQ: userQ ?? "",
        canalId: canalId ?? "",
        statusIn: statusIn ?? [],
        kindIn: kindIn ?? [],
        dateFrom: dateFrom ?? "",
        dateTo: dateTo ?? "",
        orderBy: "created_at",
        orderDir: "desc",
      },
    ],
    placeholderData: (prev: any) => prev,
    keepPreviousData: true,
  }
}

/* IDs de opciones (descripciones vienen del i18n) */
const STATUS_IDS = ["pending", "in_progress", "closed"] as const
const KIND_IDS = ["user_request", "bot_issue", "notification"] as const

/* Multi-select buscable y compacto */
function MultiSelectFilter({
  label,
  placeholder,
  searchPlaceholder,
  noResultsLabel,
  clearLabel,
  doneLabel,
  options,
  value,
  onChange,
  minW = "180px",
}: {
  label: string
  placeholder?: string
  searchPlaceholder?: string
  noResultsLabel?: string
  clearLabel?: string
  doneLabel?: string
  options: { id: string; descripcion: string }[]
  value: string[]
  onChange: (vals: string[]) => void
  minW?: string | number
}) {
  const [query, setQuery] = useState("")

  const filtered = options.filter((o) =>
    o.descripcion.toLowerCase().includes(query.toLowerCase())
  )

  const toggle = (id: string, next?: boolean) => {
    const has = value.includes(id)
    const shouldAdd = next !== undefined ? next : !has
    onChange(shouldAdd ? [...value, id] : value.filter((v) => v !== id))
  }

  const toBool = (next: unknown): boolean => {
    if (typeof next === "boolean") return next
    if (typeof next === "string") return next === "true"
    if (next && typeof next === "object" && "checked" in (next as any)) {
      return !!(next as any).checked
    }
    if (next === "indeterminate") return false
    return next === true
  }

  const firstLabel =
    value.length > 0
      ? options.find((o) => o.id === value[0])?.descripcion ?? value[0]
      : undefined
  const extra = Math.max(0, value.length - 1)

  return (
    <Box minW={minW} whiteSpace="normal">
      <Text mb={1} color="gray.600" fontSize="sm">
        {label}
      </Text>

      <Popover.Root>
        <Popover.Trigger>
          <Button variant="outline" size="sm" w="full">
            <HStack w="full" justify="space-between">
              <HStack
                gap={1.5}
                flexWrap="nowrap"
                maxW="calc(100% - 18px)"
                css={{ overflow: "hidden" }}
              >
                {value.length === 0 ? (
                  <Text
                    color="gray.500"
                    css={{
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                      display: "block",
                    }}
                  >
                    {placeholder ?? "Selecciona..."}
                  </Text>
                ) : (
                  <Text
                    css={{
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                      display: "block",
                    }}
                    fontSize="sm"
                  >
                    {extra > 0 ? `${firstLabel} +${extra}` : firstLabel}
                  </Text>
                )}
              </HStack>
              <Icon as={FiChevronDown} />
            </HStack>
          </Button>
        </Popover.Trigger>

        <Popover.Positioner>
          <Popover.Content w={{ base: "xs", sm: "sm", md: "md" }}>
            <Popover.Body>
              <HStack mb={2}>
                <Icon as={FiSearch} />
                <Input
                  size="sm"
                  placeholder={searchPlaceholder}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </HStack>

              <Box maxH="240px" overflowY="auto" pr={1}>
                {filtered.length === 0 ? (
                  <Text color="gray.500" fontSize="sm">
                    {noResultsLabel}
                  </Text>
                ) : (
                  filtered.map((opt) => (
                    <HStack key={opt.id} py={1}>
                      <Checkbox
                        checked={value.includes(opt.id)}
                        onCheckedChange={(next) => toggle(opt.id, toBool(next))}
                      >
                        {opt.descripcion}
                      </Checkbox>
                    </HStack>
                  ))
                )}
              </Box>

              <HStack mt={3} justify="space-between">
                <Button size="xs" variant="ghost" onClick={() => onChange([])}>
                  {clearLabel}
                </Button>
                <Popover.CloseTrigger asChild>
                  <Button size="xs" variant="subtle">
                    {doneLabel}
                  </Button>
                </Popover.CloseTrigger>
              </HStack>
            </Popover.Body>
          </Popover.Content>
        </Popover.Positioner>
      </Popover.Root>
    </Box>
  )
}

/* Barra de filtros: Desktop (lg+) una línea, Móvil/Tablet grid */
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
  const { t } = useTranslation("$dominio")

  const statusOptions = STATUS_IDS.map((id) => ({
    id,
    descripcion: t(`helpRequests.status.${id}`),
  }))
  const kindOptions = KIND_IDS.map((id) => ({
    id,
    descripcion: t(`helpRequests.kind.${id}`),
  }))

  const multiSelectCommon = {
    searchPlaceholder: t("helpRequests.filters.multiSelect.searchPlaceholder"),
    noResultsLabel: t("helpRequests.filters.multiSelect.noResults"),
    clearLabel: t("helpRequests.filters.multiSelect.clear"),
    doneLabel: t("helpRequests.filters.multiSelect.done"),
  }

  return (
    <Collapsible.Root open={isOpen}>
      <Collapsible.Content>
        {/* Desktop (lg+): una línea compacta */}
        <Box
          display={{ base: "none", lg: "block" }}
          py={3}
          overflowX="auto"
          css={{ "&::-webkit-scrollbar": { height: "6px" } }}
        >
          <HStack align="end" gap={2} whiteSpace="nowrap" w="max-content">
            <Box minW="300px" whiteSpace="normal">
              <Text mb={1} color="gray.600" fontSize="sm">
                {t("helpRequests.filters.user.label")}
              </Text>
              <Input
                placeholder={t("helpRequests.filters.user.placeholder")}
                value={v.userQ ?? ""}
                onChange={(e) =>
                  onChange({ ...v, userQ: (e.target as HTMLInputElement).value })
                }
                size="sm"
                borderColor="gray.300"
              />
            </Box>

            <MultiSelectFilter
              label={t("helpRequests.filters.status.label")}
              placeholder={t("helpRequests.filters.status.placeholder")}
              options={statusOptions}
              value={v.statuses ?? []}
              onChange={(vals) => onChange({ ...v, statuses: vals as any })}
              minW="180px"
              {...multiSelectCommon}
            />

            <MultiSelectFilter
              label={t("helpRequests.filters.kind.label")}
              placeholder={t("helpRequests.filters.kind.placeholder")}
              options={kindOptions}
              value={v.kinds ?? []}
              onChange={(vals) => onChange({ ...v, kinds: vals as any })}
              minW="180px"
              {...multiSelectCommon}
            />

            <Box minW="140px" whiteSpace="normal">
              <Text mb={1} color="gray.600" fontSize="sm">
                {t("helpRequests.filters.from")}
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

            <Box minW="140px" whiteSpace="normal">
              <Text mb={1} color="gray.600" fontSize="sm">
                {t("helpRequests.filters.to")}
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

            <HStack gap={2} align="center" justify="flex-end">
              <Button size="sm" variant="solid" onClick={onSubmit}>
                {t("helpRequests.filters.actions.search")}
              </Button>
              <Button size="sm" variant="ghost" onClick={onReset}>
                {t("helpRequests.filters.actions.reset")}
              </Button>
            </HStack>
          </HStack>
        </Box>

        {/* Móvil/Tablet (base–md): grid sin scroll horizontal */}
        <Box display={{ base: "block", lg: "none" }} py={3}>
          <Box
            display="grid"
            gridTemplateColumns={{ base: "1fr", sm: "1fr 1fr" }}
            gap={3}
            alignItems="end"
          >
            <Box>
              <Text mb={1} color="gray.600" fontSize="sm">
                {t("helpRequests.filters.user.label")}
              </Text>
              <Input
                placeholder={t("helpRequests.filters.user.placeholder")}
                value={v.userQ ?? ""}
                onChange={(e) =>
                  onChange({ ...v, userQ: (e.target as HTMLInputElement).value })
                }
                size="sm"
                borderColor="gray.300"
              />
            </Box>

            <MultiSelectFilter
              label={t("helpRequests.filters.status.label")}
              placeholder={t("helpRequests.filters.status.placeholder")}
              options={statusOptions}
              value={v.statuses ?? []}
              onChange={(vals) => onChange({ ...v, statuses: vals as any })}
              minW="unset"
              {...multiSelectCommon}
            />

            <MultiSelectFilter
              label={t("helpRequests.filters.kind.label")}
              placeholder={t("helpRequests.filters.kind.placeholder")}
              options={kindOptions}
              value={v.kinds ?? []}
              onChange={(vals) => onChange({ ...v, kinds: vals as any })}
              minW="unset"
              {...multiSelectCommon}
            />

            <Box>
              <Text mb={1} color="gray.600" fontSize="sm">
                {t("helpRequests.filters.from")}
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

            <Box>
              <Text mb={1} color="gray.600" fontSize="sm">
                {t("helpRequests.filters.to")}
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

            <HStack gap={3} align="center" justify="flex-start">
              <Button size="sm" variant="solid" onClick={onSubmit}>
                {t("helpRequests.filters.actions.search")}
              </Button>
              <Button size="sm" variant="ghost" onClick={onReset}>
                {t("helpRequests.filters.actions.reset")}
              </Button>
            </HStack>
          </Box>

          <Box w="full" borderTopWidth="1px" borderColor="gray.200" mt={3} />
        </Box>
      </Collapsible.Content>
    </Collapsible.Root>
  )
}

/* Tabla + paginación */
function ItemsTable() {
  const HOY = useMemo(() => todayLocalYMD(), [])
  const { t } = useTranslation("$dominio")

  const [fDraft, setFDraft] = useState<SessionFilters>({
    userQ: "",
    statuses: [],
    kinds: [],
    from: HOY,
    to: HOY,
  })
  const [fApplied, setFApplied] = useState<SessionFilters>({
    userQ: "",
    statuses: [],
    kinds: [],
    from: HOY,
    to: HOY,
  })

  const [filtersOpen, setFiltersOpen] = useState(true)
  const applyFilters = () => setFApplied(fDraft)
  const resetFilters = () => {
    const base: SessionFilters = {
      userQ: "",
      statuses: [],
      kinds: [],
      from: HOY,
      to: HOY,
    }
    setFDraft(base)
    setFApplied(base)
  }

  const navigate = useNavigate({ from: DominioHelpRequestsRoute.fullPath })
  const { page } = DominioHelpRequestsRoute.useSearch() as ItemsSearch
  type ItemsSearch = z.infer<typeof itemsSearchSchema>
  const setPage = (nextPage: number) =>
    navigate({ 
      search: {page: nextPage } as ItemsSearch
     })

  const { data, isLoading, isPlaceholderData } = useQuery(
    getHRQueryOptions({ page, filters: fApplied })
  )

  const items = data?.data ?? []
  const count = data?.count ?? 0

  const tKind = (k?: string | null) =>
    k ? t(`helpRequests.kind.${k}`, k) : t("helpRequests.common.na")
  const tStatus = (s?: string | null) =>
    s ? t(`helpRequests.status.${s}`, s) : t("helpRequests.common.na")

  if (isLoading) return <PendingItems />

  return (
    <Flex direction="column" gap={2} h="full">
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
          {filtersOpen
            ? `▼ ${t("helpRequests.filters.toggle.hide")}`
            : `► ${t("helpRequests.filters.toggle.show")}`}
        </Button>
      </HStack>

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

      <Box
        flex="1 1 0"
        minH={0}
        overflowY="auto"
        overflowX={{ base: "auto", md: "auto", lg: "hidden" }}
        borderWidth="1px"
        borderRadius="md"
      >
        {items.length === 0 ? (
          <EmptyState.Root>
            <EmptyState.Content>
              <VStack textAlign="center">
                <EmptyState.Title>
                  {t("helpRequests.table.empty.title")}
                </EmptyState.Title>
                <EmptyState.Description>
                  {t("helpRequests.table.empty.description")}
                </EmptyState.Description>
              </VStack>
            </EmptyState.Content>
          </EmptyState.Root>
        ) : (
          <Box minW={{ base: "720px", md: "880px", lg: "100%" }}>
            <Table.Root
              size={{ base: "sm", md: "md" }}
              w={{ base: "max-content", md: "max-content", lg: "100%" }}
              tableLayout="auto"
            >
              <Table.Header position="sticky" top={0} zIndex={1} bg="white">
                <Table.Row>
                  <Table.ColumnHeader>
                    {t("helpRequests.table.columns.createdAt")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader>
                    {t("helpRequests.table.columns.kind")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader>
                    {t("helpRequests.table.columns.description")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader>
                    {t("helpRequests.table.columns.status")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader>
                    {t("helpRequests.table.columns.comments")}
                  </Table.ColumnHeader>
                  <Table.ColumnHeader>
                    {t("helpRequests.table.columns.actions")}
                  </Table.ColumnHeader>
                </Table.Row>
              </Table.Header>

              <Table.Body>
                {items.map((item: any) => (
                  <Table.Row key={item.id} opacity={isPlaceholderData ? 0.5 : 1}>
                    <Table.Cell whiteSpace="normal" wordBreak="break-word">
                      {fmtDateTime(item.created_at)}
                    </Table.Cell>
                    <Table.Cell whiteSpace="normal" wordBreak="break-word">
                      {tKind(item.kind)}
                    </Table.Cell>
                    <Table.Cell
                      color={!item.summary ? "gray" : "inherit"}
                      whiteSpace="normal"
                      wordBreak="break-word"
                    >
                      {item.summary || t("helpRequests.common.na")}
                    </Table.Cell>
                    <Table.Cell
                      color={!item.status ? "gray" : "inherit"}
                      whiteSpace="normal"
                      wordBreak="break-word"
                    >
                      {tStatus(item.status)}
                    </Table.Cell>
                    <Table.Cell
                      color={!item.comments ? "gray" : "inherit"}
                      whiteSpace="normal"
                      wordBreak="break-word"
                    >
                      {item.comments || t("helpRequests.common.na")}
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

      <Box
        flexShrink={0}
        position="sticky"
        bottom={0}
        bg="white"
        borderTopWidth="1px"
        py={2}
        zIndex={1}
      >
        <Box overflowX={{ base: "auto", md: "auto", lg: "visible" }} whiteSpace="nowrap">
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

/* Página */
function HelpRequest() {
  const { t } = useTranslation("$dominio")
  return (
    <Container maxW="full" px={{ base: 3, md: 6 }} h="100dvh">
      <Flex direction="column" gap={3} h="full" minH={0}>
        <Heading size="lg" pt={2}>
          {t("helpRequests.title")}
        </Heading>

        <AddItem />
        <ItemsTable />
      </Flex>
    </Container>
  )
}

export default HelpRequest
