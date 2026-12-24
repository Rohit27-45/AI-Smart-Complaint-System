
import re

from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError
from pydantic import ValidationError

from app.database.mongodb import complaints_collection

from app.schemas.complaint_schema import (
    ComplaintStatus,
    ComplaintStatusUpdate,
    ComplaintResponse,
)

from app.services.complaint_service import (
    serialize_complaint,
    build_complaint_access_filter,
)


# ==================================================
# 1. ALLOWED STATUS TRANSITIONS
# ==================================================

ALLOWED_TRANSITIONS = {
    ComplaintStatus.SUBMITTED: {
        ComplaintStatus.ASSIGNED,
        ComplaintStatus.REJECTED,
    },

    ComplaintStatus.ASSIGNED: {
        ComplaintStatus.IN_PROGRESS,
        ComplaintStatus.REJECTED,
    },

    ComplaintStatus.IN_PROGRESS: {
        ComplaintStatus.RESOLVED,
    },

    ComplaintStatus.RESOLVED: {
        ComplaintStatus.CLOSED,
    },

    ComplaintStatus.CLOSED: set(),

    ComplaintStatus.REJECTED: set(),
}


# ==================================================
# 2. ROLE-BASED STATUS PERMISSIONS
# ==================================================

OFFICER_ALLOWED_STATUSES = {
    ComplaintStatus.IN_PROGRESS,
    ComplaintStatus.RESOLVED,
}

ADMIN_ALLOWED_STATUSES = {
    ComplaintStatus.IN_PROGRESS,
    ComplaintStatus.RESOLVED,
    ComplaintStatus.CLOSED,
    ComplaintStatus.REJECTED,
}


# ==================================================
# 3. VALIDATE STATUS UPDATE
# ==================================================

def validate_status_transition(
    current_status: ComplaintStatus,
    new_status: ComplaintStatus,
    role: str,
    remarks: str | None,
):

    if role not in ("officer", "admin"):

        raise HTTPException(
            status_code=403,
            detail="You cannot update complaint status",
        )

    # Assignment must use the future assignment service.

    if new_status == ComplaintStatus.ASSIGNED:

        raise HTTPException(
            status_code=409,
            detail=(
                "Complaint assignment must be performed "
                "through the assignment service"
            ),
        )

    allowed_statuses = (
        OFFICER_ALLOWED_STATUSES
        if role == "officer"
        else ADMIN_ALLOWED_STATUSES
    )

    if new_status not in allowed_statuses:

        raise HTTPException(
            status_code=403,
            detail=(
                "Your role cannot perform "
                "this status update"
            ),
        )

    if new_status == current_status:

        raise HTTPException(
            status_code=409,
            detail="Complaint already has this status",
        )

    if new_status not in ALLOWED_TRANSITIONS.get(
        current_status, set()
    ):

        raise HTTPException(
            status_code=409,
            detail=(
                f"Invalid status transition from "
                f"{current_status.value} "
                f"to {new_status.value}"
            ),
        )

    if new_status in {
        ComplaintStatus.RESOLVED,
        ComplaintStatus.REJECTED,
    }:

        if not remarks or len(remarks.strip()) < 5:

            raise HTTPException(
                status_code=422,
                detail=(
                    "Remarks are required when "
                    "resolving or rejecting a complaint"
                ),
            )


# ==================================================
# 4. UPDATE COMPLAINT STATUS
# ==================================================

def update_complaint_status(
    complaint_id: str,
    status_data: ComplaintStatusUpdate,
    current_user: dict,
    *,
    complaint_collection=None,
) -> ComplaintResponse:

    if complaint_collection is None:
        complaint_collection = complaints_collection

    # Verify authenticated user and build access filter.

    query = build_complaint_access_filter(
        current_user
    )

    role = current_user.get("role")

    if role not in ("officer", "admin"):

        raise HTTPException(
            status_code=403,
            detail="You cannot update complaint status",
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

        # Retrieve only an accessible complaint.

        document = complaint_collection.find_one(
            query
        )

        if document is None:

            raise HTTPException(
                status_code=404,
                detail="Complaint not found",
            )

        current_status = ComplaintStatus(
            document["status"]
        )

        new_status = status_data.status

        remarks = status_data.remarks

        validate_status_transition(
            current_status=current_status,
            new_status=new_status,
            role=role,
            remarks=remarks,
        )

        # Prevent inconsistent assignment states.

        if new_status in {
            ComplaintStatus.IN_PROGRESS,
            ComplaintStatus.RESOLVED,
        }:

            assigned_officer = document.get(
                "assigned_officer_id"
            )

            if not isinstance(
                assigned_officer, ObjectId
            ):

                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Complaint must have an assigned "
                        "officer before processing"
                    ),
                )

        now = datetime.now(timezone.utc)

        # Prepare fields to update.

        update_fields = {
            "status": new_status.value,
            "updated_at": now,
        }

        if new_status == ComplaintStatus.RESOLVED:

            update_fields["resolution_remarks"] = remarks

            update_fields["resolved_at"] = now

        if new_status == ComplaintStatus.CLOSED:

            update_fields["closed_at"] = now

        # Create a new history entry.

        history_entry = {
            "from_status": current_status.value,
            "to_status": new_status.value,
            "changed_by": ObjectId(
                current_user["id"]
            ),
            "remarks": remarks,
            "changed_at": now,
        }

        # Include original status and assignment
        # in the update filter for concurrency protection.

        update_query = {
            **query,
            "_id": document["_id"],
            "status": current_status.value,
            "assigned_officer_id": document.get(
                "assigned_officer_id"
            ),
        }

        # Update fields and append history atomically.

        updated_document = (
            complaint_collection.find_one_and_update(
                update_query,
                {
                    "$set": update_fields,
                    "$push": {
                        "status_history": history_entry,
                    },
                },
                return_document=ReturnDocument.AFTER,
            )
        )

        if updated_document is None:

            raise HTTPException(
                status_code=409,
                detail=(
                    "Complaint was modified by another "
                    "request. Refresh and try again."
                ),
            )

        return serialize_complaint(
            updated_document
        )

    except PyMongoError as error:

        raise HTTPException(
            status_code=503,
            detail=(
                "Complaint database is "
                "temporarily unavailable"
            ),
        ) from error

    except (
        ValidationError,
        ValueError,
        KeyError,
        TypeError,
    ) as error:

        raise HTTPException(
            status_code=500,
            detail="Unable to process complaint status",
        ) from error
