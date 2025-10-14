import { IconButton } from "@chakra-ui/react"
import { BsThreeDotsVertical } from "react-icons/bs"
import { MenuContent, MenuRoot, MenuTrigger } from "../ui/menu"

import type { HelpRequestOut } from "@/client"
import Close from "../HelpRequests/Close"
import EditHR from "../HelpRequests/EditHR"

interface HelpRequestActionMenuProps {
  item: HelpRequestOut
}

export const HelpRequestActionMenu = ({ item }: HelpRequestActionMenuProps) => {
  return (
    <MenuRoot>
      <MenuTrigger asChild>
        <IconButton variant="ghost" color="inherit">
          <BsThreeDotsVertical />
        </IconButton>
      </MenuTrigger>
      <MenuContent>
        
        <EditHR helpRequest={item} />
        <Close helpRequest={item} />
      </MenuContent>
    </MenuRoot>
  )
}
