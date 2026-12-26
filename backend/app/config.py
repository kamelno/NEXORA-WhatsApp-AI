
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "NEXORA WhatsApp AI"
    environment: str = "development"
    database_url: str = "sqlite:///./nexora.db"
    business_name: str = "NEXORA Demo Business"
    business_type: str = "generic"
    business_description: str = "A demo business that sells products and provides services."
    business_hours: str = "Daily, 10:00–22:00"
    business_phone: str = ""
    business_address: str = ""
    currency: str = "EGP"
    ai_provider: str = "gemini"  # gemini | mock
    ai_api_key: str = ""
    ai_model: str = "gpt-4o-mini"
    anthropic_model: str = "claude-haiku-5-5"
    business_timezone: str = "Africa/Cairo"
    dashboard_password: str = ""
    whatsapp_verify_token: str = "change-me"
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_app_secret: str = ""
    graph_api_version: str = "v23.0"
    n8n_webhook_url: str = ""
    google_sheets_webhook_url: str = ""
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
