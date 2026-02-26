from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://postgres:password@db:5432/flighttracker"
    redis_url: str = "redis://redis:6379/0"

    sendgrid_api_key: str = ""
    sendgrid_from_email: str = "alerts@flightalert.com"
    sendgrid_from_name: str = "Flight Alert"

    secret_key: str = "dev-secret-key"
    debug: bool = True
    poll_interval_seconds: int = 3600

    class Config:
        env_file = ".env"


settings = Settings()
