from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    database_url: str = 'sqlite:///./soniq.db'
    redis_url: str = 'redis://localhost:6379/0'
    storage_dir: str = '/data'
    api_key: str = ''
    max_upload_mb: int = 250
    max_audio_duration_seconds: int = 900

settings = Settings()
