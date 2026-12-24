
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    Query,
    status,
)

from app.core.dependencies import (
    require_roles,
)

from app.schemas.complaint_schema import (
    ComplaintCreate,
    ComplaintResponse,
    ComplaintListResponse,
    ComplaintStatus,
    ComplaintCategory,
    ComplaintPriority,
    ComplaintStatusUpdate,
)

from app.services.complaint_service import (
    submit_complaint,
    get_my_complaints,
    get_complaints,
    get_complaint_by_id,
)
from app.services.complaint_status_service import (
    update_complaint_status,
)


router = APIRouter(
    prefix="/complaints",
    tags=["Complaints"],
)


# ==================================================
# 1. SUBMIT NEW COMPLAINT
# ==================================================

@router.post(
    "/",
    response_model=ComplaintResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new complaint",
    description=(
        "Allows an authenticated citizen to submit "
        "a complaint and receive a unique tracking ID."
    ),
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Access forbidden"},
        409: {"description": "Complaint ID conflict"},
        500: {"description": "Internal server error"},
        503: {"description": "Database temporarily unavailable"},
    },
)
def create_complaint(
    complaint_data: ComplaintCreate,
    current_user: dict = Depends(
        require_roles("citizen")
    ),
) -> ComplaintResponse:

    return submit_complaint(
        complaint_data=complaint_data,
        current_user=current_user,
    )


# ==================================================
# 2. GET MY COMPLAINTS
# ==================================================

@router.get(
    "/my",
    response_model=ComplaintListResponse,
    summary="Get my complaints",
    description=(
        "Allows citizens to retrieve their own complaints "
        "with pagination, filtering and sorting."
    ),
)
def retrieve_my_complaints(
    page: int = Query(
        default=1,
        ge=1,
        le=1_000_000,
    ),
    limit: int = Query(
        default=10,
        ge=1,
        le=100,
    ),
    complaint_status: ComplaintStatus | None = Query(
        default=None,
        alias="status",
    ),
    category: ComplaintCategory | None = Query(
        default=None,
    ),
    priority: ComplaintPriority | None = Query(
        default=None,
    ),
    sort_order: Literal["newest", "oldest"] = Query(
        default="newest",
    ),
    current_user: dict = Depends(
        require_roles("citizen")
    ),
) -> ComplaintListResponse:

    return get_my_complaints(
        current_user=current_user,
        page=page,
        limit=limit,
        complaint_status=complaint_status,
        category=category,
        priority=priority,
        sort_order=sort_order,
    )


# ==================================================
# 3. GET COMPLAINTS BASED ON USER ROLE
# ==================================================

@router.get(
    "/",
    response_model=ComplaintListResponse,
    summary="Get complaints based on user role",
    description=(
        "Citizens can view their own complaints, "
        "officers can view assigned complaints, "
        "and administrators can view all complaints."
    ),
)
def retrieve_complaints(
    page: int = Query(
        default=1,
        ge=1,
        le=1_000_000,
    ),
    limit: int = Query(
        default=10,
        ge=1,
        le=100,
    ),
    complaint_status: ComplaintStatus | None = Query(
        default=None,
        alias="status",
    ),
    category: ComplaintCategory | None = Query(
        default=None,
    ),
    priority: ComplaintPriority | None = Query(
        default=None,
    ),
    sort_order: Literal["newest", "oldest"] = Query(
        default="newest",
    ),
    current_user: dict = Depends(
        require_roles(
            "citizen",
            "officer",
            "admin",
        )
    ),
) -> ComplaintListResponse:

    return get_complaints(
        current_user=current_user,
        page=page,
        limit=limit,
        complaint_status=complaint_status,
        category=category,
        priority=priority,
        sort_order=sort_order,
    )


# ==================================================
# 4. GET INDIVIDUAL COMPLAINT BY TRACKING ID
# ==================================================

@router.get(
    "/{complaint_id}",
    response_model=ComplaintResponse,
    summary="Get complaint by tracking ID",
    description=(
        "Retrieves an individual complaint based on "
        "its tracking ID and the user's access permissions."
    ),
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Access forbidden"},
        404: {"description": "Complaint not found"},
        422: {"description": "Invalid complaint ID format"},
        503: {"description": "Database temporarily unavailable"},
    },
)
def retrieve_complaint_by_id(
    complaint_id: str,
    current_user: dict = Depends(
        require_roles(
            "citizen",
            "officer",
            "admin",
        )
    ),
) -> ComplaintResponse:

    return get_complaint_by_id(
        complaint_id=complaint_id,
        current_user=current_user,
    )

# ==================================================
# 5. UPDATE COMPLAINT STATUS
# ==================================================

@router.patch(
    "/{complaint_id}/status",
    response_model=ComplaintResponse,
    status_code=status.HTTP_200_OK,
    summary="Update complaint status",
    description=(
        "Allows authorized officers and administrators "
        "to update complaint status, validate transitions "
        "and maintain status history."
    ),
    responses={
        401: {"description": "Authentication required"},
        403: {"description": "Access forbidden"},
        404: {"description": "Complaint not found"},
        409: {"description": "Invalid or conflicting status update"},
        422: {"description": "Invalid request data"},
        500: {"description": "Internal server error"},
        503: {"description": "Database temporarily unavailable"},
    },
)
def change_complaint_status(
    complaint_id: str,
    status_data: ComplaintStatusUpdate,
    current_user: dict = Depends(
        require_roles(
            "officer",
            "admin",
        )
    ),
) -> ComplaintResponse:

    return update_complaint_status(
        complaint_id=complaint_id,
        status_data=status_data,
        current_user=current_user,
)