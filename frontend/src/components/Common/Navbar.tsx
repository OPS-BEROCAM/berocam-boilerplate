  import { Flex, Image, useBreakpointValue } from "@chakra-ui/react"

  import { useNavigate } from "@tanstack/react-router"

  import Logo from "/assets/images/logoChatbot.svg"
  import UserMenu from "./UserMenu"
  import { useDominio } from "@/hooks/useDominio" 

  function Navbar() {
    const display = useBreakpointValue({ base: "none", md: "flex" })
    const navigate = useNavigate()
    const dominio = useDominio()
    return (
      <Flex
        display={display}
        justify="space-between"
        position="sticky"
        color="white"
        align="center"
        bg="white"
        w="100%"
        top={0}
        p={4}
      > 
         <Image src={Logo} alt="Logo" maxW="3xs" maxH="85px" p={2}
                cursor="pointer"
              onClick={() => navigate({ to: `/${dominio}/` })}
           />
         
        <Flex gap={2} alignItems="center">
          <UserMenu />
        </Flex>
      </Flex>
    )
  }

  export default Navbar
