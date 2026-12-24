
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from unittest.mock import patch

from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo.errors import ConnectionFailure

from app.main import app
from app.database.mongodb import db
from app.core import dependencies
from app.core.jwt_handler import create_access_token
from app.services import complaint_service

from app.models.complaint_model import (
    create_complaint_document,
)

from app.schemas.complaint_schema import (
    ComplaintCreate,
    ComplaintCategory,
    ComplaintPriority,
    ComplaintStatus,
)


# ==================================================
# 1. TEMPORARY TEST COLLECTIONS
# ==================================================

suffix = uuid4().hex

test_users = db[f"test_users_{suffix}"]

test_complaints = db[
    f"test_complaints_{suffix}"
]


# ==================================================
# 2. TEST USERS AND JWT TOKENS
# ==================================================

citizen_a = ObjectId()
citizen_b = ObjectId()
officer_a = ObjectId()
officer_b = ObjectId()
admin = ObjectId()

USER_ROLES = {
    citizen_a: "citizen",
    citizen_b: "citizen",
    officer_a: "officer",
    officer_b: "officer",
    admin: "admin",
}

TOKENS = {
    user_id: create_access_token(str(user_id))
    for user_id in USER_ROLES
}


# ==================================================
# 3. TEST FILTER VALUES
# ==================================================

# Reuse the actual enum values from the existing schema.

CATEGORY = next(iter(ComplaintCategory)).value

HIGH_PRIORITY = ComplaintPriority("high").value

SUBMITTED = ComplaintStatus("submitted").value


# ==================================================
# 4. TEST DATA SETUP
# ==================================================

def setup_test_data():

    test_users.create_index(
        "email",
        unique=True,
    )

    test_complaints.create_index(
        "complaint_id",
        unique=True,
        name="unique_complaint_id",
    )

    now = datetime.now(timezone.utc)

    users = []

    for user_id, role in USER_ROLES.items():

        users.append({
            "_id": user_id,
            "name": f"Test {role}",
            "email": f"{user_id}@example.com",
            "role": role,
            "is_active": True,
            "created_at": now,
        })

    test_users.insert_many(users)

    sample = ComplaintCreate(
        title="Test road maintenance complaint",
        description=(
            "The public road requires maintenance "
            "because of several damaged sections."
        ),
        location="Mangalore, Karnataka",
    )

    # Number, citizen, assigned officer, AI processed

    fixtures = [
        (1, citizen_a, officer_a, True),
        (2, citizen_a, officer_a, False),
        (3, citizen_a, None, False),
        (4, citizen_a, None, False),
        (5, citizen_b, officer_b, True),
        (6, citizen_b, None, False),
    ]

    documents = []

    for number, owner, officer, processed in fixtures:

        complaint_id = f"CMP-2099-{number:06d}"

        document = create_complaint_document(
            complaint_data=sample,
            user_id=str(owner),
            complaint_id=complaint_id,
        )

        document["_id"] = ObjectId()

        document["assigned_officer_id"] = officer

        timestamp = now + timedelta(seconds=number)

        document["created_at"] = timestamp
        document["updated_at"] = timestamp

        document["status_history"][0][
            "changed_at"
        ] = timestamp

        if processed:

            document["category"] = CATEGORY

            document["priority"] = HIGH_PRIORITY

            document["ai_processed"] = True

            document["category_confidence"] = 0.95

            document["priority_confidence"] = 0.90

        documents.append(document)

    test_complaints.insert_many(documents)


# ==================================================
# 5. HTTP REQUEST HELPERS
# ==================================================

client = TestClient(app)


def request(
    path="/complaints/",
    user_id=citizen_a,
    params=None,
    token=None,
):

    headers = {}

    if token is not None:

        headers["Authorization"] = f"Bearer {token}"

    elif user_id is not None:

        headers["Authorization"] = (
            f"Bearer {TOKENS[user_id]}"
        )

    return client.get(
        path,
        params=params,
        headers=headers,
    )


