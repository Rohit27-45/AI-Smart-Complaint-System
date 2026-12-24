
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

from app.config.settings import (
    JWT_SECRET_KEY,
    JWT_ALGORITHM,
)

from app.services import (
    complaint_service,
    complaint_status_service,
)

from app.models.complaint_model import (
    create_complaint_document,
)

from app.schemas.complaint_schema import ComplaintCreate


# ==================================================
# 1. ISOLATED TEMPORARY COLLECTIONS
# ==================================================

suffix = uuid4().hex

test_users = db[f"test_users_{suffix}"]

test_complaints = db[f"test_complaints_{suffix}"]

test_counters = db[f"test_counters_{suffix}"]


# ==================================================
# 2. TEMPORARY USERS
# ==================================================

citizen_a = ObjectId()
citizen_b = ObjectId()

officer_a = ObjectId()
officer_b = ObjectId()

admin = ObjectId()

inactive_citizen = ObjectId()
inactive_officer = ObjectId()

USER_ROLES = {
    citizen_a: "citizen",
    citizen_b: "citizen",
    officer_a: "officer",
    officer_b: "officer",
    admin: "admin",
    inactive_citizen: "citizen",
    inactive_officer: "officer",
}

TOKENS = {
    user_id: create_access_token(str(user_id))
    for user_id in USER_ROLES
}

VALID_COMPLAINT = {
    "title": "Damaged public water pipeline",
    "description": (
        "A damaged public water pipeline "
        "requires immediate maintenance."
    ),
    "location": "Mangalore, Karnataka",
}


# ==================================================
# 3. CREATE TEST DATA
# ==================================================

def tracking_id(number):

    return f"CMP-2097-{number:06d}"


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
            "name": f"Security test {role}",
            "email": f"{user_id}@example.com",
            "role": role,
            "is_active": user_id not in {
                inactive_citizen,
                inactive_officer,
            },
            "created_at": now,
        })

    test_users.insert_many(users)

    sample = ComplaintCreate(
        **VALID_COMPLAINT
    )

    fixtures = [
        (1, citizen_a, officer_a),
        (2, citizen_a, officer_b),
        (3, citizen_a, None),
        (4, citizen_b, officer_a),
        (5, citizen_b, officer_b),
        (6, citizen_b, None),
    ]

    documents = []

    for number, owner, officer in fixtures:

        document = create_complaint_document(
            complaint_data=sample,
            user_id=str(owner),
            complaint_id=tracking_id(number),
        )

        document["_id"] = ObjectId()

        if officer is not None:

            document["status"] = "assigned"

            document["assigned_officer_id"] = officer

            changed_at = datetime.now(
                timezone.utc
            )

            document["status_history"].append({
                "from_status": "submitted",
                "to_status": "assigned",
                "changed_by": admin,
                "remarks": "Security test assignment",
                "changed_at": changed_at,
            })

            document["updated_at"] = changed_at

        documents.append(document)

    test_complaints.insert_many(documents)


# ==================================================
# 4. REQUEST AND ASSERTION HELPERS
# ==================================================

client = TestClient(app)


def request(
    method,
    path,
    user_id=None,
    payload=None,
    token=None,
):

    headers = {}

    if token is not None:

        headers["Authorization"] = (
            f"Bearer {token}"
        )

    elif user_id is not None:

        headers["Authorization"] = (
            f"Bearer {TOKENS[user_id]}"
        )

    kwargs = {
        "headers": headers,
    }

    if payload is not None:

        kwargs["json"] = payload

    return client.request(
        method,
        path,
        **kwargs,
    )


def expect(
    expected_status,
    method,
    path,
    **kwargs,
):

    response = request(
        method,
        path,
        **kwargs,
    )

    assert response.status_code == expected_status, (
        f"Expected {expected_status}, "
        f"received {response.status_code}: "
        f"{response.text}"
    )

    return response.json()


def database_snapshot():

    return {
        "users": list(
            test_users.find().sort("_id", 1)
        ),
        "complaints": list(
            test_complaints.find().sort("_id", 1)
        ),
        "counters": list(
            test_counters.find().sort("_id", 1)
        ),
    }


def expect_denied(
    expected_status,
    method,
    path,
    **kwargs,
):

    before = database_snapshot()

    expect(
        expected_status,
        method,
        path,
        **kwargs,
    )

    after = database_snapshot()

    assert before == after, (
        "Rejected request modified the database"
    )


def complaint_path(number):

    return f"/complaints/{tracking_id(number)}"


