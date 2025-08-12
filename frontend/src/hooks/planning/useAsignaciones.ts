import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AsignacionesService } from "@/client/services/AsignacionesService";

export function useAsignaciones() {
  return useQuery({
    queryKey: ["asignaciones"],
    queryFn: () => AsignacionesService.asignacionesListarAsignaciones(),
  });
}

export function useCrearAsignacion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ body, forzar }: { body: Parameters<typeof AsignacionesService.asignacionesCrearAsignacion>[0]; forzar?: boolean }) =>
      AsignacionesService.asignacionesCrearAsignacion(body, forzar),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["asignaciones"] });
      qc.invalidateQueries({ queryKey: ["disponibilidad"] });
    },
  });
}

export function useActualizarAsignacion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: Parameters<typeof AsignacionesService.asignacionesActualizarAsignacion>[1] }) =>
      AsignacionesService.asignacionesActualizarAsignacion(id, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["asignaciones"] }),
  });
}

export function useEliminarAsignacion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => AsignacionesService.asignacionesEliminarAsignacion(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["asignaciones"] }),
  });
}
