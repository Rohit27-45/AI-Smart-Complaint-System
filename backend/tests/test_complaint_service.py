
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

from bson import ObjectId
from fastapi import HTTPException
from pymongo import ASCENDING
from pymongo.errors import ConnectionFailure

from app.database.mongodb import db
from app.schemas.complaint_schema import (
    ComplaintCreate,
    ComplaintResponse,
)
from app.services.complaint_service import (
    submit_complaint,
    serialize_complaint,
)
from app.utils.complaint_id_generator import (
    ComplaintIDGenerationError,
)


# ==========================================
# TEST CONFIGURATION
# ==========================================

test_id = uuid4().hex

complaint_collection_name = (
    f"test_complaints_{test_id}"
)

counter_collection_name = (
    f"test_counters_{test_id}"
)

test_complaints = db[complaint_collection_name]
test_counters = db[counter_collection_name]

citizen_id = str(ObjectId())

citizen = {
    "id": citizen_id,
    "name": "Test Citizen",
    "email": "citizen@example.com",
    "role": "citizen",
}

officer = {
    "id": str(ObjectId()),
    "role": "officer",
}

admin = {
    "id": str(ObjectId()),
    "role": "admin",
}

complaint_data = ComplaintCreate(
    title="Water leakage on main road",
    description=(
        "A damaged pipeline is causing continuous "
        "water leakage on the main road."
    ),
    location="Mangalore, Karnataka",
)

passed = 0
failed = 0


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def submit_test_complaint(user=citizen):

    return submit_complaint(
        complaint_data=complaint_data,
        current_user=user,
        complaint_collection=test_complaints,
        counter_collection=test_counters,
    )


def expect_http_error(function, expected_status):

    try:
        function()

    except HTTPException as error:

        assert error.status_code == expected_status, (
            f"Expected {expected_status}, "
            f"received {error.status_code}"
        )

    else:
        raise AssertionError(
            "Expected HTTPException was not raised"
        )


def run_test(name, function):

    global passed, failed

    try:
        function()

        passed += 1

        print(f"[PASS] {name}")

    except Exception as error:

        failed += 1

        print(
            f"[FAIL] {name}: "
            f"{type(error).__name__}: {error}"
        )


# ==========================================
# TEST 1: SUCCESSFUL SUBMISSION
# ==========================================

def test_successful_submission():

    response = submit_test_complaint()

    assert isinstance(response, ComplaintResponse)

    assert response.complaint_id.startswith("CMP-")

    assert response.title == complaint_data.title

    assert response.user_id == citizen_id


# ==========================================
# TEST 2: DATABASE INSERTION
# ==========================================

def test_database_insertion():

    response = submit_test_complaint()

    document = test_complaints.find_one(
        {"complaint_id": response.complaint_id}
    )

    assert document is not None

    assert document["_id"] == ObjectId(response.id)

    assert document["title"] == complaint_data.title

    assert (
        document["description"]
        == complaint_data.description
    )

    assert document["location"] == complaint_data.location


# ==========================================
# TEST 3: COMPLAINT ID FORMAT
# ==========================================

def test_complaint_id_format():

    response = submit_test_complaint()

    prefix, year, sequence = (
        response.complaint_id.split("-")
    )

    assert prefix == "CMP"

    assert year == str(
        datetime.now(timezone.utc).year
    )

    assert sequence.isdigit()

    assert len(sequence) >= 6


# ==========================================
# TEST 4: SEQUENTIAL COMPLAINT IDS
# ==========================================

def test_sequential_ids():

    first = submit_test_complaint()
    second = submit_test_complaint()

    first_sequence = int(
        first.complaint_id.split("-")[-1]
    )

    second_sequence = int(
        second.complaint_id.split("-")[-1]
    )

    assert second_sequence == first_sequence + 1


# ==========================================
# TEST 5: UNIQUE MONGODB IDS
# ==========================================

def test_unique_document_ids():

    first = submit_test_complaint()
    second = submit_test_complaint()

    assert first.id != second.id

    assert ObjectId.is_valid(first.id)

    assert ObjectId.is_valid(second.id)


# ==========================================
# TEST 6: COMPLAINT OWNERSHIP
# ==========================================

def test_complaint_ownership():

    response = submit_test_complaint()

    document = test_complaints.find_one(
        {"_id": ObjectId(response.id)}
    )

    assert document["user_id"] == ObjectId(citizen_id)

    assert response.user_id == citizen_id


