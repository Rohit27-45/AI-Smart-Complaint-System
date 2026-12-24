
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from unittest.mock import patch

from bson import ObjectId
from jose import jwt
from fastapi.testclient import TestClient

from app.main import app
from app.database.mongodb import db

from app.core import dependencies
from app.core.jwt_handler import create_access_token
from app.services import complaint_service

from app.config.settings import (
    JWT_SECRET_KEY,
    JWT_ALGORITHM,
)


# ==================================================
# 1. ISOLATED TEST COLLECTIONS
# ==================================================

test_suffix = uuid4().hex

test_users = db[f"test_users_{test_suffix}"]

test_complaints = db[
    f"test_complaints_{test_suffix}"
]

test_counters = db[
    f"test_counters_{test_suffix}"
]


# ==================================================
# 2. TEST USERS
# ==================================================

citizen_id = ObjectId()
second_citizen_id = ObjectId()
officer_id = ObjectId()
admin_id = ObjectId()
inactive_citizen_id = ObjectId()


def create_test_user(user_id, name, role, is_active=True):

    return {
        "_id": user_id,
        "name": name,
        "email": f"{user_id}@example.com",
        "role": role,
        "is_active": is_active,
        "created_at": datetime.now(timezone.utc),
    }


def setup_test_data():

    test_users.create_index("email", unique=True)

    test_complaints.create_index(
        "complaint_id",
        unique=True,
        name="unique_complaint_id",
    )

    test_users.insert_many([
        create_test_user(
            citizen_id,
            "Test Citizen",
            "citizen",
        ),
        create_test_user(
            second_citizen_id,
            "Second Test Citizen",
            "citizen",
        ),
        create_test_user(
            officer_id,
            "Test Officer",
            "officer",
        ),
        create_test_user(
            admin_id,
            "Test Admin",
            "admin",
        ),
        create_test_user(
            inactive_citizen_id,
            "Inactive Citizen",
            "citizen",
            False,
        ),
    ])


# ==================================================
# 3. TEST REQUEST DATA
# ==================================================

ENDPOINT = "/complaints/"

VALID_COMPLAINT = {
    "title": "Water leakage on main road",
    "description": (
        "A damaged pipeline is causing continuous "
        "water leakage on the main road."
    ),
    "location": "Mangalore, Karnataka",
}


# ==================================================
# 4. JWT TOKEN GENERATION
# ==================================================

citizen_token = create_access_token(
    str(citizen_id)
)

second_citizen_token = create_access_token(
    str(second_citizen_id)
)

officer_token = create_access_token(
    str(officer_id)
)

admin_token = create_access_token(
    str(admin_id)
)

inactive_token = create_access_token(
    str(inactive_citizen_id)
)

nonexistent_user_token = create_access_token(
    str(ObjectId())
)


def generate_expired_token():

    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(citizen_id),
        "iat": now - timedelta(hours=2),
        "exp": now - timedelta(hours=1),
        "type": "access",
    }

    return jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )


def generate_tampered_token():

    parts = citizen_token.split(".")

    signature = parts[2]

    replacement = (
        "A" if signature[0] != "A" else "B"
    )

    parts[2] = replacement + signature[1:]

    return ".".join(parts)


# ==================================================
# 5. REQUEST HELPER FUNCTIONS
# ==================================================

client = TestClient(app)

successful_ids = []


def get_headers(token):

    if token is None:
        return {}

    return {
        "Authorization": f"Bearer {token}"
    }


def submit_request(
    token=citizen_token,
    payload=None,
):

    if payload is None:
        payload = VALID_COMPLAINT.copy()

    return client.post(
        ENDPOINT,
        json=payload,
        headers=get_headers(token),
    )


def get_counter_sequence():

    year = datetime.now(timezone.utc).year

    document = test_counters.find_one({
        "_id": f"complaint_{year}"
    })

    if document is None:
        return 0

    return document["sequence"]


def expect_success(
    token=citizen_token,
    payload=None,
):

    response = submit_request(token, payload)

    assert response.status_code == 201, (
        f"Expected 201, received "
        f"{response.status_code}: {response.text}"
    )

    data = response.json()

    successful_ids.append(
        data["complaint_id"]
    )

    return data


def expect_rejection(
    expected_status,
    token=citizen_token,
    payload=None,
):

    count_before = (
        test_complaints.count_documents({})
    )

    sequence_before = get_counter_sequence()

    response = submit_request(token, payload)

    assert response.status_code == expected_status, (
        f"Expected {expected_status}, received "
        f"{response.status_code}: {response.text}"
    )

    count_after = (
        test_complaints.count_documents({})
    )

    sequence_after = get_counter_sequence()

    assert count_before == count_after, (
        "Rejected request inserted a complaint"
    )

    assert sequence_before == sequence_after, (
        "Rejected request incremented the counter"
    )


