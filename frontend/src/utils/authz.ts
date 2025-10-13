// utils/authz.ts
import type { UserPublic } from "@/client"

export const isOperator = (u?: UserPublic | null) =>

  !!u && u.role_name?.toLowerCase() === "operador" // ajusta al nombre exacto en tu DB
 
export const isCliente = (u?: UserPublic | null) =>

  !!u && u.role_name?.toLowerCase() === "cliente" // ajusta al nombre exacto en tu DB
