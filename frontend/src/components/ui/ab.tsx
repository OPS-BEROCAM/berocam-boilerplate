import { Field, Input } from "@chakra-ui/react"

const Test = () => (
  <Field.Root invalid>
    <Field.Label>Error</Field.Label>
    <Input />
    <Field.ErrorText>Error</Field.ErrorText>
  </Field.Root>
)
export default Test
