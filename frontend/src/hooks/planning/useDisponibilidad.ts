import { useQuery } from "@tanstack/react-query";
import { DisponibilidadService } from "@/client/services/DisponibilidadService";

export function useDisponibilidad(params: { zonaId?: string; tipoServicioId?: string; fecha?: string }) {
  const enabled = !!(params.zonaId && params.tipoServicioId && params.fecha);
  return useQuery({
    queryKey: ["disponibilidad", params],
    enabled,
    queryFn: () =>
      DisponibilidadService.disponibilidadConsultarDisponibilidad(
        params.zonaId!,
        params.tipoServicioId!,
        Number(params.fecha!)
      ),
  });
}
