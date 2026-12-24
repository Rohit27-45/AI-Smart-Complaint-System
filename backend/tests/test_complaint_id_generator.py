
import re

from datetime import datetime, timezone

from concurrent.futures import ThreadPoolExecutor

from uuid import uuid4

from unittest.mock import Mock

from pymongo.errors import (
    ConnectionFailure,
    DuplicateKeyError
)

from app.database.mongodb import db

from app.utils.complaint_id_generator import (
    generate_complaint_id,
    ComplaintIDGenerationError
)


# Create an isolated testing collection

test_collection_name = (
    f"test_counters_{uuid4().hex}"
)

test_collection = db[test_collection_name]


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


# Test 1: Automatic counter creation

def test_counter_creation():

    result = generate_complaint_id(
        test_collection,
        year=2026
    )

    assert result == "CMP-2026-000001"

    counter = test_collection.find_one(
        {"_id": "complaint_2026"}
    )

    assert counter is not None

    assert counter["sequence"] == 1


# Test 2: Complaint ID format

def test_id_format():

    result = generate_complaint_id(
        test_collection,
        year=2030
    )

    assert re.fullmatch(
        r"CMP-\d{4}-\d{6,}",
        result
    )


# Test 3: Sequential increment

def test_sequential_increment():

    results = [

        generate_complaint_id(
            test_collection,
            year=2031
        )

        for _ in range(5)
    ]

    expected = [

        f"CMP-2031-{number:06d}"

        for number in range(1, 6)
    ]

    assert results == expected


# Test 4: Counter persistence

def test_counter_persistence():

    generate_complaint_id(
        test_collection,
        year=2032
    )

    # Obtain another reference to the same collection
    another_reference = db[test_collection_name]

    result = generate_complaint_id(
        another_reference,
        year=2032
    )

    assert result == "CMP-2032-000002"

    counter = another_reference.find_one(
        {"_id": "complaint_2032"}
    )

    assert counter["sequence"] == 2


# Test 5: Separate yearly counters

def test_yearly_counters():

    first = generate_complaint_id(
        test_collection,
        year=2033
    )

    second = generate_complaint_id(
        test_collection,
        year=2034
    )

    assert first == "CMP-2033-000001"

    assert second == "CMP-2034-000001"


# Test 6: Return to previous year

def test_previous_year():

    generate_complaint_id(
        test_collection,
        year=2035
    )

    generate_complaint_id(
        test_collection,
        year=2036
    )

    result = generate_complaint_id(
        test_collection,
        year=2035
    )

    assert result == "CMP-2035-000002"


# Test 7: Automatic UTC year selection

def test_current_year():

    before_year = datetime.now(
        timezone.utc
    ).year

    result = generate_complaint_id(
        test_collection
    )

    after_year = datetime.now(
        timezone.utc
    ).year

    generated_year = int(result.split("-")[1])

    assert generated_year in {
        before_year,
        after_year
    }


# Test 8: Six-digit padding

def test_zero_padding():

    test_collection.insert_one({

        "_id": "complaint_2037",

        "sequence": 99
    })

    result = generate_complaint_id(
        test_collection,
        year=2037
    )

    assert result == "CMP-2037-000100"


# Test 9: Large sequence handling

def test_large_sequence():

    test_collection.insert_one({

        "_id": "complaint_2038",

        "sequence": 999999
    })

    result = generate_complaint_id(
        test_collection,
        year=2038
    )

    assert result == "CMP-2038-1000000"


# Test 10: Invalid year rejection

def test_invalid_year():

    invalid_years = [

        999,

        10000,

        "2026",

        2026.5,

        True
    ]

    for invalid_year in invalid_years:

        try:

            generate_complaint_id(
                test_collection,
                year=invalid_year
            )

        except ValueError:

            continue

        raise AssertionError(
            f"Invalid year accepted: {invalid_year}"
        )


# Test 11: Concurrent ID generation

def test_concurrent_generation():

    year = 2040

    total_requests = 50

    # Initialize the counter
    test_collection.insert_one({

        "_id": f"complaint_{year}",

        "sequence": 0
    })

    def generate_id(_):

        return generate_complaint_id(
            test_collection,
            year=year
        )

    with ThreadPoolExecutor(
        max_workers=10
    ) as executor:

        results = list(

            executor.map(
                generate_id,
                range(total_requests)
            )
        )

    # Verify that all requests returned IDs
    assert len(results) == total_requests

    # Verify that all IDs are unique
    assert len(set(results)) == total_requests

    expected = {

        f"CMP-{year}-{number:06d}"

        for number in range(
            1,
            total_requests + 1
        )
    }

    assert set(results) == expected

    counter = test_collection.find_one(
        {"_id": f"complaint_{year}"}
    )

    assert counter["sequence"] == total_requests


