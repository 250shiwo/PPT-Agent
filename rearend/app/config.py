from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    db_user: str = "root"
    db_password: str = ""
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "pptagent"

    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    vlm_model: str = ""

    admin_password: str = "change-me"
    jwt_secret: str = "change-me-secret"

    upload_dir: str = "uploads"
    pptx_dir: str = "pptx_outputs"
    max_upload_mb: int = 20
    cors_origins: str = "http://localhost:5173"

    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings(_env_file=".env")


settings = get_settings()
