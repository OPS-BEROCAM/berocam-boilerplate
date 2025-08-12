import { createRoute, useNavigate } from "@tanstack/react-router";
import { useDisclosure } from "@chakra-ui/react";
import { useEffect, useRef } from "react";
import { CreateAssignmentModal } from "@/components/planning/CreateAssignmentModal";
import { DominioLayoutRoute } from "../_layout";

export const DominioPlanningNewRoute = createRoute({
    path: "/planning/new",
    getParentRoute: () => DominioLayoutRoute,
    component: NewAssignmentEntry,
});

function NewAssignmentEntry() {
    const navigate = useNavigate();
    const { dominio } = DominioPlanningNewRoute.useParams();
    const search = DominioPlanningNewRoute.useSearch() as { fecha?: string; hora?: string };

    const modal = useDisclosure(); // en Chakra v3 no existe defaultIsOpen tipado

    const wasOpen = useRef(false); // para saber si el modal se abrió antes
    
    // abre el modal al montar
    useEffect(() => {
        modal.onOpen();
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    // al cerrar, vuelve al home del dominio
    useEffect(() => {
        if (modal.open) {
            wasOpen.current = true;
        } else if (wasOpen.current) {
            navigate({ to: "/$dominio/", params: { dominio } });
        }
    }, [modal.open, navigate, dominio]);

    return (
        <CreateAssignmentModal
            isOpen={modal.open}
            onClose={modal.onClose}
            initialDate={search.fecha}
            initialTime={search.hora}
            onCreated={() => navigate({ to: "/$dominio/", params: { dominio } })}
        />
    );
}
