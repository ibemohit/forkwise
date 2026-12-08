from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    orders_enabled: bool = False
    database_url: str

    meta_app_secret: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str | None = None
    whatsapp_api_version: str = "v19.0"

    allowed_senders: str = ""
    agent_api_key: str = ""

    ollama_url: str = "http://localhost:11434/api/generate"
    ollama_model: str = "qwen3"


settings = Settings()
