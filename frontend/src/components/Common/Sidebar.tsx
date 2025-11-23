import { Box, Flex, IconButton, Text, Portal } from "@chakra-ui/react"
import { TooltipRoot, TooltipTrigger, TooltipContent, TooltipArrow } from "@chakra-ui/react"
import { useQueryClient } from "@tanstack/react-query"
import { useEffect, useState } from "react"
import { FaBars } from "react-icons/fa"
import { FiLogOut } from "react-icons/fi"
import { useTranslation } from "react-i18next"

import type { UserPublic } from "@/client"
import useAuth from "@/hooks/useAuth"

// Drawer (tu wrapper shadcn/ark → Chakra v3)
import {
  DrawerBackdrop,
  DrawerBody,
  DrawerCloseTrigger,
  DrawerContent,
  DrawerRoot,
  DrawerTrigger,
} from "../ui/drawer"

import SidebarItems from "./SidebarItems"

const LS_KEY = "sidebar.collapsed"
const EXPANDED_W = "64"   // 16rem
const COLLAPSED_W = "16"  // 4rem

const Sidebar = () => {
  const queryClient = useQueryClient()
  const currentUser = queryClient.getQueryData<UserPublic>(["currentUser"])
  const { logout } = useAuth()
  const { t } = useTranslation("common")

  const [open, setOpen] = useState(false)
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    if (typeof window === "undefined") return false
    try {
      const raw = localStorage.getItem(LS_KEY)
      return raw ? JSON.parse(raw) === true : false
    } catch {
      return false
    }
  })

  useEffect(() => {
    try {
      localStorage.setItem(LS_KEY, JSON.stringify(collapsed))
    } catch {}
  }, [collapsed])

  const toggleLabel = collapsed
    ? t("tooltips.expandMenu")
    : t("tooltips.collapseMenu")

  return (
    <>
      {/* ======== MÓVIL: Drawer ======== */}
      <DrawerRoot placement="start" open={open} onOpenChange={(e) => setOpen(e.open)}>
        <DrawerBackdrop />
        <DrawerTrigger asChild>
          <IconButton
            aria-label={t("aria.openMenu")}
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
          <DrawerCloseTrigger />
          <DrawerBody p={0}>
            <Flex as="nav" aria-label={t("aria.sidebarNav")} direction="column" h="full">
              <Box flex="1 1 auto" overflowY="auto" p={4}>
                <SidebarItems onClose={() => setOpen(false)} collapsed={false} />
              </Box>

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
                  <Text>{t("buttons.logout")}</Text>
                </Flex>

                {currentUser?.email && (
                  <Text fontSize="sm" mt={2} truncate>
                    {t("labels.session", { email: currentUser.email })}
                  </Text>
                )}
              </Box>
            </Flex>
          </DrawerBody>
        </DrawerContent>
      </DrawerRoot>

      {/* ======== ESCRITORIO: Colapsable sin auto-expandir ======== */}
      <Box
        as="nav"
        aria-label={t("aria.sidebarNav")}
        aria-expanded={!collapsed}
        display={{ base: "none", md: "flex" }}
        position="sticky"
        top={0}
        bg="gray.50"
        minH="100dvh"
        w={collapsed ? COLLAPSED_W : EXPANDED_W}
        transition="width 200ms ease"
        p={2}
      >
        <Flex direction="column" w="full" overflow="hidden">
          {/* Barra superior: título (solo expandido) + toggle */}
          <Flex align="center" justify="space-between" mb={2} px={2}>
            {!collapsed && (
              <Text as="span" fontWeight="semibold" truncate>
                {t("buttons.menu")}
              </Text>
            )}

            <TooltipRoot openDelay={300}>
              <TooltipTrigger asChild>
                <IconButton
                  aria-label={toggleLabel}
                  variant="ghost"
                  size="sm"
                  onClick={() => setCollapsed((v) => !v)}
                >
                  <FaBars />
                </IconButton>
              </TooltipTrigger>
              <Portal>
                <TooltipContent>
                  {toggleLabel}
                  <TooltipArrow />
                </TooltipContent>
              </Portal>
            </TooltipRoot>
          </Flex>

          {/* Lista con scroll; títulos de sección ocultos si collapsed */}
          <Box flex="1 1 auto" overflowY="auto" px={collapsed ? 1 : 2} py={2}>
            <SidebarItems collapsed={collapsed} />
          </Box>

          {/* Pie */}
          <Box mt={2} borderTopWidth="1px" pt={3} px={collapsed ? 1 : 2}>
            <TooltipRoot openDelay={300}>
              <TooltipTrigger asChild>
                <Flex
                  as="button"
                  onClick={logout}
                  align="center"
                  gap={collapsed ? 0 : 3}
                  w="full"
                  textAlign="left"
                  justify={collapsed ? "center" : "flex-start"}
                  py={2}
                >
                  <FiLogOut />
                  {!collapsed && <Text>{t("buttons.logout")}</Text>}
                </Flex>
              </TooltipTrigger>
              {collapsed && (
                <Portal>
                  <TooltipContent>
                    {t("tooltips.logout")}
                    <TooltipArrow />
                  </TooltipContent>
                </Portal>
              )}
            </TooltipRoot>

            {!collapsed && currentUser?.email && (
              <Text fontSize="sm" mt={2} truncate>
                {t("labels.session", { email: currentUser.email })}
              </Text>
            )}
          </Box>
        </Flex>
      </Box>
    </>
  )
}

export default Sidebar
