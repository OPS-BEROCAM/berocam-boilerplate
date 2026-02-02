// src/routes/$dominio/chat/monitor.tsx
import { useEffect, useMemo, useRef, useState } from "react"
import ReactMarkdown, { type Components } from "react-markdown"
import {
  Box,
  Button,
  Flex,
  HStack,
  Heading,
  Input,
  Spinner,
  Text,
  VStack,
  Badge,
  chakra,
  IconButton,
  Icon,
  Link,
  List,
} from "@chakra-ui/react"
import { createRoute, redirect } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import { FiRefreshCw, FiSearch, FiChevronLeft, FiChevronRight, FiEye, FiEyeOff } from "react-icons/fi"
import { DominioLayoutRoute } from "../_layout"
import { OpenAPI, type UserPublic } from "@/client"
import { obtenerDominio } from "../../../utils"
import { useTranslation } from "react-i18next"
import { RouteTemplate, isRouteAllowedForRole, mapRawRole, getHomeRouteForRole, } from "@/security/rolePermissions"


/* ---------- helpers base ---------- */
const HtmlSelect = chakra("select")
const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"

function makeAbsoluteUrl(path: string): string {
  const base = import.meta.env.VITE_API_URL || ""
  return `${base}/api/v1/${obtenerDominio()}${path}`
}

async function fetchJson(url: string, init: RequestInit = {}) {
  const token =
    typeof OpenAPI.TOKEN === "function"
      ? await OpenAPI.TOKEN({ method: "GET", url })
      : (OpenAPI as any)?.TOKEN

  const headers = new Headers(init.headers || {})
  headers.set("Accept", "application/json")
  if (token) headers.set("Authorization", `Bearer ${token}`)
  if (!headers.has("Content-Type") && init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json")
  }

  const res = await fetch(url, { ...init, headers, credentials: cred as RequestCredentials })
  if (!res.ok) {
    const text = await res.text().catch(() => "")
    throw new Error(text || `HTTP ${res.status}`)
  }
  return res.json()
}

/* ---------- util fecha ---------- */
function fmtDateOrFallback(s?: string | null, fallback = "—") {
  if (!s) return fallback
  const d = new Date(s)
  return isNaN(d.getTime())
    ? fallback
    : `${d.toLocaleDateString()} ${d.toLocaleTimeString()}`
}

// YYYY-MM-DD en zona local del usuario/cuenta
function todayLocalYMD(): string {
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, "0")
  const d = String(now.getDate()).padStart(2, "0")
  return `${y}-${m}-${d}`
}

/* ---------- viewport flags (incluye tablet vertical) ---------- */
function useViewportFlags() {
  const [state, setState] = useState(() => {
    const w = (globalThis as any).visualViewport?.width ?? window.innerWidth
    const h = (globalThis as any).visualViewport?.height ?? window.innerHeight
    // Compacto si es estrecho o bajo: cubre móvil + tablet en vertical
    const isMobileLike = w < 960 || h < 700
    return { w, h, isMobileLike }
  })
  useEffect(() => {
    const update = () => {
      const w = window.visualViewport?.width ?? window.innerWidth
      const h = window.visualViewport?.height ?? window.innerHeight
      // fija var CSS con altura visual (soluciona 100vh en iOS/Android)
      document.documentElement.style.setProperty(
        "--vhfix",
        `${window.visualViewport?.height ?? window.innerHeight}px`,
      )
      const isMobileLike = w < 960 || h < 700
      setState({ w, h, isMobileLike })
    }
    update()
    window.addEventListener("resize", update)
    window.visualViewport?.addEventListener("resize", update)
    return () => {
      window.removeEventListener("resize", update)
      window.visualViewport?.removeEventListener?.("resize", update as any)
    }
  }, [])
  return state
}

/* ---------- tipos ---------- */
type SessionFilters = {
  userQ?: string
  canal?: string | "all"
  from?: string // YYYY-MM-DD (local)
  to?: string   // YYYY-MM-DD (local)
}

type UnifiedItem = {
  sesionId: string
  userId: string
  userLabel: string
  canal?: string | null
  dateIso?: string | null
}