def status_path(number):

    return complaint_path(number) + "/status"


def status_payload(
    new_status="in_progress",
):

    return {
        "status": new_status,
        "remarks": "Security test status update",
    }


def assert_visible_complaints(
    user_id,
    expected_numbers,
    path="/complaints/?limit=100",
):

    data = expect(
        200,
        "GET",
        path,
        user_id=user_id,
    )

    actual_ids = {
        item["complaint_id"]
        for item in data["complaints"]
    }

    expected_ids = {
        tracking_id(number)
        for number in expected_numbers
    }

    assert actual_ids == expected_ids, (
        f"Expected {expected_ids}, "
        f"received {actual_ids}"
    )

    assert data["total"] == len(
        expected_ids
    )


# ==================================================
# 5. AUTHENTICATION TESTS
# ==================================================

def test_anonymous_submit():

    expect_denied(
        401,
        "POST",
        "/complaints/",
        payload=VALID_COMPLAINT,
    )


def test_anonymous_my_complaints():

    expect_denied(
        401,
        "GET",
        "/complaints/my",
    )


def test_anonymous_list():

    expect_denied(
        401,
        "GET",
        "/complaints/",
    )


def test_anonymous_individual():

    expect_denied(
        401,
        "GET",
        complaint_path(1),
    )


def test_anonymous_update():

    expect_denied(
        401,
        "PATCH",
        status_path(1),
        payload=status_payload(),
    )


def test_invalid_token():

    expect_denied(
        401,
        "GET",
        "/complaints/",
        token="invalid.jwt.token",
    )


def test_tampered_token():

    parts = TOKENS[citizen_a].split(".")

    signature = parts[2]

    replacement = (
        "A" if signature[0] != "A" else "B"
    )

    parts[2] = replacement + signature[1:]

    tampered = ".".join(parts)

    expect_denied(
        401,
        "GET",
        "/complaints/",
        token=tampered,
    )


def test_expired_token():

    now = datetime.now(timezone.utc)

    expired = jwt.encode(
        {
            "sub": str(citizen_a),
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
            "type": "access",
        },
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )

    expect_denied(
        401,
        "GET",
        "/complaints/",
        token=expired,
    )


def test_nonexistent_user():

    token = create_access_token(
        str(ObjectId())
    )

    expect_denied(
        401,
        "GET",
        "/complaints/",
        token=token,
    )


def test_inactive_citizen():

    expect_denied(
        403,
        "GET",
        "/complaints/my",
        user_id=inactive_citizen,
    )


def test_inactive_officer():

    expect_denied(
        403,
        "PATCH",
        status_path(1),
        user_id=inactive_officer,
        payload=status_payload(),
    )


# ==================================================
# 6. ENDPOINT ROLE PERMISSIONS
# ==================================================

def test_officer_submit_denied():

    expect_denied(
        403,
        "POST",
        "/complaints/",
        user_id=officer_a,
        payload=VALID_COMPLAINT,
    )


def test_admin_submit_denied():

    expect_denied(
        403,
        "POST",
        "/complaints/",
        user_id=admin,
        payload=VALID_COMPLAINT,
    )


def test_officer_my_complaints_denied():

    expect_denied(
        403,
        "GET",
        "/complaints/my",
        user_id=officer_a,
    )


def test_admin_my_complaints_denied():

    expect_denied(
        403,
        "GET",
        "/complaints/my",
        user_id=admin,
    )


def test_citizen_update_own_denied():

    expect_denied(
        403,
        "PATCH",
        status_path(1),
        user_id=citizen_a,
        payload=status_payload(),
    )


def test_citizen_update_other_denied():

    expect_denied(
        403,
        "PATCH",
        status_path(4),
        user_id=citizen_a,
        payload=status_payload(),
    )


# ==================================================
# 7. COMPLAINT LIST OWNERSHIP
# ==================================================

def test_citizen_a_list():

    assert_visible_complaints(
        citizen_a,
        [1, 2, 3],
    )


def test_citizen_b_list():

    assert_visible_complaints(
        citizen_b,
        [4, 5, 6],
    )


def test_officer_a_list():

    assert_visible_complaints(
        officer_a,
        [1, 4],
    )


def test_officer_b_list():

    assert_visible_complaints(
        officer_b,
        [2, 5],
    )


def test_admin_list():

    assert_visible_complaints(
        admin,
        [1, 2, 3, 4, 5, 6],
    )


def test_citizen_a_my_complaints():

    assert_visible_complaints(
        citizen_a,
        [1, 2, 3],
        path="/complaints/my?limit=100",
    )


