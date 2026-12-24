
from datetime import datetime, timezone
from typing import Literal
from math import ceil
import re

from bson import ObjectId
from fastapi import HTTPException, status
from pymongo.errors import DuplicateKeyError, PyMongoError
from pydantic import ValidationError

from app.database.mongodb import (
    complaints_collection,
    counters_collection,
)

from app.schemas.complaint_schema import (
    ComplaintCreate,
    ComplaintResponse,
    ComplaintListResponse,
    ComplaintStatus,
    ComplaintCategory,
    ComplaintPriority,
)

from app.models.complaint_model import (
    create_complaint_document,
)

from app.utils.complaint_id_generator import (
    generate_complaint_id,
    ComplaintIDGenerationError,
)


# ==================================================
# 1. MONGODB VALUE SERIALIZATION
# ==================================================

def serialize_mongodb_value(value):

    if isinstance(value, ObjectId):
        return str(value)

    if isinstance(value, datetime):

        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)

        return value.astimezone(timezone.utc)

    if isinstance(value, list):
        return [
            serialize_mongodb_value(item)
            for item in value
        ]

    if isinstance(value, dict):
        return {
            key: serialize_mongodb_value(item)
            for key, item in value.items()
        }

    return value


# ==================================================
# 2. COMPLAINT RESPONSE SERIALIZATION
# ==================================================

def serialize_complaint(
    document: dict,
) -> ComplaintResponse:

    serialized = serialize_mongodb_value(document)

    if "_id" not in serialized:
        raise ValueError(
            "Complaint document ID is missing"
        )

    serialized["id"] = serialized.pop("_id")

    return ComplaintResponse.model_validate(
        serialized
    )


# ==================================================
# 3. COMPLAINT SUBMISSION SERVICE
# ==================================================

def submit_complaint(
    complaint_data: ComplaintCreate,
    current_user: dict,
    *,
    complaint_collection=None,
    counter_collection=None,
) -> ComplaintResponse:

    if complaint_collection is None:
        complaint_collection = complaints_collection

    if counter_collection is None:
        counter_collection = counters_collection

    if not isinstance(current_user, dict):

        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    user_id = current_user.get("id")

    if (
        not isinstance(user_id, str)
        or not ObjectId.is_valid(user_id)
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid authenticated user",
        )

    if current_user.get("role") != "citizen":

        raise HTTPException(
            status_code=403,
            detail="Only citizens can submit complaints",
        )

    try:

        complaint_id = generate_complaint_id(
            collection=counter_collection
        )

        complaint_document = create_complaint_document(
            complaint_data=complaint_data,
            user_id=user_id,
            complaint_id=complaint_id,
        )

        complaint_document["_id"] = ObjectId()

        response = serialize_complaint(
            complaint_document
        )

        result = complaint_collection.insert_one(
            complaint_document
        )

        if not result.acknowledged:

            raise HTTPException(
                status_code=503,
                detail=(
                    "Complaint submission "
                    "could not be confirmed"
                ),
            )

        return response

    except ComplaintIDGenerationError as error:

        raise HTTPException(
            status_code=503,
            detail="Unable to generate complaint ID",
        ) from error

    except DuplicateKeyError as error:

        raise HTTPException(
            status_code=409,
            detail=(
                "Complaint ID conflict. "
                "Please try again."
            ),
        ) from error

    except PyMongoError as error:

        raise HTTPException(
            status_code=503,
            detail=(
                "Complaint database is "
                "temporarily unavailable"
            ),
        ) from error

    except (ValidationError, ValueError) as error:

        raise HTTPException(
            status_code=500,
            detail="Unable to prepare complaint document",
        ) from error


# ==================================================
# 4. ROLE-BASED COMPLAINT ACCESS FILTER
# ==================================================

def build_complaint_access_filter(
    current_user: dict,
) -> dict:

    if not isinstance(current_user, dict):

        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    user_id = current_user.get("id")
    role = current_user.get("role")

    if (
        not isinstance(user_id, str)
        or not ObjectId.is_valid(user_id)
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid authenticated user",
        )

    object_id = ObjectId(user_id)

    if role == "citizen":

        return {
            "user_id": object_id
        }

    if role == "officer":

        return {
            "assigned_officer_id": object_id
        }

    if role == "admin":

        return {}

    raise HTTPException(
        status_code=403,
        detail="You do not have permission to access complaints",
    )


