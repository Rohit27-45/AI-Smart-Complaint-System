
from fastapi import HTTPException, status
from pymongo.errors import DuplicateKeyError

from app.database.mongodb import users_collection
from app.schemas.user_schema import UserRegister, UserLogin
from app.models.user_model import create_user_document
from app.core.security import hash_password, verify_password
from app.core.jwt_handler import create_access_token


def register_user(user: UserRegister) -> dict:

    email = user.email.strip().lower()

    existing_user = users_collection.find_one(
        {"email": email}
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered"
        )

    hashed_password = hash_password(user.password)

    user_document = create_user_document(
        name=user.name,
        email=email,
        password_hash=hashed_password,
        role="citizen"
    )

    try:
        result = users_collection.insert_one(
            user_document
        )

    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered"
        )

    return {
        "id": str(result.inserted_id),
        "name": user_document["name"],
        "email": user_document["email"],
        "role": user_document["role"]
    }

def login_user(user: UserLogin) -> dict:

    email = user.email.strip().lower()

    existing_user = users_collection.find_one(
        {"email": email}
    )

    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    if not verify_password(
        user.password,
        existing_user["password_hash"]
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    if not existing_user.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )

    access_token = create_access_token(
        str(existing_user["_id"])
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": str(existing_user["_id"]),
            "name": existing_user["name"],
            "email": existing_user["email"],
            "role": existing_user["role"]
        }
    }
