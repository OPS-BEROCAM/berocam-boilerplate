import logging

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from tenacity import after_log, before_log, retry, stop_after_attempt, wait_fixed

from app.core.db import engine  # Asegúrate de que `engine` viene de `sqlalchemy.create_engine`

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

max_tries = 60 * 5  # 5 minutes
wait_seconds = 1


@retry(
    stop=stop_after_attempt(max_tries),
    wait=wait_fixed(wait_seconds),
    before=before_log(logger, logging.INFO),
    after=after_log(logger, logging.WARN),
)
def init(db_engine: Engine) -> None:
    try:
        # Comprobar que la conexión a la base de datos funciona
        with Session(db_engine) as session:
            session.execute(select(1))
    except Exception as e:
        logger.error("Error al conectar con la base de datos", exc_info=e)
        raise


def main() -> None:
    logger.info("Inicializando servicio...")
    init(engine)
    logger.info("Servicio inicializado correctamente.")


if __name__ == "__main__":
    main()
