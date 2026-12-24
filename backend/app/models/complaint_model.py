
from datetime import datetime, timezone

from bson import ObjectId

from app.schemas.complaint_schema import (
    ComplaintCreate,
    ComplaintStatus
)


def create_complaint_document(
    complaint_data: ComplaintCreate,
    user_id: str,
    complaint_id: str
) -> dict:

    # Validate and convert the citizen's ID
    if not isinstance(user_id, str) or not ObjectId.is_valid(user_id):
        raise ValueError("Invalid user ID")

    citizen_id = ObjectId(user_id)

    # Generate current UTC timestamp
    now = datetime.now(timezone.utc)

    # Prepare the complaint document
    complaint_document = {

        "complaint_id": complaint_id,

        "user_id": citizen_id,

        "title": complaint_data.title,

        "description": complaint_data.description,

        "location": complaint_data.location,

        # AI classification fields

        "category": None,

        "priority": None,

        "ai_processed": False,

        "category_confidence": None,

        "priority_confidence": None,

        # Complaint status

        "status": ComplaintStatus.SUBMITTED.value,

        # Assignment fields

        "department_id": None,

        "assigned_officer_id": None,

        # Resolution information

        "resolution_remarks": None,

        # Initial status history

        "status_history": [
            {
                "from_status": None,

                "to_status": ComplaintStatus.SUBMITTED.value,

                "changed_by": citizen_id,

                "remarks": "Complaint submitted",

                "changed_at": now
            }
        ],

        # Timestamps

        "created_at": now,

        "updated_at": now,

        "resolved_at": None,

        "closed_at": None
    }

    return complaint_document
