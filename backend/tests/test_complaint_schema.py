
from datetime import datetime, timezone

from pydantic import ValidationError

from app.schemas.complaint_schema import (
    ComplaintCategory,
    ComplaintPriority,
    ComplaintStatus,
    ComplaintCreate,
    ComplaintStatusHistory,
    ComplaintResponse,
    ComplaintStatusUpdate,
    ComplaintListResponse
)


passed = 0
failed = 0


def run_test(name, test_function):

    global passed, failed

    try:
        test_function()
        passed += 1
        print(f"[PASS] {name}")

    except Exception as error:
        failed += 1
        print(f"[FAIL] {name}: {error}")


def expect_validation_error(schema, data):

    try:
        schema(**data)

    except ValidationError:
        return

    raise AssertionError(
        "Expected validation error, but request was accepted"
    )


valid_data = {
    "title": "Water pipeline leakage",
    "description": (
        "Water has been leaking from a damaged pipeline "
        "for the past two days."
    ),
    "location": "Mangalore, Karnataka"
}


# Test 1: Valid complaint

def test_valid_complaint():

    complaint = ComplaintCreate(**valid_data)

    assert complaint.title == valid_data["title"]
    assert complaint.description == valid_data["description"]
    assert complaint.location == valid_data["location"]


# Test 2: Short title

def test_short_title():

    expect_validation_error(
        ComplaintCreate,
        {**valid_data, "title": "Leak"}
    )


# Test 3: Short description

def test_short_description():

    expect_validation_error(
        ComplaintCreate,
        {**valid_data, "description": "Water leakage"}
    )


# Test 4: Short location

def test_short_location():

    expect_validation_error(
        ComplaintCreate,
        {**valid_data, "location": "AB"}
    )


# Test 5: Missing required field

def test_missing_field():

    data = valid_data.copy()
    del data["location"]

    expect_validation_error(ComplaintCreate, data)


# Test 6: Unauthorized priority field

def test_extra_priority():

    expect_validation_error(
        ComplaintCreate,
        {**valid_data, "priority": "critical"}
    )


# Test 7: Unauthorized status field

def test_extra_status():

    expect_validation_error(
        ComplaintCreate,
        {**valid_data, "status": "resolved"}
    )


# Test 8: Unauthorized user ID

def test_extra_user_id():

    expect_validation_error(
        ComplaintCreate,
        {**valid_data, "user_id": "12345"}
    )


# Test 9: Whitespace removal

def test_whitespace_removal():

    complaint = ComplaintCreate(
        **{
            **valid_data,
            "title": "   Water leakage   "
        }
    )

    assert complaint.title == "Water leakage"


# Test 10: Whitespace-only title

def test_empty_title():

    expect_validation_error(
        ComplaintCreate,
        {**valid_data, "title": "          "}
    )


# Test 11: Maximum field lengths

def test_maximum_lengths():

    expect_validation_error(
        ComplaintCreate,
        {**valid_data, "title": "A" * 151}
    )

    expect_validation_error(
        ComplaintCreate,
        {**valid_data, "description": "A" * 2001}
    )

    expect_validation_error(
        ComplaintCreate,
        {**valid_data, "location": "A" * 251}
    )


# Test 12: Valid status update

def test_valid_status_update():

    update = ComplaintStatusUpdate(
        status="resolved",
        remarks="Pipeline repaired successfully"
    )

    assert update.status == ComplaintStatus.RESOLVED


# Test 13: Invalid status

def test_invalid_status():

    expect_validation_error(
        ComplaintStatusUpdate,
        {"status": "completed"}
    )


# Test 14: Invalid remarks

def test_invalid_remarks():

    expect_validation_error(
        ComplaintStatusUpdate,
        {"status": "resolved", "remarks": "OK"}
    )


# Test 15: Unauthorized status update field

