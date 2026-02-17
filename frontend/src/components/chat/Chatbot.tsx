import { useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import {
  Box,
  IconButton,
  Textarea,
  Button,
  Spinner,
  Heading,
  Link,
  List,
  chakra,
} from "@chakra-ui/react";
import { v4 as uuidv4 } from "uuid";
import { useQueryClient } from "@tanstack/react-query";

import { ArrowUpIcon } from "@/components/ui/arrowupicon";
import { ChatService } from "@/client/services/ChatService";
import type { Body_chat_send_question } from "@/client/models/Body_chat_send_question";
import { Body_chat_send_question as BodyChatSendQuestionNs } from "@/client/models/Body_chat_send_question";
import { useTimezone } from "@/hooks/useTimezone";
import { useChatHistory, type ChatMessage } from "@/hooks/useChatHistory";
import { normalizeMarkdownForDisplay } from "@/components/chat/markdownDisplay";

type Props = { inputHeightPx?: number; mode?: Body_chat_send_question["mode"] };

export default function Chatbot({
  inputHeightPx = 96,
  mode = BodyChatSendQuestionNs.mode.STANDARD,
}: Props) {
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  const timezone = useTimezone();
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const queryClient = useQueryClient();
  const [sessionId, setSessionId] = useState<string | null>(null);

  // Historial cacheado por React Query
  const {
    data: messages = [],
    key: historyKey,
    isLoading: loadingHistory,
  } = useChatHistory("web");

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
    []
  );

  // Scroll al final cuando cambian los mensajes
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const isTest = mode === BodyChatSendQuestionNs.mode.TEST;

  useEffect(() => {
    if (!isTest) return;
    if (sessionId) return;

    const sidFromHistory = (messages.find((m) => (m as any)?.session_id) as any)
      ?.session_id;

    if (sidFromHistory) {
      setSessionId(sidFromHistory);
    }
  }, [messages, sessionId, isTest]);

  const handleSubmit = async () => {
    const trimmed = input.trim();
    if (!trimmed || !historyKey) return;

    const sid = isTest ? sessionId : null;

    const userMessage: ChatMessage = {
      id: uuidv4(),
      text: trimmed,
      sender: "user",
      session_id: sid || undefined,
    };

    // Añadimos mensaje de usuario a la cache (optimista)
    queryClient.setQueryData<ChatMessage[]>(historyKey, (prev = []) => [
      ...prev,
      userMessage,
    ]);

    setInput("");
    setSending(true);

    try {
      let sid_send = sessionId;
      if (isTest && !sid_send) {
        sid_send = uuidv4();
        setSessionId(sid_send);
      }
      const body: Body_chat_send_question = {
        message: trimmed,
        file: undefined,
        timezone,
        mode,
        session_id: isTest ? sid_send || undefined : undefined,
      };
      const data = await ChatService.chatSendQuestion(body);
      if (isTest && data?.session_id && !sessionId) {
        setSessionId(data.session_id as any);
      }

      const botMessage: ChatMessage = {
        id: uuidv4(),
        text: data.content,
        sender: "bot",
        session_id: (data as any)?.session_id,
      };

      // Añadimos respuesta del bot a la cache
      queryClient.setQueryData<ChatMessage[]>(historyKey, (prev = []) => [
        ...prev,
        botMessage,
      ]);
    } catch (e) {
      console.error("Error al enviar el mensaje", e);
      // Aquí podrías marcar el último mensaje como error si quieres
    } finally {
      setSending(false);
    }
  };

  const handleClearSession = async () => {
    if (!isTest) return;
    const sid = sessionId;
    if (!sid) return;
    try {
      await ChatService.chatClearSession({ session_id: sid });
      queryClient.setQueryData<ChatMessage[]>(historyKey, []);
      const newSid = uuidv4();
      setSessionId(newSid);
    } catch (e) {
      console.error("Error limpiando sesión", e);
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

  const loading = loadingHistory || sending;
  const gridRows = isTest ? "auto auto 1fr auto" : "1fr auto";

  return (
    <Box
      h="100%"
      display="grid"
      gridTemplateRows={gridRows}
      minH={0}
      border="1px solid"
      borderColor="gray.200"
      borderRadius="2xl"
      bg="white"
      overflow="hidden"
    >
      {isTest && (
        <>
          <Box
            px={4}
            py={2}
            borderBottom="1px solid"
            borderColor="gray.200"
            bg="gray.50"
            fontSize="xs"
            fontWeight="semibold"
            color="gray.700"
          >
            Modo Consultor (pricing)
          </Box>
          <Box
            px={4}
            py={2}
            borderBottom="1px solid"
            borderColor="gray.200"
            bg="gray.50"
            display="flex"
            justifyContent="space-between"
            alignItems="center"
            gap={2}
            flexWrap="nowrap"
          >
            <Box fontSize="xs" color="gray.700" flex="1 1 auto" minW={0}>
              <chakra.span
                display="block"
                whiteSpace="nowrap"
                overflow="hidden"
                textOverflow="ellipsis"
                title={sessionId || "no asignada"}
              >
                Sesión: {sessionId || "no asignada"}
              </chakra.span>
            </Box>
            <Button
              size="xs"
              variant="ghost"
              colorPalette="red"
              onClick={handleClearSession}
              disabled={!sessionId}
            >
              Limpiar sesión
            </Button>
          </Box>
        </>
      )}
      {/* MENSAJES */}
      <Box
        minH={0}
        overflowY="auto"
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
            <ReactMarkdown components={md}>
              {normalizeMarkdownForDisplay(msg.text)}
            </ReactMarkdown>
          </Box>
        ))}

        {loading && <Spinner alignSelf="center" />}

        <div ref={bottomRef} />
      </Box>

      {/* INPUT */}
      <Box
        h={`${inputHeightPx}px`}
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
          h="100%"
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
          disabled={!input.trim() || sending}            >
          <Box as={ArrowUpIcon} fontSize="1.1rem" color="white" />
        </IconButton>
      </Box>
    </Box>
  );
}
