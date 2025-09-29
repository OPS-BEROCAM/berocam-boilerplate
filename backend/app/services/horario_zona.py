# app/services/horario_zona.py
from datetime import date, time
from typing import Optional, Tuple
from app.models.zona_geografica import ZonaGeografica

def horario_para_fecha(
    zona: ZonaGeografica,
    fecha: date,
    es_festivo: bool = False   
) -> Optional[Tuple[time, time]]:
    """
    Devuelve (inicio, fin) para la fecha dada según la configuración de la zona.
    Prioridad: festivo > domingo > sábado > L-V.
    None si la zona está cerrada ese día o falta información.
    """
    if es_festivo and zona.festivo_habil and zona.festivo_inicio and zona.festivo_fin:
        return zona.festivo_inicio, zona.festivo_fin

    wd = fecha.weekday()  # 0=Lunes ... 6=Domingo
    if wd == 6 and zona.domingo_habil and zona.domingo_inicio and zona.domingo_fin:
        return zona.domingo_inicio, zona.domingo_fin
    if wd == 5 and zona.sabado_habil and zona.sabado_inicio and zona.sabado_fin:
        return zona.sabado_inicio, zona.sabado_fin

    if zona.jornada_inicio and zona.jornada_fin and zona.jornada_inicio < zona.jornada_fin:
        return zona.jornada_inicio, zona.jornada_fin

    return None
