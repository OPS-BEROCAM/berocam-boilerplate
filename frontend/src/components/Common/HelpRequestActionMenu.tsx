import { IconButton } from "@chakra-ui/react"
import { BsThreeDotsVertical } from "react-icons/bs"
import { MenuContent, MenuRoot, MenuTrigger } from "../ui/menu"

import type { HelpRequestOut } from "@/client"
import DeleteItem from "../Items/DeleteItem"
import EditItem from "../Items/EditItem"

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
       {/*
        <EditItem item={item} />
        <DeleteItem id={item.id} />*/}
      </MenuContent>
    </MenuRoot>
  )
}
