import { useEffect, useMemo } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Controller, FormProvider, type SubmitHandler, useForm } from "react-hook-form";
import {
    Button,
    Flex,
    Input,
    Text,
    VStack,
    Select,
    Spinner,
} from "@chakra-ui/react";

import { Field } from "@/components/ui/field";
import { DialogBody, DialogCloseTrigger, DialogContent, DialogFooter, DialogHeader, DialogRoot, DialogTitle } from "@/components/ui/dialog";
import { Checkbox } from "@/components/ui/checkbox";
import { ComboBox } from "@/components/ui/combobox";

import useCustomToast from "@/hooks/useCustomToast";

import { useZonas } from "@/hooks/planning/useZonas";
import { useServicios } from "@/hooks/planning/useServicios";
import { useDisponibilidad } from "@/hooks/planning/useDisponibilidad";
import { useCrearAsignacion } from "@/hooks/planning/useAsignaciones";
import { EstadoConfirmacion, EstadoValidacion } from "@/client";

// --- Tipos del formulario ---
type FormCrearAsignacion = {
    zona_id: string;
    tipo_servicio_id: string;
    fecha: string;       // YYYY-MM-DD
    hora_inicio: string; // HH:mm (se elige de los slots)
    forzar: boolean;
};

type Props = {
    isOpen: boolean;
    onClose: () => void;
    initialDate?: string;
    initialTime?: string;
    onCreated?: () => void;
};