# ==================================================
# 5. RETRIEVE COMPLAINTS WITH PAGINATION
# ==================================================

def get_complaints(
    current_user: dict,
    page: int = 1,
    limit: int = 10,
    complaint_status: ComplaintStatus | None = None,
    category: ComplaintCategory | None = None,
    priority: ComplaintPriority | None = None,
    sort_order: Literal["newest", "oldest"] = "newest",
    *,
    complaint_collection=None,
) -> ComplaintListResponse:

    if complaint_collection is None:
        complaint_collection = complaints_collection

    # Defensive validation for direct service calls.

    if (
        type(page) is not int
        or page < 1
        or type(limit) is not int
        or not 1 <= limit <= 100
        or sort_order not in ("newest", "oldest")
    ):

        raise HTTPException(
            status_code=422,
            detail="Invalid pagination or sorting parameters",
        )

    # Apply role restrictions before querying MongoDB.

    query = build_complaint_access_filter(
        current_user
    )

    # Apply optional filters.

    if complaint_status is not None:
        query["status"] = complaint_status.value

    if category is not None:
        query["category"] = category.value

    if priority is not None:
        query["priority"] = priority.value

    # Calculate pagination.

    skip = (page - 1) * limit

    sort_direction = (
        -1 if sort_order == "newest" else 1
    )

    try:

        total = complaint_collection.count_documents(
            query
        )

        cursor = (
            complaint_collection
            .find(query)
            .sort([
                ("created_at", sort_direction),
                ("_id", sort_direction),
            ])
            .skip(skip)
            .limit(limit)
        )

        complaints = [
            serialize_complaint(document)
            for document in cursor
        ]

        total_pages = (
            ceil(total / limit)
            if total > 0
            else 0
        )

        return ComplaintListResponse(
            complaints=complaints,
            total=total,
            page=page,
            limit=limit,
            total_pages=total_pages,
        )

    except PyMongoError as error:

        raise HTTPException(
            status_code=503,
            detail=(
                "Complaint database is "
                "temporarily unavailable"
            ),
        ) from error

    except (ValidationError, ValueError) as error:

        raise HTTPException(
            status_code=500,
            detail="Unable to prepare complaint response",
        ) from error


# ==================================================
# 6. RETRIEVE CITIZEN'S OWN COMPLAINTS
# ==================================================

def get_my_complaints(
    current_user: dict,
    page: int = 1,
    limit: int = 10,
    complaint_status: ComplaintStatus | None = None,
    category: ComplaintCategory | None = None,
    priority: ComplaintPriority | None = None,
    sort_order: Literal["newest", "oldest"] = "newest",
    *,
    complaint_collection=None,
) -> ComplaintListResponse:

    if not isinstance(current_user, dict):

        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    if current_user.get("role") != "citizen":

        raise HTTPException(
            status_code=403,
            detail="Only citizens can access this endpoint",
        )

    return get_complaints(
        current_user=current_user,
        page=page,
        limit=limit,
        complaint_status=complaint_status,
        category=category,
        priority=priority,
        sort_order=sort_order,
        complaint_collection=complaint_collection,
    )


# ==================================================
# 7. RETRIEVE INDIVIDUAL COMPLAINT
# ==================================================

def get_complaint_by_id(
    complaint_id: str,
    current_user: dict,
    *,
    complaint_collection=None,
) -> ComplaintResponse:

    if complaint_collection is None:
        complaint_collection = complaints_collection

    query = build_complaint_access_filter(
        current_user
    )

    if (
        not isinstance(complaint_id, str)
        or not re.fullmatch(
            r"CMP-[0-9]{4}-[0-9]{6,}",
            complaint_id,
        )
    ):

        raise HTTPException(
            status_code=422,
            detail="Invalid complaint ID format",
        )

    query["complaint_id"] = complaint_id

    try:

        document = complaint_collection.find_one(
            query
        )

        if document is None:

            raise HTTPException(
                status_code=404,
                detail="Complaint not found",
            )

        return serialize_complaint(document)

    except PyMongoError as error:

        raise HTTPException(
            status_code=503,
            detail=(
                "Complaint database is "
                "temporarily unavailable"
            ),
        ) from error

    except (ValidationError, ValueError) as error:

        raise HTTPException(
            status_code=500,
            detail="Unable to prepare complaint response",
        ) from error
