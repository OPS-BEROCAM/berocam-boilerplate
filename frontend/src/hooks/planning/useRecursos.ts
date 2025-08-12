import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { RecursosService } from "@/client/services/RecursosService";

export function useRecursos() {
  return useQuery({
    queryKey: ["recursos"],
    queryFn: () => RecursosService.recursosListarRecursos(),
  });
}

export function useCrearRecurso() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Parameters<typeof RecursosService.recursosCrearRecurso>[0]) =>
      RecursosService.recursosCrearRecurso(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["recursos"] }),
  });
}

export function useActualizarRecurso() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: Parameters<typeof RecursosService.recursosActualizarRecurso>[1] }) =>
      RecursosService.recursosActualizarRecurso(id, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["recursos"] }),
  });
}

export function useEliminarRecurso() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => RecursosService.recursosEliminarRecurso(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["recursos"] }),
  });
}
