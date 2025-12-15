// src/hooks/useChatHistory.ts
import { useQuery } from "@tanstack/react-query";
import { ChatService } from "@/client/services/ChatService";
import useAuth from "@/hooks/useAuth";

export type ChatMessage = {
  id: string;
  text: string;
  sender: "user" | "bot";
  session_id?: string;
};

const chatHistoryKey = (channel: string, email: string) =>
  ["chat-history", channel, email] as const;

export function useChatHistory(channel: string) {
  const { user } = useAuth();
  const email = user?.email ?? "";

  const query = useQuery<ChatMessage[]>({
    queryKey: chatHistoryKey(channel, email),
    enabled: !!email,        // solo cuando hay email
    staleTime: Infinity,     // nunca se considera "stale"
    gcTime: 1000 * 60 * 60,  // ⬅️ antes cacheTime, en v5 es gcTime
    queryFn: async () => {
      const history = await ChatService.chatGetCurrentSessionHistory(channel, email);

      return history.map((m) => ({
        id: m.id,
        text: m.content,
        sender: m.is_user ? "user" : "bot",
        session_id: (m as any)?.session_id,
      }));
    },
  });

  return {
    ...query,
    key: chatHistoryKey(channel, email),
    email,
  };
}