# ==========================================
# TEST 7: INITIAL STATUS
# ==========================================

def test_initial_status():

    response = submit_test_complaint()

    assert response.status == "submitted"


# ==========================================
# TEST 8: AI DEFAULT VALUES
# ==========================================

def test_ai_defaults():

    response = submit_test_complaint()

    document = test_complaints.find_one(
        {"_id": ObjectId(response.id)}
    )

    assert document["category"] is None

    assert document["priority"] is None

    assert document["ai_processed"] is False

    assert document["category_confidence"] is None

    assert document["priority_confidence"] is None


# ==========================================
# TEST 9: ASSIGNMENT AND RESOLUTION DEFAULTS
# ==========================================

def test_assignment_defaults():

    response = submit_test_complaint()

    document = test_complaints.find_one(
        {"_id": ObjectId(response.id)}
    )

    assert document["department_id"] is None

    assert document["assigned_officer_id"] is None

    assert document["resolution_remarks"] is None

    assert document["resolved_at"] is None

    assert document["closed_at"] is None


# ==========================================
# TEST 10: STATUS HISTORY
# ==========================================

def test_status_history():

    response = submit_test_complaint()

    assert len(response.status_history) == 1

    history = response.status_history[0]

    assert history.from_status is None

    assert history.to_status == "submitted"

    assert history.changed_by == citizen_id

    assert history.remarks == "Complaint submitted"


# ==========================================
# TEST 11: UTC TIMESTAMPS
# ==========================================

def test_timestamps():

    response = submit_test_complaint()

    assert response.created_at.tzinfo is not None

    assert response.updated_at.tzinfo is not None

    assert (
        response.created_at
        == response.updated_at
    )

    assert (
        response.created_at.utcoffset().total_seconds()
        == 0
    )


# ==========================================
# TEST 12: RESPONSE SERIALIZATION
# ==========================================

def test_response_serialization():

    response = submit_test_complaint()

    document = test_complaints.find_one(
        {"_id": ObjectId(response.id)}
    )

    serialized = serialize_complaint(document)

    json_data = serialized.model_dump(mode="json")

    assert isinstance(json_data["id"], str)

    assert isinstance(json_data["user_id"], str)

    assert isinstance(json_data["created_at"], str)

    assert isinstance(
        json_data["status_history"][0]["changed_by"],
        str,
    )

    assert serialized.created_at.tzinfo is not None

    assert "_id" not in json_data


# ==========================================
# TEST 13: OFFICER ACCESS DENIED
# ==========================================

def test_officer_rejected():

    expect_http_error(
        lambda: submit_test_complaint(officer),
        403,
    )


# ==========================================
# TEST 14: ADMIN ACCESS DENIED
# ==========================================

def test_admin_rejected():

    expect_http_error(
        lambda: submit_test_complaint(admin),
        403,
    )


# ==========================================
# TEST 15: INVALID USER REJECTED
# ==========================================

def test_invalid_user():

    invalid_user = {
        "id": "invalid-object-id",
        "role": "citizen",
    }

    expect_http_error(
        lambda: submit_test_complaint(invalid_user),
        401,
    )


# ==========================================
# TEST 16: UNAUTHENTICATED USER REJECTED
# ==========================================

def test_unauthenticated_user():

    expect_http_error(
        lambda: submit_test_complaint(None),
        401,
    )

    expect_http_error(
        lambda: submit_test_complaint({}),
        401,
    )


# ==========================================
# TEST 17: REJECTED USERS DO NOT MODIFY DB
# ==========================================

def test_unauthorized_no_database_changes():

    before_count = test_complaints.count_documents({})

    before_counters = list(
        test_counters.find().sort("_id", 1)
    )

    expect_http_error(
        lambda: submit_test_complaint(officer),
        403,
    )

    expect_http_error(
        lambda: submit_test_complaint(admin),
        403,
    )

    expect_http_error(
        lambda: submit_test_complaint(None),
        401,
    )

    after_count = test_complaints.count_documents({})

    after_counters = list(
        test_counters.find().sort("_id", 1)
    )

    assert before_count == after_count

    assert before_counters == after_counters


# ==========================================
# TEST 18: DUPLICATE COMPLAINT ID HANDLING
# ==========================================