def expect(
    expected_status,
    path="/complaints/",
    user_id=citizen_a,
    params=None,
    token=None,
):

    response = request(
        path=path,
        user_id=user_id,
        params=params,
        token=token,
    )

    assert response.status_code == expected_status, (
        f"Expected {expected_status}, "
        f"received {response.status_code}: "
        f"{response.text}"
    )

    return response.json()


def complaint_path(number):

    return f"/complaints/CMP-2099-{number:06d}"


def complaint_ids(data):

    return [
        complaint["complaint_id"]
        for complaint in data["complaints"]
    ]


# ==================================================
# 6. ROLE-BASED LIST TESTS
# ==================================================

def test_citizen_a_list():

    data = expect(200)

    assert data["total"] == 4

    assert len(data["complaints"]) == 4

    assert all(
        item["user_id"] == str(citizen_a)
        for item in data["complaints"]
    )


def test_citizen_b_list():

    data = expect(
        200,
        user_id=citizen_b,
    )

    assert data["total"] == 2

    assert all(
        item["user_id"] == str(citizen_b)
        for item in data["complaints"]
    )


def test_my_complaints():

    data = expect(
        200,
        path="/complaints/my",
    )

    assert data["total"] == 4


def test_officer_a_list():

    data = expect(
        200,
        user_id=officer_a,
    )

    assert data["total"] == 2

    assert all(
        item["assigned_officer_id"] == str(officer_a)
        for item in data["complaints"]
    )


def test_officer_b_list():

    data = expect(
        200,
        user_id=officer_b,
    )

    assert data["total"] == 1

    assert data["complaints"][0][
        "assigned_officer_id"
    ] == str(officer_b)


def test_admin_list():

    data = expect(
        200,
        user_id=admin,
    )

    assert data["total"] == 6

    assert len(data["complaints"]) == 6


def test_officer_my_denied():

    expect(
        403,
        path="/complaints/my",
        user_id=officer_a,
    )


def test_admin_my_denied():

    expect(
        403,
        path="/complaints/my",
        user_id=admin,
    )


# ==================================================
# 7. INDIVIDUAL COMPLAINT ACCESS TESTS
# ==================================================

def test_citizen_own_complaint():

    data = expect(
        200,
        path=complaint_path(1),
    )

    assert data["user_id"] == str(citizen_a)

    assert data["complaint_id"] == "CMP-2099-000001"


def test_citizen_other_complaint_denied():

    expect(
        404,
        path=complaint_path(5),
    )


def test_officer_assigned_complaint():

    data = expect(
        200,
        path=complaint_path(1),
        user_id=officer_a,
    )

    assert data["assigned_officer_id"] == str(officer_a)


def test_officer_other_assignment_denied():

    expect(
        404,
        path=complaint_path(5),
        user_id=officer_a,
    )


def test_officer_unassigned_denied():

    expect(
        404,
        path=complaint_path(3),
        user_id=officer_a,
    )


def test_admin_any_complaint():

    for number in range(1, 7):

        expect(
            200,
            path=complaint_path(number),
            user_id=admin,
        )


def test_nonexistent_complaint():

    expect(
        404,
        path=complaint_path(999),
    )


def test_invalid_complaint_id():

    expect(
        422,
        path="/complaints/invalid-id",
    )


# ==================================================
# 8. PAGINATION TESTS
# ==================================================

def test_pagination_first_page():

    data = expect(
        200,
        params={
            "page": 1,
            "limit": 2,
        },
    )

    assert data["total"] == 4
    assert data["page"] == 1
    assert data["limit"] == 2
    assert data["total_pages"] == 2

    assert complaint_ids(data) == [
        "CMP-2099-000004",
        "CMP-2099-000003",
    ]


def test_pagination_second_page():

    data = expect(
        200,
        params={
            "page": 2,
            "limit": 2,
        },
    )

    assert complaint_ids(data) == [
        "CMP-2099-000002",
        "CMP-2099-000001",
    ]


def test_pagination_beyond_last_page():

    data = expect(
        200,
        params={
            "page": 10,
            "limit": 2,
        },
    )

    assert data["complaints"] == []
    assert data["total"] == 4
    assert data["total_pages"] == 2