def test_citizen_b_my_complaints():

    assert_visible_complaints(
        citizen_b,
        [4, 5, 6],
        path="/complaints/my?limit=100",
    )


def test_filter_preserves_ownership():

    assert_visible_complaints(
        citizen_a,
        [3],
        path=(
            "/complaints/"
            "?status=submitted&limit=100"
        ),
    )


def test_query_cannot_override_owner():

    path = (
        "/complaints/?limit=100"
        f"&user_id={citizen_b}"
    )

    response = request(
        "GET",
        path,
        user_id=citizen_a,
    )

    if response.status_code == 422:
        return

    assert response.status_code == 200

    data = response.json()

    assert {
        item["complaint_id"]
        for item in data["complaints"]
    } == {
        tracking_id(1),
        tracking_id(2),
        tracking_id(3),
    }


# ==================================================
# 8. INDIVIDUAL COMPLAINT OWNERSHIP
# ==================================================

def test_citizen_own_complaint():

    data = expect(
        200,
        "GET",
        complaint_path(1),
        user_id=citizen_a,
    )

    assert data["user_id"] == str(citizen_a)


def test_citizen_other_complaint_denied():

    expect_denied(
        404,
        "GET",
        complaint_path(4),
        user_id=citizen_a,
    )


def test_second_citizen_cross_access_denied():

    expect_denied(
        404,
        "GET",
        complaint_path(1),
        user_id=citizen_b,
    )


def test_officer_assigned_complaint():

    data = expect(
        200,
        "GET",
        complaint_path(1),
        user_id=officer_a,
    )

    assert data["assigned_officer_id"] == (
        str(officer_a)
    )


def test_officer_other_assignment_denied():

    expect_denied(
        404,
        "GET",
        complaint_path(2),
        user_id=officer_a,
    )


def test_officer_unassigned_denied():

    expect_denied(
        404,
        "GET",
        complaint_path(3),
        user_id=officer_a,
    )


def test_admin_individual_access():

    for number in range(1, 7):

        expect(
            200,
            "GET",
            complaint_path(number),
            user_id=admin,
        )


def test_hidden_and_missing_indistinguishable():

    hidden = expect(
        404,
        "GET",
        complaint_path(4),
        user_id=citizen_a,
    )

    missing = expect(
        404,
        "GET",
        complaint_path(999999),
        user_id=citizen_a,
    )

    assert hidden == missing


# ==================================================
# 9. STATUS UPDATE SECURITY
# ==================================================

def test_officer_cross_update_denied():

    expect_denied(
        404,
        "PATCH",
        status_path(2),
        user_id=officer_a,
        payload=status_payload(),
    )


def test_officer_unassigned_update_denied():

    expect_denied(
        404,
        "PATCH",
        status_path(3),
        user_id=officer_a,
        payload=status_payload(),
    )


def test_officer_rejection_denied():

    expect_denied(
        403,
        "PATCH",
        status_path(1),
        user_id=officer_a,
        payload=status_payload("rejected"),
    )


def test_officer_closure_denied():

    expect_denied(
        403,
        "PATCH",
        status_path(1),
        user_id=officer_a,
        payload=status_payload("closed"),
    )


def test_admin_assignment_api_denied():

    expect_denied(
        409,
        "PATCH",
        status_path(3),
        user_id=admin,
        payload=status_payload("assigned"),
    )


# ==================================================
# 10. OWNERSHIP AND FIELD MANIPULATION
# ==================================================

def test_submission_owner_injection():

    payload = {
        **VALID_COMPLAINT,
        "user_id": str(citizen_b),
    }

    expect_denied(
        422,
        "POST",
        "/complaints/",
        user_id=citizen_a,
        payload=payload,
    )


def test_submission_role_injection():

    payload = {
        **VALID_COMPLAINT,
        "role": "admin",
    }

    expect_denied(
        422,
        "POST",
        "/complaints/",
        user_id=citizen_a,
        payload=payload,
    )


def test_submission_assignment_injection():

    payload = {
        **VALID_COMPLAINT,
        "assigned_officer_id": str(officer_a),
    }

    expect_denied(
        422,
        "POST",
        "/complaints/",
        user_id=citizen_a,
        payload=payload,
    )


def test_update_owner_injection():

    payload = {
        **status_payload(),
        "user_id": str(citizen_b),
    }

    expect_denied(
        422,
        "PATCH",
        status_path(1),
        user_id=officer_a,
        payload=payload,
    )


