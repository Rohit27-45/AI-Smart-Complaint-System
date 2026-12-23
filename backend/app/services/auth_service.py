
from fastapi import HTTPException, status
from pymongo.errors import DuplicateKeyError

from app.database.mongodb import users_collection
from app.schemas.user_schema import UserRegister
from app.models.user_model import create_user_document
from app.core.security import hash_password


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