def test_invalid_page():

    expect(
        422,
        params={"page": 0},
    )


def test_invalid_limit():

    expect(
        422,
        params={"limit": 101},
    )


# ==================================================
# 9. FILTERING TESTS
# ==================================================

def test_status_filter():

    data = expect(
        200,
        params={"status": SUBMITTED},
    )

    assert data["total"] == 4

    assert all(
        item["status"] == SUBMITTED
        for item in data["complaints"]
    )


def test_category_filter():

    data = expect(
        200,
        params={"category": CATEGORY},
    )

    assert data["total"] == 1

    assert data["complaints"][0]["category"] == CATEGORY


def test_priority_filter():

    data = expect(
        200,
        params={"priority": HIGH_PRIORITY},
    )

    assert data["total"] == 1

    assert data["complaints"][0]["priority"] == HIGH_PRIORITY


def test_combined_filters():

    data = expect(
        200,
        user_id=admin,
        params={
            "status": SUBMITTED,
            "category": CATEGORY,
            "priority": HIGH_PRIORITY,
        },
    )

    assert data["total"] == 2


def test_filter_preserves_ownership():

    data = expect(
        200,
        user_id=citizen_b,
        params={
            "category": CATEGORY,
            "priority": HIGH_PRIORITY,
        },
    )

    assert data["total"] == 1

    assert data["complaints"][0][
        "user_id"
    ] == str(citizen_b)


def test_empty_filter_result():

    data = expect(
        200,
        user_id=officer_a,
        params={"priority": "low"},
    )

    assert data["complaints"] == []
    assert data["total"] == 0
    assert data["total_pages"] == 0


def test_invalid_status_filter():

    expect(
        422,
        params={"status": "invalid_status"},
    )


def test_invalid_category_filter():

    expect(
        422,
        params={"category": "invalid_category"},
    )


def test_invalid_priority_filter():

    expect(
        422,
        params={"priority": "invalid_priority"},
    )


# ==================================================
# 10. SORTING TESTS
# ==================================================

def test_newest_first():

    data = expect(
        200,
        params={"sort_order": "newest"},
    )

    assert complaint_ids(data) == [
        "CMP-2099-000004",
        "CMP-2099-000003",
        "CMP-2099-000002",
        "CMP-2099-000001",
    ]


def test_oldest_first():

    data = expect(
        200,
        params={"sort_order": "oldest"},
    )

    assert complaint_ids(data) == [
        "CMP-2099-000001",
        "CMP-2099-000002",
        "CMP-2099-000003",
        "CMP-2099-000004",
    ]


def test_invalid_sort_order():

    expect(
        422,
        params={"sort_order": "invalid"},
    )


# ==================================================
# 11. AUTHENTICATION TESTS
# ==================================================

def test_missing_token():

    for path in [
        "/complaints/",
        "/complaints/my",
        complaint_path(1),
    ]:

        expect(
            401,
            path=path,
            user_id=None,
        )


def test_invalid_token():

    expect(
        401,
        token="invalid.jwt.token",
    )


def test_inactive_user():

    test_users.update_one(
        {"_id": citizen_a},
        {"$set": {"is_active": False}},
    )

    try:

        expect(
            403,
            path="/complaints/my",
        )

    finally:

        test_users.update_one(
            {"_id": citizen_a},
            {"$set": {"is_active": True}},
        )


# ==================================================
# 12. DATABASE FAILURE HANDLING
# ==================================================

def test_list_database_failure():

    with patch.object(
        type(test_complaints),
        "count_documents",
        side_effect=ConnectionFailure(
            "Simulated database failure"
        ),
    ):

        expect(503)


def test_detail_database_failure():

    original_find_one = type(test_complaints).find_one

    def simulated_find_one(collection, *args, **kwargs):

        if collection.name == test_complaints.name:

            raise ConnectionFailure(
                "Simulated complaint database failure"
            )

        return original_find_one(
            collection,
            *args,
            **kwargs,
        )

    with patch.object(
        type(test_complaints),
        "find_one",
        new=simulated_find_one,
    ):

        expect(
            503,
            path=complaint_path(1),
        )


