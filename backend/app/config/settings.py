
from dotenv import load_dotenv
import os

load_dotenv()


# MongoDB Configuration

MONGODB_URI = os.getenv("MONGODB_URI")
DATABASE_NAME = os.getenv("DATABASE_NAME")


# JWT Configuration

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")

JWT_ALGORITHM = os.getenv(
    "JWT_ALGORITHM", "HS256"
)

ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
)


# JWT Configuration Validation

if not JWT_SECRET_KEY:
    raise ValueError(
        "JWT_SECRET_KEY is missing from environment variables"
    )

if len(JWT_SECRET_KEY) < 32:
    raise ValueError(
        "JWT_SECRET_KEY must contain at least 32 characters"
    )

if JWT_ALGORITHM != "HS256":
    raise ValueError(
        "Only HS256 is supported"
    )

if ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
    raise ValueError(
        "Token expiration must be greater than zero"
    )