def test_update_assignment_injection():

    payload = {
        **status_payload(),
        "assigned_officer_id": str(officer_b),
    }

    expect_denied(
        422,
        "PATCH",
        status_path(1),
        user_id=officer_a,
        payload=payload,
    )


# ==================================================
# 11. LIVE ACCOUNT SECURITY
# ==================================================

def test_live_role_demotion():

    # Reuse the existing administrator token.

    test_users.update_one(
        {"_id": admin},
        {"$set": {"role": "citizen"}},
    )

    try:

        expect_denied(
            403,
            "PATCH",
            status_path(1),
            user_id=admin,
            payload=status_payload(),
        )

        assert_visible_complaints(
            admin,
            [],
        )

    finally:

        test_users.update_one(
            {"_id": admin},
            {"$set": {"role": "admin"}},
        )


def test_live_account_deactivation():

    test_users.update_one(
        {"_id": citizen_a},
        {"$set": {"is_active": False}},
    )

    try:

        expect_denied(
            403,
            "GET",
            "/complaints/my",
            user_id=citizen_a,
        )

    finally:

        test_users.update_one(
            {"_id": citizen_a},
            {"$set": {"is_active": True}},
        )


def test_live_officer_reassignment():

    document = test_complaints.find_one({
        "complaint_id": tracking_id(1)
    })

    test_complaints.update_one(
        {"_id": document["_id"]},
        {
            "$set": {
                "assigned_officer_id": officer_b
            }
        },
    )

    try:

        expect_denied(
            404,
            "GET",
            complaint_path(1),
            user_id=officer_a,
        )

        expect_denied(
            404,
            "PATCH",
            status_path(1),
            user_id=officer_a,
            payload=status_payload(),
        )

        expect(
            200,
            "GET",
            complaint_path(1),
            user_id=officer_b,
        )

    finally:

        test_complaints.update_one(
            {"_id": document["_id"]},
            {
                "$set": {
                    "assigned_officer_id": officer_a
                }
            },
        )


# ==================================================
# 12. POSITIVE SECURITY TESTS
# ==================================================

def test_valid_citizen_submission():

    data = expect(
        201,
        "POST",
        "/complaints/",
        user_id=citizen_a,
        payload=VALID_COMPLAINT,
    )

    assert data["user_id"] == str(citizen_a)

    assert data["status"] == "submitted"

    assert data["assigned_officer_id"] is None

    document = test_complaints.find_one({
        "complaint_id": data["complaint_id"]
    })

    assert document is not None

    assert document["user_id"] == citizen_a

    assert document["status_history"][0][
        "changed_by"
    ] == citizen_a


def test_valid_officer_update():

    data = expect(
        200,
        "PATCH",
        status_path(1),
        user_id=officer_a,
        payload=status_payload(),
    )

    assert data["status"] == "in_progress"

    document = test_complaints.find_one({
        "complaint_id": tracking_id(1)
    })

    assert document["user_id"] == citizen_a

    assert document["assigned_officer_id"] == (
        officer_a
    )

    assert document["status_history"][-1][
        "changed_by"
    ] == officer_a


# ==================================================
# 13. FINAL DATABASE INTEGRITY
# ==================================================

def test_final_database_integrity():

    assert test_users.count_documents({}) == 7

    assert test_complaints.count_documents({}) == 7

    assert len(
        test_complaints.distinct("complaint_id")
    ) == 7

    assert test_counters.count_documents({}) == 1

    year = datetime.now(timezone.utc).year

    counter = test_counters.find_one({
        "_id": f"complaint_{year}"
    })

    assert counter["sequence"] == 1

    assert list(
        test_users.find().sort("_id", 1)
    ) == initial_snapshot["users"]

    original_documents = {
        item["complaint_id"]: item
        for item in initial_snapshot["complaints"]
    }

    for number in range(2, 7):

        complaint_id = tracking_id(number)

        document = test_complaints.find_one({
            "complaint_id": complaint_id
        })

        assert document == (
            original_documents[complaint_id]
        )

    document = test_complaints.find_one({
        "complaint_id": tracking_id(1)
    })

    original = original_documents[
        tracking_id(1)
    ]

    assert document["status"] == "in_progress"

    assert document["user_id"] == (
        original["user_id"]
    )

    assert document["assigned_officer_id"] == (
        original["assigned_officer_id"]
    )

    assert len(document["status_history"]) == (
        len(original["status_history"]) + 1
    )

    assert document["status_history"][:-1] == (
        original["status_history"]
    )

    for field in original:

        if field not in {
            "status",
            "updated_at",
            "status_history",
        }:

            assert document[field] == original[field]


