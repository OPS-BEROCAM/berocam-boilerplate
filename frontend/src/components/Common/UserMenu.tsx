import { Box, Button, Flex, Text } from "@chakra-ui/react"
import { Link } from "@tanstack/react-router"
import { FaUserAstronaut } from "react-icons/fa"
import { FiLogOut, FiUser } from "react-icons/fi"
import { useTranslation } from "react-i18next"

import useAuth from "@/hooks/useAuth"
import { useDominio } from "@/hooks/useDominio"
import { MenuContent, MenuItem, MenuRoot, MenuTrigger } from "../ui/menu"


const UserMenu = () => {
  const { user, logout } = useAuth()
  const dominio = useDominio()
  const { t } = useTranslation("common")
  const handleLogout = async () => {
    logout()
  }

  return (
    <>
      {/* Desktop */}
      <Flex>
        <MenuRoot>
          <MenuTrigger asChild p={2}>
            <Button data-testid="user-menu" variant="solid" maxW="sm" truncate>
              <FaUserAstronaut fontSize="18" />
              <Text>{user?.full_name || "User"}</Text>
            </Button>
          </MenuTrigger>

          <MenuContent>
            {dominio && (
              <Link to="/$dominio/settings" params={{ dominio }}>
                <MenuItem 
                  closeOnSelect
                  value="user-settings"
                  gap={2}
                  py={2}
                  style={{ cursor: "pointer" }}
                >
                  <FiUser fontSize="18px" />
                  <Box flex="1">{t("items.profile")}</Box>
                </MenuItem>
              </Link>
            )}

            <MenuItem
              value="logout"
              gap={2}
              py={2}
              onClick={handleLogout}
              style={{ cursor: "pointer" }}
            >
              <FiLogOut />
              {t("tooltips.logout")}
            </MenuItem>
          </MenuContent>
        </MenuRoot>
      </Flex>
    </>
  )
}

export default UserMenu
