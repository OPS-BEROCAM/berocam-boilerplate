import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ZonasGeograficasService } from "@/client/services/ZonasGeograficasService";

export function useZonas() {
  return useQuery({
    queryKey: ["zonas"],
    queryFn: () => ZonasGeograficasService.zonasGeograficasListarZonas(),
    staleTime: 5 * 60 * 1000,
  });
}

export function useCrearZona() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Parameters<typeof ZonasGeograficasService.zonasGeograficasCrearZona>[0]) =>
      ZonasGeograficasService.zonasGeograficasCrearZona(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["zonas"] }),
  });
}

export function useActualizarZona() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: Parameters<typeof ZonasGeograficasService.zonasGeograficasActualizarZona>[1] }) =>
      ZonasGeograficasService.zonasGeograficasActualizarZona(id, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["zonas"] }),
  });
}

export function useEliminarZona() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => ZonasGeograficasService.zonasGeograficasEliminarZona(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["zonas"] }),
  });
}
