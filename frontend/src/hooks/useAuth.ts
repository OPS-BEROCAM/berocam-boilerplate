import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useState } from "react"

import { LoginService } from "@/client/services/LoginService"
import  {UsersService } from "@/client/services/UsersService"
import type { UserPublic } from "@/client/models/UserPublic"
import type { UserRegister } from "@/client/models/UserRegister"
import type { Body_loginAccessToken as AccessToken } from "@/client/models/Body_loginAccessToken"
import type { ApiError } from "@/client/core/ApiError"
import { handleError } from "@/utils"

import { useDominio } from "@/hooks/useDominio"






const isLoggedIn = () => {
  return localStorage.getItem("access_token") !== null
}

const useAuth = () => {
  
  const dominio = useDominio()
  const navigate = useNavigate()
  const navigateTo = (to: string) => {
    if (dominio) {
      navigate({ to, params: { dominio } })
    } else {
      console.warn("Navegación cancelada: dominio no definido.")
    }
  }
  const [error, setError] = useState<string | null>(null)
  
  const queryClient = useQueryClient()
  const { data: user } = useQuery<UserPublic | null, Error>({
    queryKey: ["currentUser"],
    queryFn: UsersService.usersReadUserMe,
    enabled: isLoggedIn(),
  })

  const signUpMutation = useMutation({
    mutationFn: (data: UserRegister) =>
      UsersService.usersRegisterUser({ email: data.email, password: data.password, nombre: data.nombre }),

    onSuccess: () => {
       
      navigateTo("/$dominio/login") 
      
    },
    onError: (err: ApiError) => {
      handleError(err)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] })
    },
  })

  const login = async (data: AccessToken) => {
    const response = await LoginService.loginAccessToken({
      username: data.username,
      password: data.password,
    })
    localStorage.setItem("access_token", response.access_token)
  }

  const loginMutation = useMutation({
    mutationFn: login,
    onSuccess: () => {
      if (dominio) {
        navigateTo("/$dominio/")
      }
    },
    onError: (err: ApiError) => {
      console.log(`🚀 Usuario problemas, redirigiendo a /${dominio}, por ${err}`)
      handleError(err)
    },
  })

  const logout = () => {
    localStorage.removeItem("access_token")
 
    if (dominio) {
      navigateTo("/$dominio/login")
    } else {
      navigateTo( "/") // fallback
    }
     
  }

  return {
    signUpMutation,
    loginMutation,
    logout,
    user,
    error,
    resetError: () => setError(null),
  }
}

export { isLoggedIn }
export default useAuth
