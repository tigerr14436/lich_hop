from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    app_name: str = "School Meeting Scheduler"
    database_url: str = "postgresql+psycopg://school:school_pw@localhost:5432/school_meeting"
    secret_key: str = "change-me-in-production"
    access_token_expire_minutes: int = 60
    cors_origins: str = "http://localhost:5173"
    timezone: str = "Asia/Ho_Chi_Minh"
    max_active_appointments_per_teacher: int = 2

    # --- Email / thông báo ---
    email_mode: str = "console"        # "console" = in ra terminal, "smtp" = gửi thật qua SMTP
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "no-reply@school.local"
    smtp_starttls: bool = False
    app_base_url: str = "http://localhost:5173"
    scheduler_enabled: bool = True     # job nền: gửi lại email lỗi + nhắc lịch trước 1 ngày
    reminder_hours_before: int = 24

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
