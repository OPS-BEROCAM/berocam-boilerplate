// src/routes/$dominio/chat/monitor.tsx
import { useEffect, useMemo, useState } from "react"
import {
    Box, Button, Container, Flex, HStack, Heading, Input,
    Spinner, Text, VStack, Badge, chakra
} from "@chakra-ui/react"
import { Checkbox } from "@/components/ui/checkbox"
import { createRoute } from "@tanstack/react-router"
import { useQuery } from "@tanstack/react-query"
import { OpenAPI } from "@/client"
import { FiRefreshCw, FiSearch } from "react-icons/fi"
import { DominioLayoutRoute } from "../_layout"

/* ---------- BASE URL (fallback /api) ---------- */
const cred = (OpenAPI as any)?.WITH_CREDENTIALS ? "include" : "same-origin"
const baseUrl = (() => {
    const b = (OpenAPI as any)?.BASE
    if (b && b !== "/") return String(b).replace(/\/$/, "")
    return "/api"
})()
const HtmlSelect = chakra("select")

// Helper para construir URL absolutas (evita "Invalid URL")
function makeAbsoluteUrl(path: string) {
    const b = (OpenAPI as any)?.BASE as string | undefined

    // BASE absoluta -> usar como origen
    if (b && /^https?:\/\//i.test(b)) {
        const baseAbs = b.replace(/\/$/, "")
        return new URL(path.replace(/^\//, ""), baseAbs + "/")
    }

    // BASE como path -> usar window.location.origin
    const origin =
        typeof window !== "undefined" ? window.location.origin : "http://localhost"
    const basePath =
        b && b !== "/"
            ? "/" + String(b).replace(/^\/|\/$/g, "")
            : "/api"

    return new URL(basePath + (path.startsWith("/") ? path : `/${path}`), origin)
}

// Helper fetch con Authorization de OpenAPI
async function fetchJson(url: string | URL, init: RequestInit = {}) {
    const token =
        typeof OpenAPI.TOKEN === "function"
            ? await OpenAPI.TOKEN({ method: "GET", url: String(url) })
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

// Ruta hija del layout
export const DominioChatMonitorRoute = createRoute({
    path: "/chat/monitor",
    getParentRoute: () => DominioLayoutRoute,
    component: ChatMonitorPage,
})

/* ---------- Tipos ---------- */
type UsuarioLite = {
    id: string
    email?: string
    full_name?: string
    nombre?: string
    apellido_1?: string
    apellido_2?: string
    role_name?: string | null
}
type SesionLite = {
    id: string
    created_at?: string
    started_at?: string
    last_message_at?: string
    ultimo_mensaje_at?: string
    canal?: string | null
}
type Mensaje = {
    id: string
    sesion_id: string
    autor: "usuario" | "bot" | "sistema" | "operador"
    contenido: string
    creado_en: string
}
type UsersResponse = { users: UsuarioLite[]; count: number }

/* ---------- Utilidades de fecha y mapping ---------- */
function parseIsoOrNull(s?: string | null) {
    if (!s) return null
    const d = new Date(s)
    return isNaN(d.getTime()) ? null : d
}
function fmtDateOrFallback(s?: string | null) {
    const d = parseIsoOrNull(s || undefined)
    return d ? d.toLocaleString() : "Sin fecha"
}
function pickSessionDate(s: SesionLite) {
    return (
        s.last_message_at ||
        s.ultimo_mensaje_at ||
        s.created_at ||
        s.started_at ||
        ""
    )
}

/* ---------- Hooks de datos ---------- */
function useUsers(skip = 0, limit = 50) {
    return useQuery<UsersResponse, Error>({
        queryKey: ["users", { skip, limit }],
        queryFn: async () => {
            const u = makeAbsoluteUrl("/users")
            u.searchParams.set("skip", String(skip))
            u.searchParams.set("limit", String(limit))
            const json = await fetchJson(u)
            return {
                users: (json?.data ?? []) as UsuarioLite[],
                count: Number(json?.count ?? 0),
            }
        },
        staleTime: 30_000,
    })
}

function useSesionesUsuario(userId?: string) {
    return useQuery<SesionLite[], Error>({
        queryKey: ["chat-sesiones", userId],
        enabled: !!userId,
        queryFn: async () => {
            const u = makeAbsoluteUrl("/chat/sesiones")
            u.searchParams.set("user_id", String(userId))
            const raw = await fetchJson(u)
            const arr = Array.isArray(raw) ? raw : []
            const sesiones = arr.map((s: any) => ({
                id: s.id,
                created_at: s.created_at ?? s.started_at ?? null,
                started_at: s.started_at ?? s.created_at ?? null,
                last_message_at: s.last_message_at ?? s.ultimo_mensaje_at ?? null,
                ultimo_mensaje_at: s.ultimo_mensaje_at ?? s.last_message_at ?? null,
                canal: s.canal ?? null,
            })) as SesionLite[]

            // ordenar de más recientes a más antiguas
            sesiones.sort((a, b) => {
                const ta = parseIsoOrNull(pickSessionDate(a))?.getTime() ?? 0
                const tb = parseIsoOrNull(pickSessionDate(b))?.getTime() ?? 0
                return tb - ta
            })

            return sesiones
        },
        staleTime: 10_000,
    })
}

function useMensajesSesion(sesionId?: string, refetchInterval?: number) {
    return useQuery<Mensaje[], Error>({
        queryKey: ["chat-mensajes", sesionId],
        enabled: !!sesionId,
        queryFn: async () => {
            const raw = await fetchJson(makeAbsoluteUrl(`/chat/sesiones/${sesionId}/mensajes`))
            const arr = Array.isArray(raw) ? raw : []
            return arr.map((m: any) => {
                const autor: Mensaje["autor"] =
                    m.is_user === true
                        ? "usuario"
                        : (m.role === "assistant" || m.role === "bot")
                            ? "bot"
                            : (m.role === "system" || m.role === "sistema")
                                ? "sistema"
                                : "operador"
                return {
                    id: m.id,
                    sesion_id: m.session_id ?? m.sesion_id ?? "",
                    contenido: m.content ?? m.contenido ?? "",
                    creado_en: m.created_at ?? m.creado_en ?? new Date().toISOString(),
                    autor,
                } as Mensaje
            })
        },
        staleTime: 0,
        refetchInterval,
    })
}

/* ---------- Componentes ---------- */
function UsuarioSearch({
    users,
    onSelect,
}: {
    users: UsuarioLite[]
    onSelect: (u: UsuarioLite | null) => void
}) {
    const [q, setQ] = useState("")
    const filtrados = useMemo(() => {
        const s = q.trim().toLowerCase()
        if (!s) return users
        return users.filter((u) => {
            const cand = [u.email, u.full_name, u.nombre, u.apellido_1, u.apellido_2]
                .filter(Boolean).join(" ").toLowerCase()
            return cand.includes(s)
        })
    }, [q, users])

    return (
        <Box>
            <Box position="relative" minW={{ base: "100%", md: "360px" }}>
                <Box position="absolute" left="10px" top="50%" transform="translateY(-50%)" pointerEvents="none">
                    <FiSearch />
                </Box>
                <Input
                    pl="32px"
                    placeholder="Buscar usuario (nombre o email)…"
                    value={q}
                    onChange={(e) => setQ(e.target.value)}
                />
            </Box>

            <Box mt={2} borderWidth="1px" borderRadius="md" hidden={(filtrados ?? []).length === 0}>
                <VStack align="stretch" gap={0} maxH="240px" overflowY="auto">
                    {(filtrados ?? []).map((u) => (
                        <Box
                            key={u.id}
                            px={3}
                            py={2}
                            _hover={{ bg: "gray.50", cursor: "pointer" }}
                            onClick={() => onSelect(u)}
                            borderTopWidth="1px"
                        >
                            <Text fontWeight="medium">{u.full_name || u.nombre || u.email || u.id}</Text>
                            {u.email && <Text fontSize="xs" color="fg.muted">{u.email}</Text>}
                            {u.role_name && <Badge ml={2}>{u.role_name}</Badge>}
                        </Box>
                    ))}
                </VStack>
            </Box>
        </Box>
    )
}

function SesionSelect({
    usuario,
    value,
    onChange,
}: {
    usuario?: UsuarioLite | null
    value?: string
    onChange: (id: string) => void
}) {
    const { data: sesiones, isLoading, isError, error } = useSesionesUsuario(usuario?.id)
    return (
        <Box minW="280px">
            <Text fontSize="xs" color="fg.muted" mb={1}>Sesión</Text>
            <HtmlSelect
                value={value || ""}
                onChange={(e) => onChange(e.target.value)}
                disabled={!usuario || isLoading || (sesiones ?? []).length === 0}
                maxW="280px"
            >
                <option value="" disabled>
                    {isLoading ? "Cargando sesiones…" : usuario ? "Selecciona sesión…" : "Busca un usuario primero"}
                </option>
                {(sesiones ?? []).map((s) => {
                    const iso = pickSessionDate(s)
                    const label = fmtDateOrFallback(iso)
                    return (
                        <option key={s.id} value={s.id}>
                            {label} {s.canal ? `· ${s.canal}` : ""}
                        </option>
                    )
                })}
            </HtmlSelect>
            {isError && (
                <Text fontSize="xs" color="red.500" mt={1}>
                    {(error as Error)?.message || "Error cargando sesiones"}
                </Text>
            )}
            {usuario && !isLoading && (sesiones ?? []).length === 0 && (
                <Text fontSize="xs" color="fg.muted" mt={1}>Ese usuario no tiene sesiones.</Text>
            )}
        </Box>
    )
}

function ChatViewer({
    sesionId,
    autoRefreshMs,
}: {
    sesionId?: string
    autoRefreshMs?: number
}) {
    const { data: mensajes, isLoading, isError, error, refetch } = useMensajesSesion(sesionId, autoRefreshMs)

    useEffect(() => {
        const el = document.getElementById("chat-scroll-anchor")
        el?.scrollIntoView({ behavior: "smooth", block: "end" })
    }, [mensajes?.length])

    if (!sesionId) return <Text color="gray.600">Selecciona una sesión para ver la conversación.</Text>
    if (isLoading) return <Flex justify="center" py={8}><Spinner /></Flex>
    if (isError) return <Text color="red.500">Error: {(error as Error)?.message}</Text>

    return (
        <Box>
            <HStack justify="space-between" mb={2}>
                <Text fontSize="sm" color="fg.muted">{mensajes?.length ?? 0} mensajes</Text>
                <Button size="sm" variant="subtle" onClick={() => { void refetch() }}>
                    <HStack gap={2}>
                        <FiRefreshCw />
                        <span>Actualizar</span>
                    </HStack>
                </Button>
            </HStack>

            <Box borderWidth="1px" borderRadius="lg" bg="white" p={3} maxH="65vh" overflowY="auto">
                <VStack align="stretch" gap={3}>
                    {(mensajes ?? []).map((m) => (
                        <Flex key={m.id} justify={m.autor === "usuario" ? "flex-start" : "flex-end"}>
                            <Box
                                maxW="75%"
                                bg={m.autor === "usuario" ? "gray.100" : m.autor === "bot" ? "blue.50" : "yellow.50"}
                                borderWidth="1px"
                                borderColor="gray.200"
                                px={3}
                                py={2}
                                borderRadius="lg"
                            >
                                <HStack justify="space-between" mb={1}>
                                    <Badge colorScheme={m.autor === "usuario" ? "gray" : m.autor === "bot" ? "blue" : "yellow"}>
                                        {m.autor}
                                    </Badge>
                                    <Text fontSize="xs" color="fg.muted">{fmtDateOrFallback(m.creado_en)}</Text>
                                </HStack>
                                <Text whiteSpace="pre-wrap">{m.contenido}</Text>
                            </Box>
                        </Flex>
                    ))}
                    <div id="chat-scroll-anchor" />
                </VStack>
            </Box>

            <Text mt={2} fontSize="xs" color="fg.muted">
                Vista de sólo lectura · Operadores/Admin **no** pueden enviar mensajes desde aquí.
            </Text>
        </Box>
    )
}

/* ---------- Página ---------- */
function ChatMonitorPage() {
    const PAGE_SIZE = 50
    const [page, setPage] = useState(0)
    const { data, isLoading, isFetching, isError, error } = useUsers(page * PAGE_SIZE, PAGE_SIZE)

    // ✅ evita la unión de tipos en el destructuring
    const users = (data as UsersResponse | undefined)?.users ?? []
    const count = (data as UsersResponse | undefined)?.count ?? 0
    const totalPages = Math.max(1, Math.ceil(count / PAGE_SIZE))

    const [usuarioSel, setUsuarioSel] = useState<UsuarioLite | null>(null)
    const [sesionSel, setSesionSel] = useState<string | undefined>(undefined)
    const [autoRefresh, setAutoRefresh] = useState(true)

    useEffect(() => { setSesionSel(undefined) }, [usuarioSel?.id])

    return (
        <Container maxW="full" py={6}>
            <Heading size="lg" mb={2}>Monitor de chat (sólo lectura)</Heading>

            <Box mb={4} borderWidth="1px" borderRadius="lg" bg="white" p={3}>
                <VStack align="stretch" gap={3}>
                    <Text>Busca un usuario, elige una sesión y revisa la conversación.</Text>

                    <HStack gap={4} wrap="wrap" align="start">
                        <Box>
                            {isLoading ? (
                                <Flex align="center" gap={2}><Spinner size="sm" /><Text>Cargando usuarios…</Text></Flex>
                            ) : isError ? (
                                <Text color="red.500" maxW="520px">
                                    Error cargando usuarios: {(error as Error)?.message}
                                </Text>
                            ) : users.length === 0 ? (
                                <Text color="fg.muted">No se encontraron usuarios con tus permisos.</Text>
                            ) : (
                                <UsuarioSearch users={users} onSelect={(u) => setUsuarioSel(u)} />
                            )}

                            <HStack mt={2} gap={3} align="center">
                                <Text fontSize="xs" color="fg.muted">
                                    Mostrando {users.length} de {count} usuarios
                                </Text>
                                {isFetching && <Spinner size="xs" />}
                                <HStack>
                                    <Button
                                        size="xs"
                                        variant="subtle"
                                        onClick={() => setPage((p) => Math.max(0, p - 1))}
                                        disabled={page === 0 || isFetching}
                                    >
                                        Anterior
                                    </Button>
                                    <Text fontSize="xs">{page + 1} / {totalPages}</Text>
                                    <Button
                                        size="xs"
                                        variant="subtle"
                                        onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
                                        disabled={page >= totalPages - 1 || isFetching}
                                    >
                                        Siguiente
                                    </Button>
                                </HStack>
                            </HStack>
                        </Box>

                        <SesionSelect
                            usuario={usuarioSel}
                            value={sesionSel}
                            onChange={(id) => setSesionSel(id)}
                        />

                        <HStack ml="auto" gap={2}>
                            <Checkbox
                                checked={autoRefresh}
                                onChange={(e) => setAutoRefresh((e.target as HTMLInputElement).checked)}
                            >
                                Auto-actualizar
                            </Checkbox>
                        </HStack>
                    </HStack>
                </VStack>
            </Box>

            <ChatViewer sesionId={sesionSel} autoRefreshMs={autoRefresh ? 5000 : undefined} />
        </Container>
    )
}

export default ChatMonitorPage