export function CreateAssignmentModal({
    isOpen,
    onClose,
    initialDate,
    initialTime,
    onCreated,
}: Props) {
    const qc = useQueryClient();
    const { showSuccessToast, showErrorToast } = useCustomToast();

    // Datos base
    const { data: zonas = [], isLoading: loadingZonas } = useZonas();
    const { data: servicios = [], isLoading: loadingServicios } = useServicios();

    // RHF
    const methods = useForm<FormCrearAsignacion>({
        mode: "onBlur",
        criteriaMode: "all",
        defaultValues: {
            zona_id: "",
            tipo_servicio_id: "",
            fecha: initialDate ?? "",
            hora_inicio: initialTime ?? "",
            forzar: false,
        },
    });

    const {
        control,
        register,
        handleSubmit,
        watch,
        setValue,
        formState: { errors, isValid, isSubmitting },
    } = methods;

    const zona_id = watch("zona_id");
    const tipo_servicio_id = watch("tipo_servicio_id");
    const fecha = watch("fecha");

    // Disponibilidad dinámica (se habilita con zona+tipo+fecha)
    const { data: disp, refetch: refetchDisp, isFetching: loadingDisp } = useDisponibilidad({
        zonaId: zona_id,
        tipoServicioId: tipo_servicio_id,
        fecha,
    });

    const slots: { hora: string; estado: "valido" | "advertencia" }[] =
        useMemo(
            () =>
                disp?.disponibilidad?.map((b: any) => ({
                    hora: b.hora_inicio,
                    estado: b.estado,
                })) ?? [],
            [disp]
        );

    const duracion = disp?.duracion_minutos as number | undefined;

    // Mutación crear (usa tu hook que ya invalida caches)
    const crearAsignacion = useCrearAsignacion();

    // Si vienen valores iniciales por props, los fijamos al abrir
    useEffect(() => {
        if (!isOpen) return;
        if (initialDate) setValue("fecha", initialDate);
        if (initialTime) setValue("hora_inicio", initialTime);
    }, [isOpen, initialDate, initialTime, setValue]);

    const onSubmit: SubmitHandler<FormCrearAsignacion> = (data) => {
        if (!duracion) {
            showErrorToast("Primero consulta la disponibilidad y elige una hora.");
            return;
        }
        crearAsignacion.mutate(
            {
                body: {
                    zona_id: data.zona_id,
                    tipo_servicio_id: data.tipo_servicio_id,
                    fecha: data.fecha,
                    hora_inicio: data.hora_inicio,
                    duracion_total: duracion,
                    estado_validacion: EstadoValidacion.VALIDO,
                    estado_confirmacion: EstadoConfirmacion.PENDIENTE,
                },
                forzar: data.forzar,
            },
            {
                onSuccess: () => {
                    showSuccessToast("Asignación creada correctamente.");
                    qc.invalidateQueries({ queryKey: ["asignaciones"] });
                    onCreated?.();
                    onClose();
                },
                onError: (e: any) => {
                    showErrorToast(e?.message ?? "No se pudo crear la asignación.");
                },
            }
        );
    };

    const canConsultar = !!(zona_id && tipo_servicio_id && fecha);

    return (
        <DialogRoot size={{ base: "xs", md: "md" }} placement="center" open={isOpen} onOpenChange={({ open }) => (!open ? onClose() : undefined)}>
            <DialogContent>
                <FormProvider {...methods}>
                    <form onSubmit={handleSubmit(onSubmit)}>
                        <DialogHeader>
                            <DialogTitle>Nueva asignación</DialogTitle>
                        </DialogHeader>

                        <DialogBody>
                            <Text mb={4}>Selecciona zona, servicio y fecha. Luego consulta las horas disponibles.</Text>

                            <VStack align="stretch" gap={4}>
                                {/* Zona */}
                                <Field required invalid={!!errors.zona_id} errorText={errors.zona_id?.message} label="Zona">
                                    {loadingZonas ? (
                                        <Flex justify="center"><Spinner /></Flex>
                                    ) : (
                                        <ComboBox
                                            name="zona_id"
                                            label=""
                                            isRequired
                                            // mapeo al formato de tu ComboBox: { id, descripcion }
                                            options={zonas.map((z: any) => ({ id: z.id, descripcion: z.nombre }))}
                                        // RHF: el ComboBox ya usa name y form context
                                        />
                                    )}
                                </Field>

                                {/* Tipo de servicio */}
                                <Field required invalid={!!errors.tipo_servicio_id} errorText={errors.tipo_servicio_id?.message} label="Tipo de servicio">
                                    {loadingServicios ? (
                                        <Flex justify="center"><Spinner /></Flex>
                                    ) : (
                                        <ComboBox
                                            name="tipo_servicio_id"
                                            label=""
                                            isRequired
                                            options={servicios.map((s: any) => ({ id: s.id, descripcion: s.nombre }))}
                                        />
                                    )}
                                </Field>

                                {/* Fecha */}
                                <Field required invalid={!!errors.fecha} errorText={errors.fecha?.message} label="Fecha">
                                    <Input
                                        type="date"
                                        {...register("fecha", { required: "La fecha es obligatoria" })}
                                        placeholder="YYYY-MM-DD"
                                    />
                                </Field>

                                {/* Botón consultar disponibilidad */}
                                <Flex>
                                    <Button
                                        variant="outline"
                                        onClick={() => refetchDisp()}
                                        disabled={!canConsultar}
                                        loading={loadingDisp}
                                    >
                                        {canConsultar ? "Consultar / refrescar disponibilidad" : "Selecciona zona, servicio y fecha"}
                                    </Button>
                                </Flex>

                                {/* Hora (desde slots) */}
                                <Field
                                    required
                                    invalid={!!errors.hora_inicio}
                                    errorText={errors.hora_inicio?.message}
                                    label="Hora disponible"
                                >
                                    <select
                                        {...register("hora_inicio", { required: "Selecciona una hora" })}
                                        disabled={!slots.length}
                                        style={{
                                            width: "100%",
                                            padding: "8px 10px",
                                            borderRadius: "8px",
                                            border: "1px solid var(--chakra-colors-chakra-border-color, #E2E8F0)",
                                            background: "var(--chakra-colors-chakra-body-bg, #fff)",
                                        }}
                                    >
                                        <option value="" disabled selected={!slots.length}>
                                            {slots.length ? "Selecciona hora" : "No hay horas disponibles"}
                                        </option>

                                        {slots.map((s) => (
                                            <option key={s.hora} value={s.hora}>
                                                {s.hora}
                                                {s.estado === "advertencia" ? " (adv.)" : ""}
                                            </option>
                                        ))}
                                    </select>
                                </Field>




                                {/* Forzar */}
                                <Controller
                                    control={control}
                                    name="forzar"
                                    render={({ field }) => (
                                        <Field>
                                            <Checkbox
                                                checked={field.value}
                                                onCheckedChange={({ checked }) => field.onChange(!!checked)}
                                            >
                                                Forzar asignación (permitir advertencia/conflicto)
                                            </Checkbox>
                                        </Field>
                                    )}
                                />
                            </VStack>
                        </DialogBody>

                        <DialogFooter gap={2}>
                            <Button variant="subtle" colorPalette="gray" onClick={onClose} disabled={isSubmitting || crearAsignacion.isPending}>
                                Cancelar
                            </Button>
                            <Button
                                variant="solid"
                                type="submit"
                                disabled={!isValid || !duracion || crearAsignacion.isPending}
                                loading={isSubmitting || crearAsignacion.isPending}
                            >
                                Crear
                            </Button>
                        </DialogFooter>
                    </form>
                </FormProvider>
                <DialogCloseTrigger />
            </DialogContent>
        </DialogRoot>
    );
}
