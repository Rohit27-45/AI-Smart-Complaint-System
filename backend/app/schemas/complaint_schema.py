
from datetime import datetime
from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field
)


# Complaint Categories

class ComplaintCategory(str, Enum):

    WATER_SUPPLY = "water_supply"
    ELECTRICITY = "electricity"
    ROADS_INFRASTRUCTURE = "roads_infrastructure"
    WASTE_MANAGEMENT = "waste_management"
    DRAINAGE_SANITATION = "drainage_sanitation"
    PUBLIC_SAFETY = "public_safety"
    ENVIRONMENT = "environment"
    OTHERS = "others"


# Complaint Priority Levels

class ComplaintPriority(str, Enum):

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# Complaint Status

class ComplaintStatus(str, Enum):

    SUBMITTED = "submitted"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"
    REJECTED = "rejected"


# Complaint Submission Schema

class ComplaintCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    title: str = Field(
        min_length=5,
        max_length=150
    )

    description: str = Field(
        min_length=20,
        max_length=2000
    )

    location: str = Field(
        min_length=3,
        max_length=250
    )


# Complaint Status History Schema

class ComplaintStatusHistory(BaseModel):

    from_status: ComplaintStatus | None = None

    to_status: ComplaintStatus

    changed_by: str

    remarks: str | None = None

    changed_at: datetime


# Complaint Response Schema

class ComplaintResponse(BaseModel):

    id: str

    complaint_id: str

    user_id: str

    title: str

    description: str

    location: str

    category: ComplaintCategory | None = None

    priority: ComplaintPriority | None = None

    status: ComplaintStatus

    department_id: str | None = None

    assigned_officer_id: str | None = None

    ai_processed: bool = False

    category_confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0
    )

    priority_confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0
    )

    resolution_remarks: str | None = None

    status_history: list[ComplaintStatusHistory] = Field(
        default_factory=list
    )

    created_at: datetime

    updated_at: datetime

    resolved_at: datetime | None = None

    closed_at: datetime | None = None


# Complaint Status Update Schema

class ComplaintStatusUpdate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    status: ComplaintStatus

    remarks: str | None = Field(
        default=None,
        min_length=5,
        max_length=1000
    )


# Paginated Complaint List Response Schema

class ComplaintListResponse(BaseModel):

    complaints: list[ComplaintResponse]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    limit: int = Field(ge=1, le=100)

    total_pages: int = Field(ge=0)
