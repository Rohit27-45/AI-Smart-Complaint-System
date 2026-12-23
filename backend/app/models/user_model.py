
from datetime import datetime, timezone
from typing import Literal


def create_user_document(
    name: str,
    email: str,
    password_hash: str,
    role: Literal["citizen", "officer", "admin"] = "citizen"
) -> dict:

    current_time = datetime.now(timezone.utc)

    return {
        "name": name.strip(),
        "email": email.strip().lower(),
        "password_hash": password_hash,
        "role": role,
        "is_active": True,
        "created_at": current_time,
        "updated_at": current_time
    }