# Test 12: Concurrent first-time counter creation

def test_concurrent_first_creation():

    year = 2041

    total_requests = 20

    def generate_id(_):

        return generate_complaint_id(
            test_collection,
            year=year
        )

    with ThreadPoolExecutor(
        max_workers=10
    ) as executor:

        results = list(

            executor.map(
                generate_id,
                range(total_requests)
            )
        )

    assert len(results) == total_requests

    assert len(set(results)) == total_requests

    expected = {

        f"CMP-{year}-{number:06d}"

        for number in range(
            1,
            total_requests + 1
        )
    }

    assert set(results) == expected

    counter = test_collection.find_one(
        {"_id": f"complaint_{year}"}
    )

    assert counter["sequence"] == total_requests


# Test 13: Database failure handling

def test_database_failure():

    mock_collection = Mock()

    mock_collection.find_one_and_update.side_effect = (
        ConnectionFailure("Simulated connection failure")
    )

    try:

        generate_complaint_id(
            mock_collection,
            year=2026
        )

    except ComplaintIDGenerationError as error:

        assert str(error) == (
            "Unable to generate complaint ID"
        )

        assert isinstance(
            error.__cause__,
            ConnectionFailure
        )

        return

    raise AssertionError(
        "Expected database failure exception"
    )


# Test 14: Duplicate-key fallback

def test_duplicate_key_fallback():

    mock_collection = Mock()

    mock_collection.find_one_and_update.side_effect = [

        DuplicateKeyError(
            "Simulated concurrent upsert"
        ),

        {
            "_id": "complaint_2026",
            "sequence": 2
        }
    ]

    result = generate_complaint_id(
        mock_collection,
        year=2026
    )

    assert result == "CMP-2026-000002"

    assert (
        mock_collection
        .find_one_and_update
        .call_count == 2
    )

    second_call = (
        mock_collection
        .find_one_and_update
        .call_args_list[1]
    )

    assert second_call.kwargs["upsert"] is False


# Test 15: Invalid counter response handling

def test_invalid_counter():

    invalid_responses = [

        None,

        {},

        {"sequence": 0},

        {"sequence": -1},

        {"sequence": "1"},

        {"sequence": True}
    ]

    for response in invalid_responses:

        mock_collection = Mock()

        mock_collection.find_one_and_update.return_value = (
            response
        )

        try:

            generate_complaint_id(
                mock_collection,
                year=2026
            )

        except ComplaintIDGenerationError:

            continue

        raise AssertionError(
            f"Invalid counter accepted: {response}"
        )


# List of tests

tests = [

    ("Automatic counter creation", test_counter_creation),

    ("Complaint ID format", test_id_format),

    ("Sequential increment", test_sequential_increment),

    ("Counter persistence", test_counter_persistence),

    ("Separate yearly counters", test_yearly_counters),

    ("Previous year sequence preserved", test_previous_year),

    ("Automatic UTC year selection", test_current_year),

    ("Six-digit zero padding", test_zero_padding),

    ("Large sequence handling", test_large_sequence),

    ("Invalid years rejected", test_invalid_year),

    ("Concurrent generation - 50 unique IDs",
     test_concurrent_generation),

    ("Concurrent first creation - 20 unique IDs",
     test_concurrent_first_creation),

    ("Database failure handling", test_database_failure),

    ("Duplicate-key fallback", test_duplicate_key_fallback),

    ("Invalid counter responses rejected",
     test_invalid_counter)
]


if __name__ == "__main__":

    print("\nCOMPLAINT ID GENERATOR TESTS\n")

    print(f"Testing collection: {test_collection_name}\n")

    # Verify database connectivity
    db.command("ping")

    try:

        for name, test_function in tests:

            run_test(name, test_function)

        print("\n" + "=" * 50)

        print(f"Total tests : {passed + failed}")

        print(f"Passed      : {passed}")

        print(f"Failed      : {failed}")

        print("=" * 50)

        # Preserve test collection for Atlas verification
        print("\nTest collection retained for verification:")

        print(test_collection_name)

    except KeyboardInterrupt:

        print("\nTesting interrupted.")

        raise

    if failed:

        raise SystemExit(1)
