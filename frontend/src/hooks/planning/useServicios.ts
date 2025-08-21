import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ServiciosService } from "@/client/services/ServiciosService";

export function useServicios() {
  return useQuery({
    queryKey: ["servicios"],
    queryFn: () => ServiciosService.serviciosListarServicios(),
    staleTime: 5 * 60 * 1000,
  });
}

export function useCrearServicio() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Parameters<typeof ServiciosService.serviciosCrearServicio>[0]) =>
      ServiciosService.serviciosCrearServicio(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["servicios"] }),
  });
}
