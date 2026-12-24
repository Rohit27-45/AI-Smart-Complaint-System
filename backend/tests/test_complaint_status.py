
from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo.errors import ConnectionFailure

from app.main import app
from app.database.mongodb import db

from app.core import dependencies

from app.core.jwt_handler import (
    create_access_token,
)

from app.services import complaint_status_service

from app.models.complaint_model import (
    create_complaint_document,
)

from app.schemas.complaint_schema import (
    ComplaintCreate,
)


# ==================================================
# 1. TEMPORARY COLLECTIONS
# ==================================================

suffix = uuid4().hex

test_users = db[f"test_users_{suffix}"]

test_complaints = db[
    f"test_complaints_{suffix}"
]


# ==================================================
# 2. TEMPORARY USERS
# ==================================================

citizen = ObjectId()
officer_a = ObjectId()
officer_b = ObjectId()
admin = ObjectId()
inactive_officer = ObjectId()

USER_ROLES = {
    citizen: "citizen",
    officer_a: "officer",
    officer_b: "officer",
    admin: "admin",
    inactive_officer: "officer",
}

TOKENS = {
    user_id: create_access_token(str(user_id))
    for user_id in USER_ROLES
}


# ==================================================
# 3. CREATE TEST DATA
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
            "is_active": (
                user_id != inactive_officer
            ),
            "created_at": now,
        })

    test_users.insert_many(users)

    sample = ComplaintCreate(
        title="Public water pipeline damage",
        description=(
            "A damaged public water pipeline "
            "requires maintenance and repair."
        ),
        location="Mangalore, Karnataka",
    )

    fixtures = [
        (1, "assigned", officer_a),
        (2, "submitted", None),
        (3, "assigned", officer_b),
        (4, "assigned", officer_a),
        (5, "in_progress", officer_a),
        (6, "submitted", None),
        (7, "assigned", None),
        (8, "assigned", officer_a),
    ]

    documents = []

    for number, initial_status, officer in fixtures:

        document = create_complaint_document(
            complaint_data=sample,
            user_id=str(citizen),
            complaint_id=f"CMP-2098-{number:06d}",
        )

        document["_id"] = ObjectId()

        document["assigned_officer_id"] = officer

        document["status"] = initial_status

        if initial_status != "submitted":

            document["status_history"].append({
                "from_status": "submitted",
                "to_status": "assigned",
                "changed_by": admin,
                "remarks": "Test complaint assignment",
                "changed_at": datetime.now(
                    timezone.utc
                ),
            })

        if initial_status == "in_progress":

            document["status_history"].append({
                "from_status": "assigned",
                "to_status": "in_progress",
                "changed_by": officer_a,
                "remarks": "Test repair work started",
                "changed_at": datetime.now(
                    timezone.utc
                ),
            })

        document["updated_at"] = (
            document["status_history"][-1][
                "changed_at"
            ]
        )

        documents.append(document)

    test_complaints.insert_many(documents)


# ==================================================
# 4. REQUEST HELPERS
# ==================================================

client = TestClient(app)


def tracking_id(number):

    return f"CMP-2098-{number:06d}"


def get_document(number):

    return test_complaints.find_one({
        "complaint_id": tracking_id(number)
    })


