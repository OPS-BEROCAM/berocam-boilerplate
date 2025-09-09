import { Box,Flex,IconButton , Spinner, Text, Textarea } from "@chakra-ui/react"
import { useEffect, useRef, useState } from "react"
import { v4 as uuidv4 } from "uuid"
import { ChatService } from "@/client/services/ChatService"
import { ArrowUpIcon } from "@/components/ui/arrowupicon"
 
import type { Body_chat_send_question } from "@/client/models/Body_chat_send_question"
type Message = {
  id: string
  text: string
  sender: "user" | "bot"
}
import useAuth from "@/hooks/useAuth"
import {useTimezone}  from "@/hooks/useTimezone"





export default function Chatbot() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState("")
  const [loading, setLoading] = useState(false)
  const bottomRef = useRef<HTMLDivElement | null>(null)
  const { user } = useAuth()
  const timezone = useTimezone() // Obtiene la zona horaria del usuario
   // ✅ CARGA EL HISTORIAL AL ENTRAR EN LA PÁGINA
  useEffect(() => {
    
    const fetchHistory = async () => {
      try {
        const history = await ChatService.chatGetCurrentSessionHistory('web', user?.email || "")
        const formattedMessages :Message[] = history.map((msg) => ({
          id: msg.id,
          text: msg.content,
          sender: msg.is_user ? "user" : "bot",
        }));
        setMessages(formattedMessages);
      } catch (error) {
        console.error("Error cargando historial:", error);
      }
    };

    fetchHistory();
  }, []);
  const handleSubmit = async () => {
    const trimmed = input.trim()
    console.log("Mensaje enviado:", trimmed,timezone)
    if (!trimmed) return  
    const userMessage: Message = {
      id: uuidv4(),
      text: input,
      sender: "user",
    }

    setMessages((prev) => [...prev, userMessage])
    setInput("")
    setLoading(true)

    try {
      
    
       
      const body: Body_chat_send_question = {
          message: input,
          file: undefined, // o un File, si lo tienes
          timezone: timezone, // Aquí pasas la zona horaria
      };
      // Aquí puedes llamar a tu servicio de chat
      const data = await ChatService.chatSendQuestion (body)
       
      console.log("Respuesta del chatbot:", data)

      const botMessage: Message = {
        id: uuidv4(), 
        text: data.content,
        sender: "bot",
      }

      setMessages((prev) => [...prev, botMessage])
    } catch (error) {
      console.error("Error al enviar el mensaje", error)
    } finally {
      setLoading(false)
}
  }

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages])

return (
    <Box
      maxW="100%"
      border="1px solid #ccc"
      borderRadius="2xl"
      bg="white"
      p={4}
      display="flex"
      flexDirection="column"
      h="400px"
    >
      {/* Mensajes */}
      <Box
        overflowY="auto"
        flex="1"
        display="flex"
        flexDirection="column"
        gap={3}
        pr={2}
      >
        {messages.map((msg) => (
          <Box
            key={msg.id}
            alignSelf={msg.sender === "user" ? "flex-end" : "flex-start"}
            bg={msg.sender === "user" ? "brand.50" : "gray.100"}
            borderRadius="md"
            p={3}
            maxW="80%"
          >
            <Text fontSize="sm">{msg.text}</Text>
          </Box>
        ))}
        {loading && <Spinner alignSelf="center" />}
        <div ref={bottomRef} />
      </Box>

      {/* Entrada */}
      <Flex
        mt={3}
        p={2}
        bg="gray.50"
        border="1px solid"
        borderColor="gray.200"
        borderRadius="2xl"
        align="center"
        gap={2}
      >
        <Textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="...."
          resize="none"
          overflowY="auto"
          minH="40px"
          maxH="150px"
          border="none"
          _focusVisible={{ boxShadow: "none" }}
          _placeholder={{ color: "gray.500" }}
          flex="1"
          fontSize="sm"
          bg="transparent"
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault()
              handleSubmit()
            }
          }}
        />
        <IconButton
          aria-label="Enviar"
          size="sm"
          variant = "solid"
          rounded="full"
          colorPalette="brand"
          color ="white"
          _hover={{ bg: "brand.200" }}
          onClick={handleSubmit}
          
          >
            {/* el SVG escala con fontSize y hereda color */}
            <Box as={ArrowUpIcon} fontSize="1.1rem" color="white" />
        </IconButton>
        
      </Flex>

      
    </Box>
  )
}