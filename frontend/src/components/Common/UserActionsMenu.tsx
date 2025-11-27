import { IconButton } from "@chakra-ui/react"
import { BsThreeDotsVertical } from "react-icons/bs"
import { MenuContent, MenuRoot, MenuTrigger } from "../ui/menu"

import type { UserPublic } from "@/client"
import DeleteUser from "../Admin/DeleteUser"
import EditUser from "../Admin/EditUser"

interface UserActionsMenuProps {
  user: UserPublic
  disabled?: boolean
  canAssignAdmin?: boolean
}

export const UserActionsMenu = ({
  user,
  disabled,
  canAssignAdmin = false,
}: UserActionsMenuProps) => {
  console.log("📥 Props recibidas en UserActionsMenu:", { user, disabled })
  return (
    <MenuRoot>
      <MenuTrigger asChild>
        <IconButton variant="ghost" color="inherit" disabled={disabled}>
          <BsThreeDotsVertical />
        </IconButton>
      </MenuTrigger>
      <MenuContent>
        <EditUser user={user} canAssignAdmin={canAssignAdmin} />
        <DeleteUser id={user.id} />
      </MenuContent>
    </MenuRoot>
  )
}