type Mensaje = {
  id: string
  sesion_id: string
  autor: "usuario" | "bot" | "sistema" | "operador"
  contenido: string
  creado_en: string
}

function normalizeMarkdownForDisplay(text: string): string {
  if (!text) return ""
  let out = text
  out = out.replace(/\\\[(.*?)\\\]/gs, (_m, inner) => `\n${inner}\n`)
  out = out.replace(/\\\((.*?)\\\)/gs, (_m, inner) => inner)
  out = out.replace(/\\text\{([^}]*)\}/g, "$1")
  out = out.replace(/\\times/g, "x")
  out = out.replace(/\\cdot/g, "x")
  out = out.replace(/\\max/g, "max")
  out = out.replace(/\\min/g, "min")
  out = out.replace(/\\,/g, " ")
  return out
}

/* ---------- data hooks ---------- */
function useSesionesUnificadas(filters: SessionFilters, skip = 0, limit = 30) {
  return useQuery({
    queryKey: ["sesiones-unificadas", filters, skip, limit],
    queryFn: async () => {
      const params = new URLSearchParams()
      if (filters.userQ) params.set("user_q", filters.userQ)
      if (filters.canal && filters.canal !== "all") params.set("canal", filters.canal)
      if (filters.from) params.set("from", filters.from)
      if (filters.to) params.set("to", filters.to)
      params.set("skip", String(skip))
      params.set("limit", String(limit))

      const url = `${makeAbsoluteUrl("/chat/sesiones/unificadas")}?${params.toString()}`
      const json: any = await fetchJson(url)

      const arr: any[] =
        Array.isArray(json?.items) ? json.items :
          Array.isArray(json?.data) ? json.data :
            Array.isArray(json) ? json : []

      const items: UnifiedItem[] = arr
        .map((r: any) => ({
          sesionId: r.sesion_id ?? r.sesionId ?? r.id ?? "",
          userId: r.user_id ?? r.userId ?? "",
          userLabel: r.user_full_name ?? r.userLabel ?? r.canal_id ?? r.user_id ?? "",
          canal: r.canal ?? null,
          dateIso:
            r.last_activity_iso ??
            r.created_at_iso ??
            r.dateIso ??
            r.created_at ??
            null,
        }))
        .filter((r: UnifiedItem) => r.sesionId)

      const count: number =
        typeof json?.count === "number"
          ? json.count
          : typeof json?.total === "number"
            ? json.total
            : items.length

      const q = (filters.userQ || "").trim().toLowerCase()
      const filtered = items.filter((it) => {
        const text = `${it.userLabel} ${it.canal ?? ""} ${it.sesionId} ${it.userId}`.toLowerCase()
        const qOk = !q || text.includes(q)
        const fromMs = filters.from ? new Date(filters.from + "T00:00:00").getTime() : undefined
        const toMs = filters.to ? new Date(filters.to + "T23:59:59").getTime() : undefined
        const ts = it.dateIso ? new Date(it.dateIso).getTime() : undefined
        const rangeOk =
          ts === undefined ||
          ((fromMs === undefined || ts >= fromMs) && (toMs === undefined || ts <= toMs))
        const canalOk =
          !filters.canal ||
          filters.canal === "all" ||
          (it.canal ?? "").toLowerCase() === String(filters.canal).toLowerCase()
        return qOk && rangeOk && canalOk
      })

      filtered.sort((a, b) => {
        const ta = a.dateIso ? new Date(a.dateIso).getTime() : 0
        const tb = b.dateIso ? new Date(b.dateIso).getTime() : 0
        return tb - ta
      })

      return { items: filtered, count }
    },
    placeholderData: (prev) => prev,
    staleTime: 20_000,
    gcTime: 5 * 60 * 1000,
    refetchOnWindowFocus: false,
  })
}

