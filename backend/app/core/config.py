from __future__ import annotations
import secrets
import warnings
from pathlib import Path
from typing import Annotated, Any, Literal, Dict, Optional

from pydantic import (
    AnyUrl,
    BeforeValidator,
    EmailStr,
    Field,
    HttpUrl,
    computed_field,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing_extensions import Self


# -----------------------------
# Parsers auxiliares
# -----------------------------
def parse_cors(v: Any) -> list[str] | str:
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",")]
    elif isinstance(v, (list, str)):
        return v
    raise ValueError(v)

def parse_topics_env(v: Any) -> Dict[str, bool]:
    """
    Admite:
      - Cadena estilo: "+tools,+llm,-ctx_full"
      - Dict JSON: {"tools": true, "ctx_full": false}
      - Lista: ["+tools", "-ctx_full"]
    """
    topics: Dict[str, bool] = {}
    if v is None:
        return topics

    if isinstance(v, dict):
        return {str(k): bool(vv) for k, vv in v.items()}

    if isinstance(v, list):
        for raw in v:
            if not raw:
                continue
            s = str(raw).strip()
            if not s:
                continue
            enabled = True
            name = s
            if s[0] in {"+", "-"}:
                enabled = s[0] == "+"
                name = s[1:]
            if name:
                topics[name] = enabled
        return topics

    s = str(v).strip()
    if not s:
        return topics
    for raw in s.split(","):
        raw = raw.strip()
        if not raw:
            continue
        enabled = True
        name = raw
        if raw[0] in {"+", "-"}:
            enabled = raw[0] == "+"
            name = raw[1:]
        if name:
            topics[name] = enabled
    return topics

ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Usa el .env de la raíz del repo con ruta absoluta.
        env_file=str(ROOT_ENV_FILE),
        env_ignore_empty=True,
        extra="ignore",
    )

    # -----------------------------
    # Core app
    # -----------------------------
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = secrets.token_urlsafe(32)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8
    BACKEND_URL: str = "http://localhost:8000"
    FRONTEND_HOST: str = "http://localhost:5173"
    ENVIRONMENT: Literal["local", "staging", "production"] = "local"
    USE_REACT_BUILD: bool = True
    GENERATE_OPEN_API: bool = False
    BACKEND_CORS_ORIGINS: Annotated[list[AnyUrl] | str, BeforeValidator(parse_cors)] = []
    CRON_SECRET: str = Field(default="", env="CRON_SECRET")
    CRON_DOMINIO: Optional[str] = Field(default=None, env="CRON_DOMINIO")
    CRON_ENDPOINT_URL: Optional[str] = Field(default=None, env="CRON_ENDPOINT_URL")
    DEBUG_EMAIL_COPY: Optional[str] = Field(default=None, env="DEBUG_EMAIL_COPY")
    QR_MARGIN_BEFORE_MINUTES: int = Field(default=None, env="QR_MARGIN_BEFORE_MINUTES")  # 24 horas antes
    QR_MARGIN_AFTER_MINUTES: int = Field(default=None, env="QR_MARGIN_AFTER_MINUTES")     # 30 minutos después
    AZURE_STORAGE_CONECTION: str = Field(default=None, env="AZURE_STORAGE_CONECTION")  # 24 horas antes
    AZURE_STORAGE_PUBLIC_CONTAINER: int = Field(default=None, env="AZURE_STORAGE_PUBLIC_CONTAINER")     # 30 minutos después
    @computed_field  # type: ignore[prop-decorator]
    @property
    def all_cors_origins(self) -> list[str]:
        return [str(origin).rstrip("/") for origin in self.BACKEND_CORS_ORIGINS] + [self.FRONTEND_HOST]

    PROJECT_NAME: str
    SENTRY_DSN: HttpUrl | None = None

    # -----------------------------
    # SQL Server
    # -----------------------------
    SQLSERVER_SERVER: str
    SQLSERVER_PORT: int = 1433
    SQLSERVER_USER: str
    SQLSERVER_PASSWORD: str = ""
    SQLSERVER_DATABASE: str = ""

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        import urllib.parse
        return (
            "mssql+pyodbc:///?odbc_connect="
            + urllib.parse.quote_plus(
                f"DRIVER=ODBC Driver 18 for SQL Server;"
                f"SERVER={self.SQLSERVER_SERVER},{self.SQLSERVER_PORT};"
                f"DATABASE={self.SQLSERVER_DATABASE};"
                f"UID={self.SQLSERVER_USER};"
                f"PWD={self.SQLSERVER_PASSWORD}"
            )
        )

    # -----------------------------
    # Azure OpenAI
    # -----------------------------
    AZURE_OPENAI_API_KEY: str = ""
    AZURE_OPENAI_API_KEY_2: str = ""
    AZURE_OPENAI_ENDPOINT: str = ""
    AZURE_OPENAI_DEPLOYMENT_NAME: str = ""
    AZURE_OPENAI_DEPLOYMENT_NAME_STRICT: str = ""
    AZURE_OPENAI_DEPLOYMENT_NAME_DEC: str = ""
    AZURE_OPENAI_API_VERSION: str = ""
    
    # -----------------------------
    # Azure Speech STT (SDK)
    # -----------------------------
    AZURE_SPEECH_KEY: Optional[str] = None
    AZURE_SPEECH_REGION: Optional[str] = None

    # -----------------------------
    # Langfuse
    # -----------------------------
    LANGFUSE_ENABLED: bool = False
    LANGFUSE_PUBLIC_KEY: str = ""
    LANGFUSE_SECRET_KEY: str = ""
    LANGFUSE_BASE_URL: str = "https://cloud.langfuse.com"
    LANGFUSE_TRACING_ENABLED: bool = True
    LANGFUSE_SAMPLE_RATE: float = Field(default=1.0, ge=0.0, le=1.0)
    LANGFUSE_TRACING_ENVIRONMENT: Optional[str] = None


    # -----------------------------
    # SMTP / Email
    # -----------------------------
    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None  
    SMTP_USER: str | None  
    SMTP_PASSWORD: str | None  = None
    EMAILS_FROM_EMAIL: EmailStr | None 
    EMAILS_FROM_NAME: EmailStr | None = None

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool((self.SMTP_HOST or self.MICROSOFT_CLIENT_SECRET) and self.EMAILS_FROM_EMAIL)

    EMAIL_TEST_USER: EmailStr = "test@example.com"
    FIRST_SUPERUSER: EmailStr
    FIRST_SUPERUSER_PASSWORD: str

    # -----------------------------
    # Microsoft OAuth
    # -----------------------------
    MICROSOFT_CLIENT_ID: str | None 
    MICROSOFT_CLIENT_SECRET: str | None 
    MICROSOFT_TENANT_ID: str | None
    # -----------------------------
    # Meta / WhatsApp
    # -----------------------------
    META_API_BASE_URL: str | None = "https://graph.facebook.com/v23.0"
    TOKEN_LOCAL: str | None = Field(default=None, env="token_local")
    META_HTTP_TIMEOUT_SECONDS: int = 20
    EMAIL_HTTP_TIMEOUT_SECONDS: int = 20
    SMTP_TIMEOUT_SECONDS: int = 20

    # -----------------------------
    # Azure Blob Storage
    # -----------------------------
    AZURE_STORAGE_ACCOUNT: str | None
    AZURE_STORAGE_KEY: str | None
    AZURE_STORAGE_CONTAINER: str = "data"
    AZURE_STORAGE_PUBLIC_CONTAINER: str = "public"
    AZURE_STORAGE_CONECTION  :str | None = None
    AZURE_QUEUE_URL: str | None = None
    AZURE_QUEUE_NAME: str = "agent-inbox"
    AZURE_POISON_QUEUE_NAME: str = "agent-inbox-poison"
    BATCH_GAP_SECONDS: int = 15
    WAKEUP_THROTTLE_SECONDS: int = 2
    # Prompt blocks:
    # - False (default): cache solo en memoria (sin persistir en cache_store).
    # - True: mantiene cache híbrida (memoria + DB) para prompt_blocks.
    PROMPT_BLOCKS_CACHE_PERSIST_TO_DB: bool = False
    LOCAL_MEDIA_DIR: str = ".dev_media"

    # -----------------------------
    # Logging (desde .env)
    # -----------------------------
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_JSON: bool = False                # 1 = formato JSON en vez de colores
    LOG_COLOR: bool = False               # 1 = usa colorlog para formato coloreado
    LOG_USE_ROOT: bool = False            # Opción B: el logger central gestiona handlers
    LOG_FILE: str | None  = None          # p.ej. "logs/app.log"
    LOG_PROMPTS_FILE: str | None = None   # p.ej. "logs/prompts.log"
    LOG_MAX_BYTES: int = 10_485_760       # 10MB
    LOG_BACKUPS: int = 5
    LOG_TRUNCATE_CHARS: int = 0          # 0 = sin límite (no truncar pretty logs)
    LOG_SILENCED_TOPICS: str| None 
    LOG_PRETTY_COLOR: bool = True
    
    # -----------------------------
    # Guardas de seguridad en despliegue
    # -----------------------------
    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.ENVIRONMENT == "local":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        self._check_default_secret("SQLSERVER_PASSWORD", self.SQLSERVER_PASSWORD)
        self._check_default_secret("FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD)
        return self


# instancia global de settings
settings = Settings()  # type: ignore