def request(
    number=1,
    user_id=officer_a,
    new_status="in_progress",
    remarks="Repair work started",
    payload=None,
    token=None,
    complaint_id=None,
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

    if payload is None:

        payload = {
            "status": new_status,
            "remarks": remarks,
        }

    if complaint_id is None:

        complaint_id = tracking_id(number)

    return client.patch(
        f"/complaints/{complaint_id}/status",
        json=payload,
        headers=headers,
    )


def expect(expected_status, **kwargs):

    response = request(**kwargs)

    assert response.status_code == expected_status, (
        f"Expected {expected_status}, "
        f"received {response.status_code}: "
        f"{response.text}"
    )

    return response.json()


def expect_rejection(
    expected_status,
    number=1,
    **kwargs,
):

    before = get_document(number)

    expect(
        expected_status,
        number=number,
        **kwargs,
    )

    after = get_document(number)

    assert before == after, (
        "Rejected request modified the complaint"
    )


# ==================================================
# 5. AUTHENTICATION AND AUTHORIZATION
# ==================================================

def test_missing_token():

    expect_rejection(
        401,
        user_id=None,
    )


def test_invalid_token():

    expect_rejection(
        401,
        token="invalid.jwt.token",
    )


def test_inactive_officer():

    expect_rejection(
        403,
        user_id=inactive_officer,
    )


def test_citizen_denied():

    expect_rejection(
        403,
        user_id=citizen,
    )


def test_other_officer_denied():

    expect_rejection(
        404,
        number=3,
        user_id=officer_a,
    )


def test_unassigned_officer_denied():

    expect_rejection(
        404,
        number=2,
        user_id=officer_a,
    )


# ==================================================
# 6. REQUEST VALIDATION
# ==================================================

def test_invalid_id():

    expect_rejection(
        422,
        complaint_id="invalid-id",
    )


def test_nonexistent_complaint():

    expect(
        404,
        number=999,
        user_id=admin,
    )


def test_invalid_status():

    expect_rejection(
        422,
        new_status="invalid_status",
    )


def test_missing_status():

    expect_rejection(
        422,
        payload={
            "remarks": "Test status update"
        },
    )


def test_short_remarks():

    expect_rejection(
        422,
        remarks="Bad",
    )


def test_extra_field():

    expect_rejection(
        422,
        payload={
            "status": "in_progress",
            "remarks": "Repair work started",
            "assigned_officer_id": str(officer_b),
        },
    )


# ==================================================
# 7. INVALID TRANSITIONS
# ==================================================

def test_submitted_to_progress_denied():

    expect_rejection(
        409,
        number=2,
        user_id=admin,
    )


def test_assignment_endpoint_denied():

    expect_rejection(
        409,
        number=2,
        user_id=admin,
        new_status="assigned",
    )


def test_assigned_to_resolved_denied():

    expect_rejection(
        409,
        new_status="resolved",
    )


def test_officer_close_denied():

    expect_rejection(
        403,
        new_status="closed",
    )


def test_officer_reject_denied():

    expect_rejection(
        403,
        new_status="rejected",
    )


def test_missing_resolution_remarks():

    expect_rejection(
        422,
        number=5,
        new_status="resolved",
        remarks=None,
    )


def test_missing_rejection_remarks():

    expect_rejection(
        422,
        number=6,
        user_id=admin,
        new_status="rejected",
        remarks=None,
    )


def test_missing_assignment_denied():

    expect_rejection(
        409,
        number=7,
        user_id=admin,
    )


# ==================================================
# 8. SUCCESSFUL STATUS UPDATES
# ==================================================

def test_officer_start_work():

    data = expect(200)

    assert data["status"] == "in_progress"

    document = get_document(1)

    assert document["status"] == "in_progress"

    assert document["resolved_at"] is None

    assert document["closed_at"] is None


def test_progress_history():

    document = get_document(1)

    history = document["status_history"]

    assert len(history) == 3

    latest = history[-1]

    assert latest["from_status"] == "assigned"

    assert latest["to_status"] == "in_progress"

    assert latest["changed_by"] == officer_a

    assert latest["remarks"] == "Repair work started"

    assert latest["changed_at"] == document["updated_at"]


def test_same_status_denied():

    expect_rejection(
        409,
        new_status="in_progress",
    )


def test_officer_resolve():

    data = expect(
        200,
        new_status="resolved",
        remarks="Water pipeline successfully repaired",
    )

    assert data["status"] == "resolved"

    assert data["resolution_remarks"] == (
        "Water pipeline successfully repaired"
    )

    assert data["resolved_at"] is not None


def test_resolution_timestamps():

    document = get_document(1)

    assert document["resolved_at"] is not None

    assert document["closed_at"] is None

    assert document["resolved_at"] == (
        document["updated_at"]
    )

    assert document["status_history"][-1][
        "changed_at"
    ] == document["resolved_at"]


def test_officer_cannot_close_resolved():

    expect_rejection(
        403,
        new_status="closed",
    )


def test_admin_close():

    data = expect(
        200,
        user_id=admin,
        new_status="closed",
        remarks="Resolution reviewed and accepted",
    )

    assert data["status"] == "closed"

    assert data["closed_at"] is not None

    assert data["resolved_at"] is not None


def test_closed_history():

    document = get_document(1)

    history = document["status_history"]

    assert len(history) == 5

    assert [
        item["to_status"]
        for item in history
    ] == [
        "submitted",
        "assigned",
        "in_progress",
        "resolved",
        "closed",
    ]

    assert history[-1]["changed_by"] == admin

    assert document["closed_at"] >= (
        document["resolved_at"]
    )

    assert document["closed_at"] == (
        document["updated_at"]
    )

    assert document["resolution_remarks"] == (
        "Water pipeline successfully repaired"
    )


def test_closed_terminal():

    expect_rejection(
        409,
        user_id=admin,
        new_status="in_progress",
    )


def test_admin_reject_submitted():

    data = expect(
        200,
        number=2,
        user_id=admin,
        new_status="rejected",
        remarks="Duplicate complaint already registered",
    )

    assert data["status"] == "rejected"

    document = get_document(2)

    assert document["status_history"][-1][
        "remarks"
    ] == "Duplicate complaint already registered"

    assert document["resolved_at"] is None

    assert document["closed_at"] is None


def test_rejected_terminal():

    expect_rejection(
        409,
        number=2,
        user_id=admin,
        new_status="in_progress",
    )


def test_admin_start_work():

    data = expect(
        200,
        number=3,
        user_id=admin,
    )

    assert data["status"] == "in_progress"


def test_admin_resolve():

    data = expect(
        200,
        number=3,
        user_id=admin,
        new_status="resolved",
        remarks="Maintenance work verified",
    )

    assert data["status"] == "resolved"


def test_admin_reject_assigned():

    data = expect(
        200,
        number=4,
        user_id=admin,
        new_status="rejected",
        remarks="Complaint outside service jurisdiction",
    )

    assert data["status"] == "rejected"


# ==================================================
# 9. DATABASE FAILURE AND CONCURRENCY
# ==================================================

def test_database_read_failure():

    original = type(test_complaints).find_one

    def simulated_find_one(
        collection,
        *args,
        **kwargs,
    ):

        if collection.name == test_complaints.name:

            raise ConnectionFailure(
                "Simulated database read failure"
            )

        return original(
            collection,
            *args,
            **kwargs,
        )

    before = get_document(8)

    with patch.object(
        type(test_complaints),
        "find_one",
        new=simulated_find_one,
    ):

        expect(
            503,
            number=8,
        )

    assert get_document(8) == before


def test_database_write_failure():

    before = get_document(8)

    with patch.object(
        type(test_complaints),
        "find_one_and_update",
        side_effect=ConnectionFailure(
            "Simulated database write failure"
        ),
    ):

        expect(
            503,
            number=8,
        )

    assert get_document(8) == before


def test_concurrent_conflict():

    before = get_document(8)

    with patch.object(
        type(test_complaints),
        "find_one_and_update",
        return_value=None,
    ):

        expect(
            409,
            number=8,
        )

    assert get_document(8) == before


def test_concurrent_status_updates():

    before = get_document(8)

    def worker(_):

        return request(
            number=8,
            new_status="in_progress",
        ).status_code

    with ThreadPoolExecutor(
        max_workers=5
    ) as executor:

        results = list(
            executor.map(worker, range(5))
        )

    assert results.count(200) == 1, results

    assert results.count(409) == 4, results

    after = get_document(8)

    assert after["status"] == "in_progress"

    assert len(after["status_history"]) == (
        len(before["status_history"]) + 1
    )


# ==================================================
# 10. FINAL DATABASE INTEGRITY
# ==================================================

def test_database_integrity():

    assert test_users.count_documents({}) == 5

    assert test_complaints.count_documents({}) == 8

    assert len(
        test_complaints.distinct("complaint_id")
    ) == 8

    expected_statuses = {
        1: "closed",
        2: "rejected",
        3: "resolved",
        4: "rejected",
        5: "in_progress",
        6: "submitted",
        7: "assigned",
        8: "in_progress",
    }

    for number, expected_status in (
        expected_statuses.items()
    ):

        document = get_document(number)

        assert document["status"] == expected_status

        assert document["user_id"] == citizen

        history = document["status_history"]

        assert history[-1]["to_status"] == (
            expected_status
        )

        for index in range(1, len(history)):

            assert history[index]["from_status"] == (
                history[index - 1]["to_status"]
            )

        for item in history:

            assert test_users.find_one({
                "_id": item["changed_by"]
            }) is not None

    assert get_document(3)[
        "assigned_officer_id"
    ] == officer_b

    assert get_document(5) == initial_documents[5]

    assert get_document(6) == initial_documents[6]

    assert get_document(7) == initial_documents[7]


# ==================================================
# 11. TEST RUNNER
# ==================================================

TESTS = [
    ("Missing JWT rejected", test_missing_token),
    ("Invalid JWT rejected", test_invalid_token),
    ("Inactive officer rejected", test_inactive_officer),
    ("Citizen status update denied", test_citizen_denied),
    ("Other officer complaint denied", test_other_officer_denied),
    ("Unassigned complaint denied", test_unassigned_officer_denied),

    ("Invalid complaint ID rejected", test_invalid_id),
    ("Nonexistent complaint rejected", test_nonexistent_complaint),
    ("Invalid status rejected", test_invalid_status),
    ("Missing status rejected", test_missing_status),
    ("Short remarks rejected", test_short_remarks),
    ("Unauthorized extra field rejected", test_extra_field),

    ("Submitted to progress denied", test_submitted_to_progress_denied),
    ("Assignment through status API denied", test_assignment_endpoint_denied),
    ("Assigned to resolved denied", test_assigned_to_resolved_denied),
    ("Officer closure denied", test_officer_close_denied),
    ("Officer rejection denied", test_officer_reject_denied),
    ("Missing resolution remarks rejected", test_missing_resolution_remarks),
    ("Missing rejection remarks rejected", test_missing_rejection_remarks),
    ("Missing officer assignment rejected", test_missing_assignment_denied),

    ("Officer starts complaint processing", test_officer_start_work),
    ("Progress status history", test_progress_history),
    ("Duplicate status update denied", test_same_status_denied),
    ("Officer resolves complaint", test_officer_resolve),
    ("Resolution timestamps verified", test_resolution_timestamps),
    ("Officer cannot close resolved complaint", test_officer_cannot_close_resolved),
    ("Admin closes complaint", test_admin_close),
    ("Complete status history verified", test_closed_history),
    ("Closed complaint is terminal", test_closed_terminal),
    ("Admin rejects submitted complaint", test_admin_reject_submitted),
    ("Rejected complaint is terminal", test_rejected_terminal),
    ("Admin starts complaint processing", test_admin_start_work),
    ("Admin resolves complaint", test_admin_resolve),
    ("Admin rejects assigned complaint", test_admin_reject_assigned),

    ("Database read failure handling", test_database_read_failure),
    ("Database write failure handling", test_database_write_failure),
    ("Concurrent conflict handling", test_concurrent_conflict),
    ("Concurrent status updates", test_concurrent_status_updates),

    ("Final database integrity", test_database_integrity),
]

initial_documents = {}


def run_tests():

    passed = 0
    failed = 0

    print("\nCOMPLAINT STATUS MANAGEMENT TESTS\n")

    db.command("ping")

    print("MongoDB connection successful")

    print("\nTemporary collections:")

    print(test_users.name)
    print(test_complaints.name)

    setup_test_data()

    for number in range(1, 9):

        initial_documents[number] = get_document(
            number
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

    print("\nFinal complaint statuses:")

    for number in range(1, 9):

        document = get_document(number)

        print(
            document["complaint_id"],
            document["status"],
        )

    print("\nCollections retained for verification:")

    print(test_users.name)
    print(test_complaints.name)

    if failed > 0:

        raise SystemExit(1)


if __name__ == "__main__":

    run_tests()
