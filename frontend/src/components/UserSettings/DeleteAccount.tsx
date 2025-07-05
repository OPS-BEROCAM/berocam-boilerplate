import { Container, Heading, Text } from "@chakra-ui/react"

import DeleteConfirmation from "./DeleteConfirmation"

const DeleteAccount = () => {
  return (
    <Container maxW="full">
      <Heading size="sm" py={4}>
        Delete Account
      </Heading>
      <Text>
        Se eliminará permanentemente tu cuenta y todos los datos asociados.
      </Text>
      <DeleteConfirmation />
    </Container>
  )
}
export default DeleteAccount