# ==================================================
# 14. TEST REGISTRY
# ==================================================

TESTS = [
    ("Anonymous submission denied", test_anonymous_submit),
    ("Anonymous my complaints denied", test_anonymous_my_complaints),
    ("Anonymous listing denied", test_anonymous_list),
    ("Anonymous individual access denied", test_anonymous_individual),
    ("Anonymous status update denied", test_anonymous_update),
    ("Invalid JWT rejected", test_invalid_token),
    ("Tampered JWT rejected", test_tampered_token),
    ("Expired JWT rejected", test_expired_token),
    ("Nonexistent JWT user rejected", test_nonexistent_user),
    ("Inactive citizen denied", test_inactive_citizen),
    ("Inactive officer denied", test_inactive_officer),

    ("Officer submission denied", test_officer_submit_denied),
    ("Admin submission denied", test_admin_submit_denied),
    ("Officer my complaints denied", test_officer_my_complaints_denied),
    ("Admin my complaints denied", test_admin_my_complaints_denied),
    ("Citizen own status update denied", test_citizen_update_own_denied),
    ("Citizen cross status update denied", test_citizen_update_other_denied),

    ("Citizen A listing ownership", test_citizen_a_list),
    ("Citizen B listing ownership", test_citizen_b_list),
    ("Officer A assigned listing", test_officer_a_list),
    ("Officer B assigned listing", test_officer_b_list),
    ("Admin complete listing", test_admin_list),
    ("Citizen A my complaints", test_citizen_a_my_complaints),
    ("Citizen B my complaints", test_citizen_b_my_complaints),
    ("Filtering preserves ownership", test_filter_preserves_ownership),
    ("Query ownership override denied", test_query_cannot_override_owner),

    ("Citizen own complaint access", test_citizen_own_complaint),
    ("Citizen cross complaint denied", test_citizen_other_complaint_denied),
    ("Second citizen cross access denied", test_second_citizen_cross_access_denied),
    ("Officer assigned complaint access", test_officer_assigned_complaint),
    ("Other officer complaint denied", test_officer_other_assignment_denied),
    ("Unassigned complaint access denied", test_officer_unassigned_denied),
    ("Admin individual access", test_admin_individual_access),
    ("Complaint existence protected", test_hidden_and_missing_indistinguishable),

    ("Officer cross update denied", test_officer_cross_update_denied),
    ("Officer unassigned update denied", test_officer_unassigned_update_denied),
    ("Officer rejection denied", test_officer_rejection_denied),
    ("Officer closure denied", test_officer_closure_denied),
    ("Assignment API restriction", test_admin_assignment_api_denied),

    ("Submission owner injection denied", test_submission_owner_injection),
    ("Submission role injection denied", test_submission_role_injection),
    ("Submission assignment injection denied", test_submission_assignment_injection),
    ("Status update owner injection denied", test_update_owner_injection),
    ("Status update assignment injection denied", test_update_assignment_injection),

    ("Existing JWT respects role demotion", test_live_role_demotion),
    ("Existing JWT respects deactivation", test_live_account_deactivation),
    ("Live officer reassignment enforced", test_live_officer_reassignment),

    ("Valid citizen submission ownership", test_valid_citizen_submission),
    ("Valid officer update ownership", test_valid_officer_update),

    ("Final database integrity", test_final_database_integrity),
]

initial_snapshot = {}


# ==================================================
# 15. TEST RUNNER
# ==================================================

def run_tests():

    global initial_snapshot

    passed = 0
    failed = 0

    print(
        "\nRBAC AND OWNERSHIP SECURITY TESTS\n"
    )

    db.command("ping")

    print("MongoDB connection successful")

    print("\nTemporary collections:")

    print(test_users.name)
    print(test_complaints.name)
    print(test_counters.name)

    setup_test_data()

    initial_snapshot = database_snapshot()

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
            patch.object(
                complaint_service,
                "counters_collection",
                test_counters,
            ),
            patch.object(
                complaint_status_service,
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

    print(
        "Stored counter documents:",
        test_counters.count_documents({}),
    )

    print("\nCounter values:")

    for document in test_counters.find():

        print(document)

    print("\nCollections retained for verification:")

    print(test_users.name)
    print(test_complaints.name)
    print(test_counters.name)

    if failed > 0:

        raise SystemExit(1)


if __name__ == "__main__":

    run_tests()