def test_status_extra_field():

    expect_validation_error(
        ComplaintStatusUpdate,
        {
            "status": "resolved",
            "priority": "low"
        }
    )


# Sample response data

now = datetime.now(timezone.utc)

response_data = {
    "id": "694c00000000000000000001",
    "complaint_id": "CMP-2026-000001",
    "user_id": "694c00000000000000000002",
    **valid_data,
    "status": "submitted",
    "created_at": now,
    "updated_at": now
}


# Test 16: Valid complaint response

def test_valid_response():

    response = ComplaintResponse(**response_data)

    assert response.status == ComplaintStatus.SUBMITTED
    assert response.category is None
    assert response.priority is None
    assert response.ai_processed is False


# Test 17: Invalid confidence score

def test_invalid_confidence():

    expect_validation_error(
        ComplaintResponse,
        {
            **response_data,
            "category_confidence": 1.5
        }
    )

    expect_validation_error(
        ComplaintResponse,
        {
            **response_data,
            "priority_confidence": -0.1
        }
    )


# Test 18: Category and priority validation

def test_category_priority():

    response = ComplaintResponse(
        **{
            **response_data,
            "category": "water_supply",
            "priority": "high"
        }
    )

    assert response.category == ComplaintCategory.WATER_SUPPLY
    assert response.priority == ComplaintPriority.HIGH

    expect_validation_error(
        ComplaintResponse,
        {**response_data, "category": "invalid_category"}
    )

    expect_validation_error(
        ComplaintResponse,
        {**response_data, "priority": "urgent"}
    )


# Test 19: Status history

def test_status_history():

    history = ComplaintStatusHistory(
        from_status=None,
        to_status="submitted",
        changed_by=response_data["user_id"],
        remarks="Complaint submitted",
        changed_at=now
    )

    response = ComplaintResponse(
        **{
            **response_data,
            "status_history": [history]
        }
    )

    assert len(response.status_history) == 1

    assert (
        response.status_history[0].to_status
        == ComplaintStatus.SUBMITTED
    )


# Test 20: Pagination

def test_pagination():

    result = ComplaintListResponse(
        complaints=[ComplaintResponse(**response_data)],
        total=1,
        page=1,
        limit=10,
        total_pages=1
    )

    assert result.total == 1
    assert len(result.complaints) == 1

    expect_validation_error(
        ComplaintListResponse,
        {
            "complaints": [],
            "total": 0,
            "page": 0,
            "limit": 101,
            "total_pages": 0
        }
    )


# Execute all tests

tests = [
    ("Valid complaint submission", test_valid_complaint),
    ("Short title rejected", test_short_title),
    ("Short description rejected", test_short_description),
    ("Short location rejected", test_short_location),
    ("Missing required field rejected", test_missing_field),
    ("Unauthorized priority rejected", test_extra_priority),
    ("Unauthorized status rejected", test_extra_status),
    ("Unauthorized user ID rejected", test_extra_user_id),
    ("Whitespace removal", test_whitespace_removal),
    ("Whitespace-only title rejected", test_empty_title),
    ("Maximum field lengths enforced", test_maximum_lengths),
    ("Valid status update", test_valid_status_update),
    ("Invalid status rejected", test_invalid_status),
    ("Invalid remarks rejected", test_invalid_remarks),
    ("Unauthorized status update field rejected", test_status_extra_field),
    ("Valid complaint response", test_valid_response),
    ("Invalid confidence scores rejected", test_invalid_confidence),
    ("Category and priority validation", test_category_priority),
    ("Status history validation", test_status_history),
    ("Pagination validation", test_pagination)
]


print("\nCOMPLAINT SCHEMA VALIDATION TESTS\n")

for name, test_function in tests:
    run_test(name, test_function)


print("\n" + "=" * 50)
print(f"Total tests : {passed + failed}")
print(f"Passed      : {passed}")
print(f"Failed      : {failed}")
print("=" * 50)

if failed:
    raise SystemExit(1)
