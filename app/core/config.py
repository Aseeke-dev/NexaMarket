from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str
    MAIL_PASSWORD: str
    MAIL_USERNAME: str
    GOOGLE_CLIENT_ID: str
    GOOGLE_CLIENT_SECRET: str
    GOOGLE_REDIRECT_URI: str
    PAYSTACK_SECRET_KEY: str

    class Config:
        env_file = ".env"