function useMensajesSesion(sesionId?: string, refetchInterval?: number) {
  return useQuery({
    queryKey: ["chat-mensajes", sesionId],
    enabled: !!sesionId,
    queryFn: async () => {
      const url = makeAbsoluteUrl(`/chat/sesiones/${sesionId}/mensajes`)
      const json: any = await fetchJson(url)
      const arr: any[] =
        Array.isArray(json) ? json :
          Array.isArray(json?.data) ? json.data :
            []
      const mapped: Mensaje[] = arr.map((m: any) => {
        const autor: Mensaje["autor"] =
          m.is_user === true
            ? "usuario"
            : m.role === "assistant" || m.role === "bot"
              ? "bot"
              : m.role === "system" || m.role === "sistema"
                ? "sistema"
                : "operador"
        return {
          id: String(m.id),
          sesion_id: m.session_id ?? m.sesion_id ?? "",
          contenido: m.content ?? m.contenido ?? "",
          creado_en: m.created_at ?? m.creado_en ?? new Date().toISOString(),
          autor,
        }
      })
      return mapped
    },
    staleTime: 0,
    refetchInterval,
    refetchOnWindowFocus: false,
  })
}

/* ---------- subcomponentes ---------- */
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
  const { t } = useTranslation("$dominio")
  if (!isOpen) return null
  const v = value || {}

  return (
    <Box
      display="grid"
      gridTemplateColumns={{ base: "1fr", md: "2fr 1fr 1fr 1fr auto" }}
      gap={3}
      alignItems="end"
    >
      {/* Búsqueda */}
      <Box>
        <Text mb={1} color="gray.600" fontSize="sm">
          {t("chatMonitor.filters.user.label")}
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
            placeholder={t("chatMonitor.filters.user.placeholder")}
            value={v.userQ ?? ""}
            onChange={(e) =>
              onChange({ ...v, userQ: (e.target as HTMLInputElement).value })
            }
            size="sm"
            borderColor="gray.300"
          />
        </Box>
      </Box>

      {/* Canal */}
      <Box>
        <Text mb={1} color="gray.600" fontSize="sm">
          {t("chatMonitor.filters.channel.label")}
        </Text>
        <HtmlSelect
          value={v.canal ?? "all"}
          onChange={(e) =>
            onChange({ ...v, canal: (e.target as HTMLSelectElement).value as any })
          }
          p={2}
          borderWidth="1px"
          borderRadius="md"
          borderColor="gray.300"
          width="100%"
        >
          <option value="all">{t("chatMonitor.filters.channel.all")}</option>
          <option value="whatsapp">
            {t("chatMonitor.filters.channel.options.whatsapp")}
          </option>
          <option value="web">
            {t("chatMonitor.filters.channel.options.web")}
          </option>
          <option value="voz">
            {t("chatMonitor.filters.channel.options.voz")}
          </option>
          <option value="email">
            {t("chatMonitor.filters.channel.options.email")}
          </option>
        </HtmlSelect>
      </Box>

      {/* Desde */}
      <Box>
        <Text mb={1} color="gray.600" fontSize="sm">
          {t("chatMonitor.filters.fromDate")}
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
          {t("chatMonitor.filters.toDate")}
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
      <HStack gap={2}>
        <Button size="sm" variant="solid" onClick={onSubmit}>
          {t("chatMonitor.filters.actions.search")}
        </Button>
        <Button size="sm" variant="ghost" onClick={onReset}>
          {t("chatMonitor.filters.actions.reset")}
        </Button>
      </HStack>
    </Box>
  )
}

