import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { RequisitosOpcionService } from "@/client/services/RequisitosOpcionService";

export function useRequisitosPorTipo(tipoServicioId?: string) {
  return useQuery({
    queryKey: ["requisitos", tipoServicioId],
    enabled: !!tipoServicioId,
    queryFn: () => RequisitosOpcionService.requisitosOpcionListarRequisitos(tipoServicioId!),
  });
}

export function useCrearRequisito() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Parameters<typeof RequisitosOpcionService.requisitosOpcionCrearRequisito>[0]) =>
      RequisitosOpcionService.requisitosOpcionCrearRequisito(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["requisitos"] }),
  });
}

export function useActualizarRequisito() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: Parameters<typeof RequisitosOpcionService.requisitosOpcionActualizarRequisito>[1] }) =>
      RequisitosOpcionService.requisitosOpcionActualizarRequisito(id, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["requisitos"] }),
  });
}

export function useEliminarRequisito() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => RequisitosOpcionService.requisitosOpcionEliminarRequisito(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["requisitos"] }),
  });
}
