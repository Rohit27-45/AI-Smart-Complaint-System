
from datetime import datetime, timezone

from bson import ObjectId, BSON

from app.schemas.complaint_schema import ComplaintCreate

from app.models.complaint_model import (
    create_complaint_document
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


# Sample complaint data

complaint_data = ComplaintCreate(
    title="Water pipeline leakage",
    description=(
        "Water has been leaking from a damaged "
        "pipeline for the past two days."
    ),
    location="Mangalore, Karnataka"
)

user_id = "694c00000000000000000002"

complaint_id = "CMP-2026-000001"


def get_document():

    return create_complaint_document(
        complaint_data=complaint_data,
        user_id=user_id,
        complaint_id=complaint_id
    )


# Test 1: Document creation

def test_document_creation():

    document = get_document()

    assert isinstance(document, dict)


# Test 2: Complete document structure

def test_document_structure():

    document = get_document()

    expected_fields = {
        "complaint_id",
        "user_id",
        "title",
        "description",
        "location",
        "category",
        "priority",
        "status",
        "department_id",
        "assigned_officer_id",
        "ai_processed",
        "category_confidence",
        "priority_confidence",
        "resolution_remarks",
        "status_history",
        "created_at",
        "updated_at",
        "resolved_at",
        "closed_at"
    }

    assert set(document.keys()) == expected_fields


# Test 3: Complaint ID

def test_complaint_id():

    document = get_document()

    assert document["complaint_id"] == complaint_id


# Test 4: User ID conversion

def test_user_id():

    document = get_document()

    assert isinstance(document["user_id"], ObjectId)

    assert str(document["user_id"]) == user_id


# Test 5: Invalid user ID

def test_invalid_user_id():

    invalid_ids = [
        "invalid-user-id",
        "",
        None,
        12345
    ]

    for invalid_id in invalid_ids:

        try:

            create_complaint_document(
                complaint_data=complaint_data,
                user_id=invalid_id,
                complaint_id=complaint_id
            )

        except ValueError as error:

            assert str(error) == "Invalid user ID"

        else:

            raise AssertionError(
                "Invalid user ID was accepted"
            )


# Test 6: Complaint information

def test_complaint_information():

    document = get_document()

    assert document["title"] == complaint_data.title

    assert (
        document["description"]
        == complaint_data.description
    )

    assert document["location"] == complaint_data.location


# Test 7: Initial complaint status

def test_initial_status():

    document = get_document()

    assert document["status"] == "submitted"

    assert type(document["status"]) is str


# Test 8: AI processing defaults

def test_ai_defaults():

    document = get_document()

    assert document["category"] is None

    assert document["priority"] is None

    assert document["ai_processed"] is False

    assert document["category_confidence"] is None

    assert document["priority_confidence"] is None


# Test 9: Assignment defaults

def test_assignment_defaults():

    document = get_document()

    assert document["department_id"] is None

    assert document["assigned_officer_id"] is None


# Test 10: Resolution defaults

def test_resolution_defaults():

    document = get_document()

    assert document["resolution_remarks"] is None

    assert document["resolved_at"] is None

    assert document["closed_at"] is None


# Test 11: Timestamp validation

def test_timestamps():

    before = datetime.now(timezone.utc)

    document = get_document()

    after = datetime.now(timezone.utc)

    assert isinstance(document["created_at"], datetime)

    assert isinstance(document["updated_at"], datetime)

    assert document["created_at"].tzinfo == timezone.utc

    assert document["updated_at"].tzinfo == timezone.utc

    assert document["created_at"] == document["updated_at"]

    assert before <= document["created_at"] <= after


# Test 12: Initial status history

def test_status_history():

    document = get_document()

    history = document["status_history"]

    assert isinstance(history, list)

    assert len(history) == 1

    first_entry = history[0]

    assert first_entry["from_status"] is None

    assert first_entry["to_status"] == "submitted"

    assert first_entry["changed_by"] == document["user_id"]

    assert first_entry["remarks"] == "Complaint submitted"

    assert first_entry["changed_at"] == document["created_at"]


# Test 13: Independent complaint documents

def test_independent_documents():

    document_one = get_document()

    document_two = get_document()

    document_one["status_history"][0]["remarks"] = "Modified"

    assert (
        document_two["status_history"][0]["remarks"]
        == "Complaint submitted"
    )

    assert document_one is not document_two


# Test 14: MongoDB ID handling

def test_mongodb_id():

    document = get_document()

    assert "_id" not in document


# Test 15: BSON compatibility

def test_bson_compatibility():

    document = get_document()

    encoded_document = BSON.encode(document)

    assert isinstance(encoded_document, bytes)

    decoded_document = BSON(encoded_document).decode()

    assert decoded_document["complaint_id"] == complaint_id

    assert decoded_document["user_id"] == ObjectId(user_id)

    assert decoded_document["status"] == "submitted"


# Execute all tests

tests = [
    ("Complaint document creation", test_document_creation),
    ("Complete document structure", test_document_structure),
    ("Complaint ID preserved", test_complaint_id),
    ("User ID converted to ObjectId", test_user_id),
    ("Invalid user IDs rejected", test_invalid_user_id),
    ("Complaint information preserved", test_complaint_information),
    ("Initial complaint status", test_initial_status),
    ("AI processing defaults", test_ai_defaults),
    ("Assignment defaults", test_assignment_defaults),
    ("Resolution defaults", test_resolution_defaults),
    ("UTC timestamp validation", test_timestamps),
    ("Initial status history", test_status_history),
    ("Independent complaint documents", test_independent_documents),
    ("MongoDB automatic ID handling", test_mongodb_id),
    ("MongoDB BSON compatibility", test_bson_compatibility)
]


if __name__ == "__main__":

    print("\nCOMPLAINT MODEL VALIDATION TESTS\n")

    for name, test_function in tests:

        run_test(name, test_function)

    print("\n" + "=" * 50)

    print(f"Total tests : {passed + failed}")
    print(f"Passed      : {passed}")
    print(f"Failed      : {failed}")

    print("=" * 50)

    if failed:
        raise SystemExit(1)