function UnifiedList({
  items,
  loading,
  error,
  selectedId,
  onSelect,
  height,
}: {
  items: UnifiedItem[]
  loading: boolean
  error?: Error | null
  selectedId?: string
  onSelect: (it: UnifiedItem) => void
  height: string | number
}) {
  const { t } = useTranslation("$dominio")

  return (
    <Box
      borderWidth="1px"
      borderRadius="md"
      bg="white"
      borderColor="gray.200"
      h={height}
      overflowY="auto"
      minH={0}
    >
      {loading ? (
        <Flex align="center" justify="center" py={6} gap={2}>
          <Spinner size="sm" />{" "}
          <Text>{t("chatMonitor.list.loading")}</Text>
        </Flex>
      ) : error ? (
        <Text color="red.500" px={3} py={2}>
          {t("chatMonitor.list.error", {
            message: String(error.message || error),
          })}
        </Text>
      ) : items.length === 0 ? (
        <Text color="gray.500" px={3} py={2}>
          {t("chatMonitor.list.empty")}
        </Text>
      ) : (
        <VStack align="stretch" gap={0}>
          {items.map((it) => {
            const isActive = selectedId === it.sesionId
            return (
              <Box
                key={`${it.userId}-${it.sesionId}`}
                px={3}
                py={2}
                borderTopWidth="1px"
                borderColor="gray.200"
                bg={isActive ? "gray.100" : "transparent"}
                _hover={{ bg: "gray.50", cursor: "pointer" }}
                onClick={() => onSelect(it)}
              >
                <Text
                  fontWeight="medium"
                  overflow="hidden"
                  textOverflow="ellipsis"
                  whiteSpace="nowrap"
                >
                  {it.userLabel || t("chatMonitor.common.unknownUser")}
                </Text>
                <HStack gap={2} mt={1} wrap="wrap">
                  <Text fontSize="xs" color="gray.500">
                    {fmtDateOrFallback(it.dateIso, t("chatMonitor.common.noDate"))}
                  </Text>
                  {it.canal && (
                    <Badge colorScheme="gray">
                      {t(
                        `chatMonitor.filters.channel.options.${String(
                          it.canal,
                        ).toLowerCase()}`,
                      )}
                    </Badge>
                  )}
                  <Text fontSize="xs" color="gray.500">
                    ·
                  </Text>
                  <Text fontSize="xs" color="gray.500">
                    {t("chatMonitor.list.sessionLabel", {
                      id: it.sesionId.slice(0, 8),
                    })}
                  </Text>
                </HStack>
              </Box>
            )
          })}
        </VStack>
      )}
    </Box>
  )
}

function ChatViewer({ sesionId, autoRefreshMs }: { sesionId?: string; autoRefreshMs?: number }) {
  const { t } = useTranslation("$dominio")
  const { data, isLoading, isError, error, refetch } = useMensajesSesion(
    sesionId,
    autoRefreshMs,
  )
  const mensajes: Mensaje[] = (data as any) || []
  const scrollRef = useRef<HTMLDivElement | null>(null)
  const md: Components = useMemo(
    () => ({
      h1: (p) => <Heading as="h1" size="md" mb={2} {...p} />,
      h2: (p) => <Heading as="h2" size="sm" mb={2} {...p} />,
      h3: (p) => <Heading as="h3" size="xs" mb={2} {...p} />,
      p: (p) => <chakra.p fontSize="sm" mb={2} {...p} />,
      strong: (p) => <strong {...p} />,
      em: (p) => <em {...p} />,
      a: ({ href, ...p }) => (
        <Link href={href} target="_blank" rel="noopener noreferrer" {...p} />
      ),
      pre: (p) => (
        <chakra.pre
          fontSize="sm"
          p={2}
          my={2}
          borderRadius="md"
          bg="gray.50"
          overflowX="auto"
          {...p}
        />
      ),
      code: (p) => (
        <code
          style={{
            background: "#f5f5f5",
            padding: "2px 4px",
            borderRadius: "4px",
            fontSize: "0.85em",
          }}
          {...p}
        />
      ),
      blockquote: (p) => (
        <chakra.blockquote
          borderLeft="4px solid"
          borderColor="gray.300"
          pl={3}
          ml={0}
          color="gray.600"
          fontStyle="italic"
          my={2}
          {...p}
        />
      ),
      ul: (p) => <List.Root ps="4" mb={2} {...p} />,
      ol: (p) => <List.Root as="ol" ps="4" mb={2} {...p} />,
      li: (p) => <List.Item fontSize="sm" {...p} />,
      img: ({ src, alt }) => (
        <chakra.img
          src={src}
          alt={alt}
          maxW="100%"
          height="auto"
          my={2}
          borderRadius="md"
        />
      ),
    }),
    [],
  )

  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [mensajes?.length])

  if (!sesionId)
    return (
      <Text color="gray.500">
        {t("chatMonitor.chat.noSessionSelected")}
      </Text>
    )
  if (isLoading)
    return (
      <Flex justify="center" py={8}>
        <Spinner />
      </Flex>
    )
  if (isError)
    return (
      <Text color="red.500">
        {t("chatMonitor.chat.error", {
          message: String((error as any)?.message || error),
        })}
      </Text>
    )

  return (
    <Flex direction="column" gap={2} h="100%" minH={0}>
      <HStack justify="space-between">
        <Text fontSize="sm" color="gray.600">
          {t("chatMonitor.chat.messageCount", {
            count: mensajes?.length ?? 0,
          })}
        </Text>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => {
            void refetch()
          }}
        >
          <HStack gap={2}>
            <Icon as={FiRefreshCw} />
            <span>{t("chatMonitor.chat.refresh")}</span>
          </HStack>
        </Button>
      </HStack>

      <Box
        ref={scrollRef}
        flex="1 1 0"
        minH={0}
        borderWidth="1px"
        borderRadius="lg"
        bg="white"
        borderColor="gray.200"
        p={3}
        overflowY="auto"
      >
        <VStack align="stretch" gap={3}>
          {mensajes.map((m) => (
            <Flex
              key={m.id}
              justify={m.autor === "usuario" ? "flex-start" : "flex-end"}
            >
              <Box
                maxW="75%"
                bg={m.autor === "usuario" ? "gray.100" : "blue.50"}
                borderWidth="1px"
                borderColor="gray.200"
                px={3}
                py={2}
                borderRadius="lg"
              >
                <HStack justify="space-between" mb={1}>
                  <Badge
                    colorScheme={
                      m.autor === "usuario"
                        ? "gray"
                        : m.autor === "bot"
                          ? "blue"
                          : m.autor === "sistema"
                            ? "yellow"
                            : "purple"
                    }
                  >
                    {t(`chatMonitor.badges.author.${m.autor}`)}
                  </Badge>
                  <Text fontSize="xs" color="gray.600">
                    {fmtDateOrFallback(m.creado_en, t("chatMonitor.common.noDate"))}
                  </Text>
                </HStack>
                <ReactMarkdown components={md}>
                  {normalizeMarkdownForDisplay(m.contenido)}
                </ReactMarkdown>
              </Box>
            </Flex>
          ))}
        </VStack>
      </Box>

      <Text fontSize="xs" color="gray.600">
        {t("chatMonitor.chat.footer")}
      </Text>
    </Flex>
  )
}

