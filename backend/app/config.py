from functools import lru_cache

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class MissingSettingsError(RuntimeError):
    """Raised when required environment variables are missing or empty."""

    def __init__(self, names: list[str]):
        self.names = names
        super().__init__(
            "Missing required environment variable(s): " + ", ".join(names)
        )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = Field(min_length=1)
    JWT_SECRET: str = Field(min_length=1)
    S3_BUCKET: str = Field(min_length=1)
    AWS_REGION: str = Field(min_length=1)
    AWS_ACCESS_KEY_ID: str = Field(min_length=1)
    AWS_SECRET_ACCESS_KEY: str = Field(min_length=1)
    SITE_WHATSAPP_NUMBER: str = Field(min_length=1)
    SITE_EMAIL: str = Field(min_length=1)
    ADMIN_USERNAME: str = Field(min_length=1)
    ADMIN_PASSWORD: str = Field(min_length=1)
    CORS_ORIGINS: str = Field(min_length=1)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


def load_settings() -> Settings:
    """Load settings, raising MissingSettingsError that names every missing variable."""
    try:
        return Settings()
    except ValidationError as exc:
        names: list[str] = []
        for err in exc.errors():
            if err["type"] in ("missing", "string_too_short") and err["loc"]:
                name = str(err["loc"][0])
                if name not in names:
                    names.append(name)
        if names:
            raise MissingSettingsError(names) from exc
        raise


@lru_cache
def get_settings() -> Settings:
    return load_settings()