# ==================================================
# 6. SUCCESSFUL SUBMISSION TESTS
# ==================================================

def test_valid_citizen_submission():

    data = expect_success()

    assert data["title"] == VALID_COMPLAINT["title"]

    assert data["user_id"] == str(citizen_id)

    assert data["status"] == "submitted"

    assert data["category"] is None

    assert data["priority"] is None

    assert data["ai_processed"] is False

    assert data["department_id"] is None

    assert data["assigned_officer_id"] is None

    assert len(data["status_history"]) == 1

    assert (
        data["status_history"][0]["to_status"]
        == "submitted"
    )

    document = test_complaints.find_one({
        "_id": ObjectId(data["id"])
    })

    assert document is not None

    assert document["user_id"] == citizen_id


def test_second_submission():

    data = expect_success()

    assert data["complaint_id"] != successful_ids[0]

    first_sequence = int(
        successful_ids[0].split("-")[-1]
    )

    second_sequence = int(
        data["complaint_id"].split("-")[-1]
    )

    assert second_sequence == first_sequence + 1


# ==================================================
# 7. AUTHENTICATION TESTS
# ==================================================

def test_missing_token():

    expect_rejection(
        401,
        token=None,
    )


def test_invalid_token():

    expect_rejection(
        401,
        token="invalid.jwt.token",
    )


def test_tampered_token():

    expect_rejection(
        401,
        token=generate_tampered_token(),
    )


def test_expired_token():

    expect_rejection(
        401,
        token=generate_expired_token(),
    )


def test_nonexistent_user():

    expect_rejection(
        401,
        token=nonexistent_user_token,
    )


# ==================================================
# 8. ROLE-BASED ACCESS TESTS
# ==================================================

def test_officer_rejected():

    expect_rejection(
        403,
        token=officer_token,
    )


def test_admin_rejected():

    expect_rejection(
        403,
        token=admin_token,
    )


def test_inactive_citizen():

    expect_rejection(
        403,
        token=inactive_token,
    )


# ==================================================
# 9. INPUT VALIDATION TESTS
# ==================================================

def test_missing_title():

    payload = VALID_COMPLAINT.copy()

    del payload["title"]

    expect_rejection(422, payload=payload)


def test_missing_description():

    payload = VALID_COMPLAINT.copy()

    del payload["description"]

    expect_rejection(422, payload=payload)


def test_missing_location():

    payload = VALID_COMPLAINT.copy()

    del payload["location"]

    expect_rejection(422, payload=payload)


def test_empty_title():

    payload = VALID_COMPLAINT.copy()

    payload["title"] = ""

    expect_rejection(422, payload=payload)


def test_short_description():

    payload = VALID_COMPLAINT.copy()

    payload["description"] = "Bad"

    expect_rejection(422, payload=payload)


def test_whitespace_location():

    payload = VALID_COMPLAINT.copy()

    payload["location"] = "     "

    expect_rejection(422, payload=payload)


# ==================================================
# 10. UNAUTHORIZED FIELD TESTS
# ==================================================

def test_unauthorized_user_id():

    payload = VALID_COMPLAINT.copy()

    payload["user_id"] = str(second_citizen_id)

    expect_rejection(422, payload=payload)


def test_unauthorized_priority():

    payload = VALID_COMPLAINT.copy()

    payload["priority"] = "high"

    expect_rejection(422, payload=payload)


def test_unauthorized_category():

    payload = VALID_COMPLAINT.copy()

    payload["category"] = "water"

    expect_rejection(422, payload=payload)


def test_unauthorized_status():

    payload = VALID_COMPLAINT.copy()

    payload["status"] = "resolved"

    expect_rejection(422, payload=payload)


def test_unauthorized_department():

    payload = VALID_COMPLAINT.copy()

    payload["department_id"] = str(ObjectId())

    expect_rejection(422, payload=payload)


def test_unauthorized_officer():

    payload = VALID_COMPLAINT.copy()

    payload["assigned_officer_id"] = str(officer_id)

    expect_rejection(422, payload=payload)


# ==================================================
# 11. COMPLAINT OWNERSHIP TEST
# ==================================================

def test_complaint_ownership():

    data = expect_success(
        token=second_citizen_token
    )

    assert (
        data["user_id"] == str(second_citizen_id)
    )

    assert (
        data["user_id"] != str(citizen_id)
    )

    document = test_complaints.find_one({
        "complaint_id": data["complaint_id"]
    })

    assert document is not None

    assert (
        document["user_id"] == second_citizen_id
    )

    assert (
        document["status_history"][0]["changed_by"]
        == second_citizen_id
    )


# ==================================================
# 12. MULTIPLE SUBMISSION TEST
# ==================================================

