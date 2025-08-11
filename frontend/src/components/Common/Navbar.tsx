  import { Flex, Image, useBreakpointValue,Box } from "@chakra-ui/react"

  import { useNavigate } from "@tanstack/react-router"

 
  import UserMenu from "./UserMenu"
  import { useDominio } from "@/hooks/useDominio" 
  import { useEmpresaPublica } from "@/hooks/useEmpresaPublica" 
  import LogoSrc from "/assets/images/logoChatbot.svg"
  function Navbar() {
    const display = useBreakpointValue({ base: "none", md: "flex" })
    const navigate = useNavigate()
    const dominio = useDominio()
   const handleLogoClick = () => {
    if (dominio) {
      navigate({ to: "/$dominio/", params: { dominio } })
    }
  }
    const { data: empresa ,isLoading,isFetching} = useEmpresaPublica();
    const apiBase = import.meta.env.VITE_API_URL;
      // ¿Sigue cargando?
    const loading = !empresa && (isLoading || isFetching);
  
    const logoSrc = empresa?.logo_url
    ? `${apiBase}/api/v1/${empresa.dominio}/media/file/${encodeURIComponent(empresa.logo_url)}`
    : undefined;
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
        {loading ? (
                <Box w="3xs" h="6rem" rounded="md" bg="gray.100" mb={4} />
              ) : (
                <Image
                  src={logoSrc ?? LogoSrc} // fallback SOLO si no hay logo en backend
                  alt={`Logo ${empresa?.nombre ?? ''}`}
                  height="auto"
                  maxW="3xs"
                  maxH="85px"
                  alignSelf="center"
                  cursor={dominio ? "pointer" : "not-allowed"}
                  onClick={handleLogoClick} 
                />
              )}
       
         
        <Flex gap={2} alignItems="center">
          <UserMenu />  
        </Flex>
      </Flex>
    )
  }

  export default Navbar
