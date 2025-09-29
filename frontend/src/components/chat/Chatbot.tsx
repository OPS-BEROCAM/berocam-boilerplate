import { useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import {
  Box,
  IconButton,
  Textarea,
  Spinner,
  Heading,
  Link,
  List,
  chakra,
} from "@chakra-ui/react";
import { v4 as uuidv4 } from "uuid";
import { ArrowUpIcon } from "@/components/ui/arrowupicon";
import { ChatService } from "@/client/services/ChatService";
import type { Body_chat_send_question } from "@/client/models/Body_chat_send_question";
import useAuth from "@/hooks/useAuth";
import { useTimezone } from "@/hooks/useTimezone";

type Message = { id: string; text: string; sender: "user" | "bot" };

type Props = { inputHeightPx?: number };

export default function Chatbot({ inputHeightPx = 96 }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  const { user } = useAuth();
  const timezone = useTimezone();
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const md: Components = useMemo(
    () => ({
      h1: (p) => <Heading as="h1" size="md" mb={2} {...p} />,
      h2: (p) => <Heading as="h2" size="sm" mb={2} {...p} />,
      h3: (p) => <Heading as="h3" size="xs" mb={2} {...p} />,
      p:  (p) => <chakra.p fontSize="sm" mb={2} {...p} />,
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
    []
  );

  // Cargar historial
  useEffect(() => {
    (async () => {
      try {
        const history = await ChatService.chatGetCurrentSessionHistory("web", user?.email || "");
        const formatted: Message[] = history.map((m) => ({
          id: m.id,
          text: m.content,
          sender: m.is_user ? "user" : "bot",
        }));
        setMessages(formatted);
      } catch (e) {
        console.error("Error cargando historial:", e);
      }
    })();
  }, [user?.email]);

  // Auto-scroll al final cuando cambian los mensajes
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSubmit = async () => {
    const trimmed = input.trim();
    if (!trimmed) return;
    const userMessage: Message = { id: uuidv4(), text: input, sender: "user" };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setLoading(true);
    try {
      const body: Body_chat_send_question = { message: trimmed, file: undefined, timezone };
      const data = await ChatService.chatSendQuestion(body);
      const botMessage: Message = { id: uuidv4(), text: data.content, sender: "bot" };
      setMessages((prev) => [...prev, botMessage]);
    } catch (e) {
      console.error("Error al enviar el mensaje", e);
    } finally {
      setLoading(false);
    }
  };

  const bubble = {
    borderRadius: "md",
    p: 3,
    maxW: { base: "90%", sm: "80%" },
    wordBreak: "break-word" as const,
    whiteSpace: "pre-wrap" as const,
    overflowWrap: "anywhere" as const,
  };

  return (
    <Box
      h="100%"                           // ← Chatbot ocupa TODO el alto del padre
      display="grid"
      gridTemplateRows="1fr auto"        // ← fila 1 = mensajes, fila 2 = input fijo
      minH={0}                           // ← CLAVE en contenedor grid/flex
      border="1px solid"
      borderColor="gray.200"
      borderRadius="2xl"
      bg="white"
      overflow="hidden"                  // ← evita scroll aquí; sólo en mensajes
    >
      {/* MENSAJES (fila 1): usa todo el espacio restante y scrollea */}
      <Box
        minH={0}                         // ← imprescindible para que el scroll sea interno
        overflowY="auto"                 // ← EL SCROLL VIVE AQUÍ
        display="flex"
        flexDirection="column"
        gap={3}
        p={4}
        overscrollBehavior="contain"
      >
        {messages.map((msg) => (
          <Box
            key={msg.id}
            alignSelf={msg.sender === "user" ? "flex-end" : "flex-start"}
            bg={msg.sender === "user" ? "brand.50" : "gray.100"}
            {...bubble}
          >
            <ReactMarkdown components={md}>{msg.text}</ReactMarkdown>
          </Box>
        ))}
        {loading && <Spinner alignSelf="center" />}
        <div ref={bottomRef} />
      </Box>

      {/* INPUT (fila 2): altura FIJA */}
      <Box
        h={`${inputHeightPx}px`}         // ← altura constante del input
        borderTop="1px solid"
        borderColor="gray.200"
        bg="white"
        p={4}
        display="flex"
        alignItems="stretch"
        gap={2}
      >
        <Textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Escribe un mensaje (Shift+Enter = salto de línea)"
          resize="none"
          h="100%"                       // ocupa la altura fija
          maxH="100%"
          overflowY="auto"
          flex="1 1 auto"
          fontSize="sm"
          border="1px solid"
          borderColor="gray.200"
          borderRadius="lg"
          bg="gray.50"
          _focusVisible={{ boxShadow: "none" }}
          _placeholder={{ color: "gray.500" }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              handleSubmit();
            }
          }}
        />
        <IconButton
          aria-label="Enviar"
          size="sm"
          variant="solid"
          rounded="full"
          colorPalette="brand"
          onClick={handleSubmit}
          alignSelf="center"
          flexShrink={0}
        >
          <Box as={ArrowUpIcon} fontSize="1.1rem" color="white" />
        </IconButton>
      </Box>
    </Box>
  );
}
