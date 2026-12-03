from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    database_url: str = 'sqlite:///./soniq.db'
    redis_url: str = 'redis://localhost:6379/0'
    storage_dir: str = '/data'
    object_storage_backend: str = 'local'
    object_storage_endpoint_url: str = ''
    object_storage_bucket: str = ''
    object_storage_access_key_id: str = ''
    object_storage_secret_access_key: str = ''
    object_storage_region: str = 'auto'
    object_storage_presign_expires_seconds: int = 300
    api_key: str = ''
    max_upload_mb: int = 250
    max_audio_duration_seconds: int = 900
    separation_model: str = 'model_bs_roformer_ep_317_sdr_12.9755.ckpt'
    separation_model_dir: str = '/models'

settings = Settings()
