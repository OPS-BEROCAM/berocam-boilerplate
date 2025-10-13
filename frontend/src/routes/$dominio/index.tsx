import { useEffect } from "react";
import { Box, Container, Text } from "@chakra-ui/react";
import { createRoute } from "@tanstack/react-router";
import Chatbot from "@/components/chat/Chatbot";
import useAuth from "@/hooks/useAuth";
// Removed duplicate import of isCliente2
import { DominioLayoutRoute } from "./_layout";
import { isLoggedIn } from "@/hooks/useAuth";
import { redirect  } from "@tanstack/react-router";
import { isCliente2} from "@/hooks/useAuth";

function Dashboard() {
  const { user: currentUser } = useAuth();

  // Altura de viewport robusta (zoom/DevTools/teclado móvil)
  useEffect(() => {
    const setAppVh = () => {
      const vh = window.innerHeight * 0.01;
      document.documentElement.style.setProperty("--app-vh", `${vh}px`);
    };
    setAppVh();
    window.addEventListener("resize", setAppVh);
    window.addEventListener("orientationchange", setAppVh);
    return () => {
      window.removeEventListener("resize", setAppVh);
      window.removeEventListener("orientationchange", setAppVh);
    };
  }, []);

  return (
    <Container
      maxW="full"
      p={0}
      // ⬇️ Altura fija del viewport (no minH) + el padre NO scrollea
      h="calc(var(--app-vh, 1vh) * 100)"
      overflow="hidden"
      // Grid: fila 1 = cabecera auto, fila 2 = chat 1fr
      display="grid"
      gridTemplateRows="auto 1fr"
    >
      {/* --- CABECERA / SALUDO (no scrollea) --- */}
      <Box px={4} pt={4} pb={3} borderBottom="1px solid" borderColor="gray.200">
        <Text fontSize="2xl" maxW="sm">
          Hola, {currentUser?.full_name || currentUser?.email} 👋🏼
        </Text>
        <Text>¡Bienvenido de nuevo!</Text>
      </Box>

      {/* --- ZONA CHAT (ocupa el resto, sin scroll del padre) --- */}
      <Box
        px={4}
        pb={4}
        h="100%"           // la fila 2 es 1fr, aquí llenamos el 100% de esa fila
        overflow="hidden"  // el scroll NO se escapa al padre
      >
        {/* El hijo ocupa todo el espacio de esta fila */}
        <Box h="100%">
          <Chatbot inputHeightPx={96} />
        </Box>
      </Box>
    </Container>
  );
}

export const DominioIndexRoute = createRoute({
  path: "/",
  component: Dashboard,
  getParentRoute: () => DominioLayoutRoute,
   beforeLoad: async ({ params }) => {  
    const { dominio } = params
    if (!dominio) {
      throw new Error("Falta el parámetro dominio en la URL")
    }
    if (isLoggedIn()) {
        if (!isCliente2()){
              throw redirect({to: "/$dominio/planning/dashboard", params: { dominio },})
       }
    }   
    // si NO está logado, se queda en la página de login
  },
});