# ==================================================
# 13. FINAL DATABASE INTEGRITY
# ==================================================

def test_database_integrity():

    assert test_users.count_documents({}) == 5

    assert test_complaints.count_documents({}) == 6

    assert len(
        test_complaints.distinct("complaint_id")
    ) == 6

    assert test_complaints.count_documents({
        "user_id": citizen_a
    }) == 4

    assert test_complaints.count_documents({
        "user_id": citizen_b
    }) == 2

    assert test_complaints.count_documents({
        "assigned_officer_id": officer_a
    }) == 2

    assert test_complaints.count_documents({
        "assigned_officer_id": officer_b
    }) == 1

    assert test_complaints.count_documents({
        "assigned_officer_id": None
    }) == 3

    assert test_users.find_one({
        "_id": citizen_a
    })["is_active"] is True

    final_documents = list(
        test_complaints.find().sort("_id", 1)
    )

    assert final_documents == initial_documents, (
        "Complaint retrieval modified stored documents"
    )


# ==================================================
# 14. TEST RUNNER
# ==================================================

TESTS = [
    ("Citizen A own complaints", test_citizen_a_list),
    ("Citizen B own complaints", test_citizen_b_list),
    ("My complaints endpoint", test_my_complaints),
    ("Officer A assigned complaints", test_officer_a_list),
    ("Officer B assigned complaints", test_officer_b_list),
    ("Admin all complaints", test_admin_list),
    ("Officer my endpoint denied", test_officer_my_denied),
    ("Admin my endpoint denied", test_admin_my_denied),

    ("Citizen own complaint details", test_citizen_own_complaint),
    ("Citizen other complaint denied", test_citizen_other_complaint_denied),
    ("Officer assigned complaint", test_officer_assigned_complaint),
    ("Officer other assignment denied", test_officer_other_assignment_denied),
    ("Officer unassigned complaint denied", test_officer_unassigned_denied),
    ("Admin any complaint", test_admin_any_complaint),
    ("Nonexistent complaint rejected", test_nonexistent_complaint),
    ("Invalid complaint ID rejected", test_invalid_complaint_id),

    ("Pagination first page", test_pagination_first_page),
    ("Pagination second page", test_pagination_second_page),
    ("Pagination beyond last page", test_pagination_beyond_last_page),
    ("Invalid page rejected", test_invalid_page),
    ("Invalid limit rejected", test_invalid_limit),

    ("Status filtering", test_status_filter),
    ("Category filtering", test_category_filter),
    ("Priority filtering", test_priority_filter),
    ("Combined filtering", test_combined_filters),
    ("Filtering preserves ownership", test_filter_preserves_ownership),
    ("Empty filter result", test_empty_filter_result),
    ("Invalid status rejected", test_invalid_status_filter),
    ("Invalid category rejected", test_invalid_category_filter),
    ("Invalid priority rejected", test_invalid_priority_filter),

    ("Newest-first sorting", test_newest_first),
    ("Oldest-first sorting", test_oldest_first),
    ("Invalid sorting rejected", test_invalid_sort_order),

    ("Missing JWT rejected", test_missing_token),
    ("Invalid JWT rejected", test_invalid_token),
    ("Inactive user rejected", test_inactive_user),

    ("List database failure handling", test_list_database_failure),
    ("Detail database failure handling", test_detail_database_failure),

    ("Final database integrity", test_database_integrity),
]


initial_documents = []


def run_tests():

    global initial_documents

    passed = 0
    failed = 0

    print("\nCOMPLAINT RETRIEVAL API TESTS\n")

    db.command("ping")

    print("MongoDB connection successful")

    print("\nTemporary collections:")

    print(test_users.name)
    print(test_complaints.name)

    setup_test_data()

    initial_documents = list(
        test_complaints.find().sort("_id", 1)
    )

    print()

    try:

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

    finally:

        client.close()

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

    print("\nCollections retained for verification:")

    print(test_users.name)
    print(test_complaints.name)

    if failed > 0:
        raise SystemExit(1)


if __name__ == "__main__":

    run_tests()