def test_duplicate_id_handling():

    existing = submit_test_complaint()

    before_count = test_complaints.count_documents({})

    with patch(
        "app.services.complaint_service.generate_complaint_id",
        return_value=existing.complaint_id,
    ):

        expect_http_error(
            submit_test_complaint,
            409,
        )

    assert (
        test_complaints.count_documents({})
        == before_count
    )


# ==========================================
# TEST 19: ID GENERATION FAILURE
# ==========================================

def test_id_generation_failure():

    before_count = test_complaints.count_documents({})

    with patch(
        "app.services.complaint_service.generate_complaint_id",
        side_effect=ComplaintIDGenerationError(
            "Simulated counter failure"
        ),
    ):

        expect_http_error(
            submit_test_complaint,
            503,
        )

    assert (
        test_complaints.count_documents({})
        == before_count
    )


# ==========================================
# TEST 20: DATABASE FAILURE HANDLING
# ==========================================

def test_database_failure():

    before_count = test_complaints.count_documents({})

    with patch.object(
        type(test_complaints),
        "insert_one",
        side_effect=ConnectionFailure(
            "Simulated database failure"
        ),
    ):

        expect_http_error(
            submit_test_complaint,
            503,
        )

    assert (
        test_complaints.count_documents({})
        == before_count
    )


# ==========================================
# TEST 21: CONCURRENT COMPLAINT SUBMISSION
# ==========================================

def test_concurrent_submissions():

    before_count = test_complaints.count_documents({})

    with ThreadPoolExecutor(max_workers=10) as executor:

        responses = list(
            executor.map(
                lambda _: submit_test_complaint(),
                range(20),
            )
        )

    complaint_ids = [
        response.complaint_id
        for response in responses
    ]

    document_ids = [
        response.id
        for response in responses
    ]

    assert len(complaint_ids) == 20

    assert len(set(complaint_ids)) == 20

    assert len(set(document_ids)) == 20

    after_count = test_complaints.count_documents({})

    assert after_count == before_count + 20


# ==========================================
# REGISTER ALL TESTS
# ==========================================

tests = [
    ("Successful complaint submission",
     test_successful_submission),

    ("MongoDB complaint insertion",
     test_database_insertion),

    ("Complaint ID format",
     test_complaint_id_format),

    ("Sequential complaint IDs",
     test_sequential_ids),

    ("Unique MongoDB document IDs",
     test_unique_document_ids),

    ("Complaint ownership",
     test_complaint_ownership),

    ("Initial complaint status",
     test_initial_status),

    ("AI default values",
     test_ai_defaults),

    ("Assignment and resolution defaults",
     test_assignment_defaults),

    ("Initial status history",
     test_status_history),

    ("UTC timestamp validation",
     test_timestamps),

    ("MongoDB response serialization",
     test_response_serialization),

    ("Officer access denied",
     test_officer_rejected),

    ("Admin access denied",
     test_admin_rejected),

    ("Invalid user rejected",
     test_invalid_user),

    ("Unauthenticated user rejected",
     test_unauthenticated_user),

    ("Unauthorized requests do not modify database",
     test_unauthorized_no_database_changes),

    ("Duplicate complaint ID handling",
     test_duplicate_id_handling),

    ("Complaint ID generation failure handling",
     test_id_generation_failure),

    ("Database failure handling",
     test_database_failure),

    ("Concurrent submission - 20 unique complaints",
     test_concurrent_submissions),
]


# ==========================================
# EXECUTE TESTS
# ==========================================

if __name__ == "__main__":

    print("\nCOMPLAINT SUBMISSION SERVICE TESTS\n")

    db.command("ping")

    # Create the unique index in the test collection
    test_complaints.create_index(
        [("complaint_id", ASCENDING)],
        unique=True,
        name="unique_complaint_id",
    )

    print("MongoDB connection successful")

    print(
        f"Complaint collection: "
        f"{complaint_collection_name}"
    )

    print(
        f"Counter collection: "
        f"{counter_collection_name}\n"
    )

    for name, function in tests:

        run_test(name, function)

    print("\n" + "=" * 50)

    print(f"Total tests : {passed + failed}")
    print(f"Passed      : {passed}")
    print(f"Failed      : {failed}")

    print("=" * 50)

    print(
        "\nStored test complaints:",
        test_complaints.count_documents({}),
    )

    print("\nCounter documents:")

    for document in test_counters.find():

        print(document)

    print("\nTest collections retained for Atlas verification:")

    print(complaint_collection_name)
    print(counter_collection_name)

    if failed:

        raise SystemExit(1)