def test_multiple_unique_submissions():

    new_ids = []

    for number in range(5):

        payload = VALID_COMPLAINT.copy()

        payload["title"] = (
            f"Water leakage complaint {number + 1}"
        )

        data = expect_success(payload=payload)

        new_ids.append(data["complaint_id"])

    assert len(new_ids) == 5

    assert len(set(new_ids)) == 5

    assert (
        len(successful_ids)
        == len(set(successful_ids))
    )


# ==================================================
# 13. DATABASE INTEGRITY TEST
# ==================================================

def test_database_integrity():

    total_documents = (
        test_complaints.count_documents({})
    )

    unique_ids = test_complaints.distinct(
        "complaint_id"
    )

    assert total_documents == 8

    assert total_documents == len(successful_ids)

    assert total_documents == len(unique_ids)

    assert get_counter_sequence() == 8

    assert test_users.count_documents({}) == 5

    for document in test_complaints.find():

        assert document["status"] == "submitted"

        assert document["ai_processed"] is False

        assert document["category"] is None

        assert document["priority"] is None

        assert document["department_id"] is None

        assert document["assigned_officer_id"] is None

        assert len(document["status_history"]) == 1

        assert (
            document["status_history"][0]["changed_by"]
            == document["user_id"]
        )

        assert (
            test_users.find_one({
                "_id": document["user_id"]
            }) is not None
        )

    indexes = test_complaints.index_information()

    assert "unique_complaint_id" in indexes

    assert indexes["unique_complaint_id"]["unique"]


# ==================================================
# 14. TEST RUNNER
# ==================================================

TESTS = [
    ("Valid citizen submission",
     test_valid_citizen_submission),

    ("Second complaint submission",
     test_second_submission),

    ("Missing JWT token rejected",
     test_missing_token),

    ("Invalid JWT token rejected",
     test_invalid_token),

    ("Tampered JWT token rejected",
     test_tampered_token),

    ("Expired JWT token rejected",
     test_expired_token),

    ("Nonexistent user rejected",
     test_nonexistent_user),

    ("Officer submission rejected",
     test_officer_rejected),

    ("Admin submission rejected",
     test_admin_rejected),

    ("Inactive citizen rejected",
     test_inactive_citizen),

    ("Missing title rejected",
     test_missing_title),

    ("Missing description rejected",
     test_missing_description),

    ("Missing location rejected",
     test_missing_location),

    ("Empty title rejected",
     test_empty_title),

    ("Short description rejected",
     test_short_description),

    ("Whitespace location rejected",
     test_whitespace_location),

    ("Unauthorized user ID rejected",
     test_unauthorized_user_id),

    ("Unauthorized priority rejected",
     test_unauthorized_priority),

    ("Unauthorized category rejected",
     test_unauthorized_category),

    ("Unauthorized status rejected",
     test_unauthorized_status),

    ("Unauthorized department rejected",
     test_unauthorized_department),

    ("Unauthorized officer assignment rejected",
     test_unauthorized_officer),

    ("Complaint ownership verified",
     test_complaint_ownership),

    ("Multiple unique complaint submissions",
     test_multiple_unique_submissions),

    ("Final database integrity verified",
     test_database_integrity),
]


def run_tests():

    passed = 0
    failed = 0

    print("\nCOMPLAINT API INTEGRATION TESTS\n")

    db.command("ping")

    print("MongoDB connection successful\n")

    print("Temporary test collections:")

    print(test_users.name)

    print(test_complaints.name)

    print(test_counters.name)

    print()

    setup_test_data()

    # Redirect database operations to temporary
    # collections without bypassing authentication.

    with (
        patch.object(
            dependencies,
            "users_collection",
            test_users,
        ),
        patch.object(
            complaint_service,
            "complaints_collection",
            test_complaints,
        ),
        patch.object(
            complaint_service,
            "counters_collection",
            test_counters,
        ),
    ):

        for test_name, test_function in TESTS:

            try:

                test_function()

                print(f"[PASS] {test_name}")

                passed += 1

            except Exception as error:

                print(f"[FAIL] {test_name}")

                print(f"       Reason: {error}")

                failed += 1

    print("\n" + "=" * 50)

    print(f"Total tests : {len(TESTS)}")

    print(f"Passed      : {passed}")

    print(f"Failed      : {failed}")

    print("=" * 50)

    print(
        "\nStored test users:",
        test_users.count_documents({}),
    )

    print(
        "Stored test complaints:",
        test_complaints.count_documents({}),
    )

    print(
        "Counter sequence:",
        get_counter_sequence(),
    )

    print("\nCollections retained for verification:")

    print(test_users.name)

    print(test_complaints.name)

    print(test_counters.name)

    client.close()

    if failed > 0:
        raise SystemExit(1)


if __name__ == "__main__":

    run_tests()
