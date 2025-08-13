import { Box, Flex, IconButton, Text } from "@chakra-ui/react"
import { useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { FaBars } from "react-icons/fa"
import { FiLogOut } from "react-icons/fi"

import type { UserPublic } from "@/client"
import useAuth from "@/hooks/useAuth"

// ⚠️ Estos Drawer vienen de tu lib shadcn/ark adaptada a Chakra v3
import {
  DrawerBackdrop,
  DrawerBody,
  DrawerCloseTrigger,
  DrawerContent,
  DrawerRoot,
  DrawerTrigger,
} from "../ui/drawer"

import SidebarItems from "./SidebarItems"

/**
 * Sidebar
 * - Móvil: Drawer lateral con botón hamburguesa fijo (top-left).
 * - Escritorio: panel fijo/pegajoso a la izquierda.
 * - Accesible: `as="nav"` + `aria-label`.
 * - Chakra v3: IconButton usa icono como children (no prop `icon`),
 *   y para truncar texto usamos `truncate`.
 */
const Sidebar = () => {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])
  const { logout } = useAuth()

  const [open, setOpen] = useState(false)

  return (
    <>
      {/* ======== MÓVIL: Drawer ======== */}
      <DrawerRoot
        placement="start"
        open={open}
        onOpenChange={(e) => setOpen(e.open)}
      >
        <DrawerBackdrop />

        {/* Botón hamburguesa (abre el Drawer). Fijo para que no “salte”. */}
        <DrawerTrigger asChild>
          <IconButton
            aria-label="Abrir menú"
            variant="ghost"
            display={{ base: "flex", md: "none" }}
            position="fixed"
            top="4"
            left="4"
            zIndex="docked"
          >
            <FaBars />
          </IconButton>
        </DrawerTrigger>

        <DrawerContent maxW="xs">
          {/* Un único close trigger es suficiente */}
          <DrawerCloseTrigger />

          <DrawerBody p={0}>
            <Flex
              as="nav"
              aria-label="Menú lateral"
              direction="column"
              h="full"
            >
              {/* Lista de items con scroll si crece */}
              <Box flex="1 1 auto" overflowY="auto" p={4}>
                {/* Pasamos onClose para cerrar el Drawer al navegar */}
                <SidebarItems onClose={() => setOpen(false)} />
              </Box>

              {/* Zona inferior: logout + email */}
              <Box borderTopWidth="1px" p={4}>
                <Flex
                  as="button"
                  onClick={logout}
                  align="center"
                  gap={3}
                  w="full"
                  textAlign="left"
                >
                  <FiLogOut />
                  <Text>Log Out</Text>
                </Flex>

                {currentUser?.email && (
                  <Text fontSize="sm" mt={2} truncate>
                    Sesión: {currentUser.email}
                  </Text>
                )}
              </Box>
            </Flex>
          </DrawerBody>
        </DrawerContent>
      </DrawerRoot>

      {/* ======== ESCRITORIO: Panel izquierdo ======== */}
      <Box
        as="nav"
        aria-label="Menú lateral"
        display={{ base: "none", md: "flex" }}
        position="sticky"
        top={0}
        bg="gray.50"
        minH="100dvh"         // mejor que 100vh en móviles modernos
        w="xs"                // ancho fijo del sidebar
        p={2}
      >
        <Box w="full" overflowY="auto">
          <SidebarItems />

          {/* Mismo pie que en móvil */}
          <Box mt={6} borderTopWidth="1px" pt={4}>
            <Flex as="button" onClick={logout} align="center" gap={3}>
              <FiLogOut />
              <Text>Log Out</Text>
            </Flex>

            {currentUser?.email && (
              <Text fontSize="sm" mt={2} truncate>
                Sesión: {currentUser.email}
              </Text>
            )}
          </Box>
        </Box>
      </Box>
    </>
  )
}

export default Sidebar
