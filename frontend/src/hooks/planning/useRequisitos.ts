import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { TiposServicioRecursosService } from "@/client/services/TiposServicioRecursosService";

export function useRequisitosPorTipo(tipoServicioId?: string) {
  return useQuery({
    queryKey: ["requisitos", tipoServicioId],
    enabled: !!tipoServicioId,
    queryFn: () => TiposServicioRecursosService.tiposServicioRecursosListarRequerimientos(tipoServicioId!),
  });
}

export function useCrearRequisito() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Parameters<typeof TiposServicioRecursosService.tiposServicioRecursosCrearRequerimiento>[0]) =>
      TiposServicioRecursosService.tiposServicioRecursosCrearRequerimiento(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["requisitos"] }),
  });
}

export function useActualizarRequisito() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: Parameters<typeof TiposServicioRecursosService.tiposServicioRecursosActualizarRequerimiento>[1] }) =>
      TiposServicioRecursosService.tiposServicioRecursosActualizarRequerimiento(id, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["requisitos"] }),
  });
}

export function useEliminarRequisito() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => TiposServicioRecursosService.tiposServicioRecursosEliminarRequerimiento(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["requisitos"] }),
  });
}