/* ---------- pestañas custom (sin Chakra Tabs) ---------- */
function TabStrip({
  active,
  onChange,
  rightAddon,
}: {
  active: 0 | 1
  onChange: (i: 0 | 1) => void
  rightAddon?: React.ReactNode
}) {
  const { t } = useTranslation("$dominio")

  return (
    <HStack
      borderBottomWidth="1px"
      borderColor="gray.200"
      justify="space-between"
      px={1}
      mb={2}
    >
      <HStack>
        {([0, 1] as const).map((i) => {
          const isActive = active === i
          const label =
            i === 0
              ? t("chatMonitor.tabs.sessions")
              : t("chatMonitor.tabs.messages")
          return (
            <Button
              key={label}
              onClick={() => onChange(i as 0 | 1)}
              variant="ghost"
              size="sm"
              borderBottomWidth={isActive ? "2px" : "0"}
              borderColor={isActive ? "blue.500" : "transparent"}
              borderRadius="0"
            >
              {label}
            </Button>
          )
        })}
      </HStack>
      {rightAddon}
    </HStack>
  )
}

/* ---------- página y ruta ---------- */
function ChatMonitorPage() {
  const { isMobileLike } = useViewportFlags()
  const { t } = useTranslation("$dominio")

  // inicializar HOY (zona local de usuario)
  const HOY = todayLocalYMD()

  // filtros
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

  // datos
  const PAGE_SIZE = 30
  const [page, setPage] = useState(0)
  const { data, isLoading, isError, error, isFetching } = useSesionesUnificadas(
    fApplied,
    page * PAGE_SIZE,
    PAGE_SIZE,
  )
  const items: UnifiedItem[] = (data as any)?.items ?? []
  const count: number = (data as any)?.count ?? 0
  const totalPages = Math.max(1, Math.ceil(count / PAGE_SIZE))

  // selección
  const [sesionSel, setSesionSel] = useState<string | undefined>(undefined)
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [collapsed, setCollapsed] = useState(false) // sidebar desktop
  const sidebarWidthOpen = 380
  const sidebarWidth = collapsed ? 0 : sidebarWidthOpen

  // pestaña activa en compacto (0=Sesiones, 1=Mensajes)
  const [activeTab, setActiveTab] = useState<0 | 1>(0)

  useEffect(() => {
    setSesionSel(undefined)
  }, [fApplied.userQ])

  return (
    <Flex
      direction="column"
      h="calc(var(--vhfix, 1dvh) * 100)"
      overflow="hidden"
      px={4}
      pb={4}
      gap={3}
    >
      {/* Header */}
      <HStack justify="space-between" flex="0 0 auto">
        <Heading size="md">
          {t("chatMonitor.title")}
        </Heading>
        <Button
          size="sm"
          variant="ghost"
          onClick={() => setFiltersOpen((v) => !v)}
        >
          <Icon as={filtersOpen ? FiEyeOff : FiEye} />
          <span>
            {filtersOpen
              ? t("chatMonitor.filters.toggle.hide")
              : t("chatMonitor.filters.toggle.show")}
          </span>
        </Button>
      </HStack>

      {/* Filtros */}
      <Box flex="0 0 auto">
        <FilterBar
          value={fDraft}
          onChange={setFDraft}
          onSubmit={() => {
            setPage(0)
            applyFilters()
          }}
          onReset={() => {
            setPage(0)
            resetFilters()
          }}
          isOpen={filtersOpen}
        />
      </Box>

      {/* ===== Desktop/Tablet ancho (split) ===== */}
      {!isMobileLike && (
        <Flex gap={3} align="stretch" flex="1 1 0" minH={0}>
          {/* lista */}
          <Box
            overflow="hidden"
            flex="0 0 auto"
            w={`${sidebarWidth}px`}
            transition="width 0.2s ease"
            borderRightWidth={collapsed ? "0" : "1px"}
            borderColor="gray.200"
            pr={collapsed ? 0 : 2}
            minH={0}
          >
            {!collapsed ? (
              <Flex direction="column" h="100%" minH={0} gap={2}>
                <HStack justify="space-between" flex="0 0 auto">
                  <Text fontSize="sm" color="gray.600">
                    {t("chatMonitor.list.resultsCount", { count })}{" "}
                    {isFetching && <Spinner size="xs" ml={2} />}
                  </Text>
                  <HStack gap={2}>
                    <Button
                      size="xs"
                      variant="ghost"
                      onClick={() => setPage((p) => Math.max(0, p - 1))}
                      disabled={page === 0 || isFetching}
                    >
                      {t("chatMonitor.list.pagination.prev")}
                    </Button>
                    <Text fontSize="xs">
                      {page + 1} / {totalPages}
                    </Text>
                    <Button
                      size="xs"
                      variant="ghost"
                      onClick={() =>
                        setPage((p) => Math.min(totalPages - 1, p + 1))
                      }
                      disabled={page >= totalPages - 1 || isFetching}
                    >
                      {t("chatMonitor.list.pagination.next")}
                    </Button>
                  </HStack>
                </HStack>

                <UnifiedList
                  items={items}
                  loading={isLoading}
                  error={isError ? (error as Error) : null}
                  selectedId={sesionSel}
                  onSelect={(it) => setSesionSel(it.sesionId)}
                  height="100%"
                />
              </Flex>
            ) : null}
          </Box>

          {/* chat */}
          <Box flex="1 1 0" minH={0} overflow="hidden" position="relative">
            <IconButton
              aria-label={
                collapsed
                  ? t("chatMonitor.list.pagination.prev") // no perfecto, pero aria no está traducida en JSON; opcional
                  : t("chatMonitor.list.pagination.next")
              }
              size="xs"
              variant="ghost"
              position="absolute"
              top="8px"
              left="-10px"
              zIndex={2}
              onClick={() => setCollapsed((v) => !v)}
            >
              <Icon as={collapsed ? FiChevronRight : FiChevronLeft} />
            </IconButton>

            <Flex direction="column" h="100%" minH={0} gap={3}>
              <HStack gap={3} flex="0 0 auto">
                <input
                  type="checkbox"
                  checked={autoRefresh}
                  onChange={(e) => setAutoRefresh(e.currentTarget.checked)}
                  style={{ width: 16, height: 16 }}
                />
                <Text>
                  {autoRefresh
                    ? t("chatMonitor.chat.autoRefresh")
                    : t("chatMonitor.chat.manual")}
                </Text>
                {sesionSel && (
                  <Badge colorScheme="blue">
                    {t("chatMonitor.chat.activeSession")}
                  </Badge>
                )}
              </HStack>

              <Box
                flex="1 1 0"
                minH={0}
                bg="white"
                borderWidth="1px"
                borderRadius="md"
                p={3}
                borderColor="gray.200"
                overflow="hidden"
              >
                <ChatViewer
                  sesionId={sesionSel}
                  autoRefreshMs={autoRefresh ? 5000 : undefined}
                />
              </Box>
            </Flex>
          </Box>
        </Flex>
      )}

      {/* ===== Compacto (móvil + tablet vertical): pestañas custom ===== */}
      {isMobileLike && (
        <Flex direction="column" flex="1 1 0" minH={0}>
          <TabStrip
            active={activeTab}
            onChange={setActiveTab}
            rightAddon={
              activeTab === 0 ? (
                <HStack gap={2} pr={1}>
                  <Button
                    size="xs"
                    variant="ghost"
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                    disabled={page === 0 || isFetching}
                  >
                    {t("chatMonitor.list.pagination.prev")}
                  </Button>
                  <Text fontSize="xs">
                    {page + 1}/{Math.max(1, Math.ceil(count / PAGE_SIZE))}
                  </Text>
                  <Button
                    size="xs"
                    variant="ghost"
                    onClick={() =>
                      setPage((p) =>
                        items.length < PAGE_SIZE ? p : p + 1,
                      )
                    }
                    disabled={items.length < PAGE_SIZE || isFetching}
                  >
                    {t("chatMonitor.list.pagination.next")}
                  </Button>
                </HStack>
              ) : null
            }
          />

          {/* Panel SESIONES */}
          <Box
            display={activeTab === 0 ? "block" : "none"}
            flex="1 1 0"
            minH={0}
          >
            <Flex direction="column" h="100%" minH={0} gap={2}>
              <Text fontSize="sm" color="gray.600">
                {t("chatMonitor.list.resultsCount", { count })}{" "}
                {isFetching && <Spinner size="xs" ml={2} />}
              </Text>
              <Box flex="1 1 0" minH={0}>
                <UnifiedList
                  items={items}
                  loading={isLoading}
                  error={isError ? (error as Error) : null}
                  selectedId={sesionSel}
                  onSelect={(it) => {
                    setSesionSel(it.sesionId)
                    setActiveTab(1)
                  }}
                  height="100%"
                />
              </Box>
            </Flex>
          </Box>

          {/* Panel MENSAJES */}
          <Box
            display={activeTab === 1 ? "block" : "none"}
            flex="1 1 0"
            minH={0}
            overflow="hidden"
            bg="white"
            borderWidth="1px"
            borderRadius="md"
            p={3}
            borderColor="gray.200"
          >
            <ChatViewer
              sesionId={sesionSel}
              autoRefreshMs={autoRefresh ? 5000 : undefined}
            />
          </Box>
        </Flex>
      )}
    </Flex>
  )
}

export const DominioChatMonitorRoute = createRoute({
  path: "/chat/monitor",
  getParentRoute: () => DominioLayoutRoute,
  beforeLoad: ({ context, params }) => {
    const qc = context.queryClient
    const currentUser = qc.getQueryData<UserPublic>(["currentUser"])
    const role = mapRawRole(currentUser?.role_name)
    if (!isRouteAllowedForRole(role, RouteTemplate.CHAT_MONITOR)) {
      const to = getHomeRouteForRole(role)
      throw redirect({
        to,
        params: { dominio: params.dominio },
        replace: true,
      })
    }
  },
  component: ChatMonitorPage,
})

export default ChatMonitorPage
