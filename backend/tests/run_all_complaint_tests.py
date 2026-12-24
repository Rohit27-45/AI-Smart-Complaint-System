
import re
import sys
import time
import subprocess

from pathlib import Path
from datetime import datetime, timezone

from app.database.mongodb import db


# ==================================================
# 1. PROJECT CONFIGURATION
# ==================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]

PRODUCTION_COLLECTIONS = (
    "users",
    "complaints",
    "counters",
)

TEST_COLLECTION_PATTERN = re.compile(
    r"test_(users|complaints|counters)_[0-9a-f]{32}"
)


# ==================================================
# 2. REGISTER TESTING MODULES
# ==================================================

TEST_MODULES = [
    {
        "name": "Complaint Schema Validation",
        "module": "tests.test_complaint_schema",
        "expected_tests": 20,
    },
    {
        "name": "Complaint Model Validation",
        "module": "tests.test_complaint_model",
        "expected_tests": 15,
    },
    {
        "name": "Complaint ID Generation",
        "module": "tests.test_complaint_id_generator",
        "expected_tests": 15,
    },
    {
        "name": "Complaint Submission Service",
        "module": "tests.test_complaint_service",
        "expected_tests": 21,
    },
    {
        "name": "Complaint Submission API",
        "module": "tests.test_complaint_api",
        "expected_tests": 25,
    },
    {
        "name": "Complaint Retrieval API",
        "module": "tests.test_complaint_retrieval",
        "expected_tests": 39,
    },
    {
        "name": "Complaint Status Management",
        "module": "tests.test_complaint_status",
        "expected_tests": 39,
    },
    {
        "name": "RBAC and Ownership Security",
        "module": "tests.test_complaint_security",
        "expected_tests": 50,
    },
]


# ==================================================
# 3. DATABASE SNAPSHOT
# ==================================================

def get_production_snapshot():

    snapshot = {}

    for name in PRODUCTION_COLLECTIONS:

        collection = db[name]

        snapshot[name] = {
            "documents": list(
                collection.find().sort("_id", 1)
            ),
            "indexes": collection.index_information(),
        }

    return snapshot


def print_production_counts(snapshot):

    for name, data in snapshot.items():

        print(
            f"{name:<15}"
            f"Documents: {len(data['documents']):<5}"
            f"Indexes: {len(data['indexes'])}"
        )


# ==================================================
# 4. TEMPORARY COLLECTION DISCOVERY
# ==================================================

def get_test_collections():

    return {
        name
        for name in db.list_collection_names()
        if TEST_COLLECTION_PATTERN.fullmatch(name)
    }


# ==================================================
# 5. EXTRACT TEST RESULTS
# ==================================================

def extract_test_results(output):

    total_matches = re.findall(
        r"^\s*Total(?:\s+tests)?\s*:\s*(\d+)\s*$",
        output,
        flags=re.MULTILINE | re.IGNORECASE,
    )

    passed_matches = re.findall(
        r"^\s*Passed\s*:\s*(\d+)\s*$",
        output,
        flags=re.MULTILINE | re.IGNORECASE,
    )

    failed_matches = re.findall(
        r"^\s*Failed\s*:\s*(\d+)\s*$",
        output,
        flags=re.MULTILINE | re.IGNORECASE,
    )

    if (
        total_matches
        and passed_matches
        and failed_matches
    ):

        return {
            "total": int(total_matches[-1]),
            "passed": int(passed_matches[-1]),
            "failed": int(failed_matches[-1]),
        }

    # Fallback for modules using PASS/FAIL lines.

    passed = len(
        re.findall(
            r"^\s*\[PASS\]",
            output,
            flags=re.MULTILINE,
        )
    )

    failed = len(
        re.findall(
            r"^\s*\[FAIL\]",
            output,
            flags=re.MULTILINE,
        )
    )

    if passed or failed:

        return {
            "total": passed + failed,
            "passed": passed,
            "failed": failed,
        }

    return None


# ==================================================
# 6. EXECUTE INDIVIDUAL TEST MODULE
# ==================================================

def run_test_module(test_config):

    name = test_config["name"]

    module = test_config["module"]

    expected_tests = test_config["expected_tests"]

    print("\n" + "=" * 70)

    print(f"RUNNING: {name}")

    print(f"Expected tests: {expected_tests}")

    print("=" * 70, flush=True)

    start_time = time.perf_counter()

    try:

        result = subprocess.run(
            [sys.executable, "-m", module],
            cwd=BACKEND_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )

        duration = (
            time.perf_counter() - start_time
        )

        if result.stdout:

            print(result.stdout)

        if result.stderr:

            print("\nModule messages:")

            print(result.stderr)

        counts = extract_test_results(
            result.stdout
        )

        if counts is None:

            print(
                "WARNING: Unable to verify "
                "individual test counts."
            )

            return {
                "name": name,
                "expected": expected_tests,
                "passed": None,
                "failed": None,
                "duration": duration,
                "success": False,
                "status": "UNVERIFIED",
            }

        success = (
            result.returncode == 0
            and counts["total"] == expected_tests
            and counts["passed"] == expected_tests
            and counts["failed"] == 0
        )

        return {
            "name": name,
            "expected": expected_tests,
            "passed": counts["passed"],
            "failed": counts["failed"],
            "duration": duration,
            "success": success,
            "status": (
                "PASS" if success else "FAIL"
            ),
        }

    except subprocess.TimeoutExpired:

        return {
            "name": name,
            "expected": expected_tests,
            "passed": None,
            "failed": None,
            "duration": (
                time.perf_counter() - start_time
            ),
            "success": False,
            "status": "TIMEOUT",
        }

    except Exception as error:

        print(f"Module execution error: {error}")

        return {
            "name": name,
            "expected": expected_tests,
            "passed": None,
            "failed": None,
            "duration": (
                time.perf_counter() - start_time
            ),
            "success": False,
            "status": "ERROR",
        }


# ==================================================
# 7. FINAL TEST SUMMARY
# ==================================================

def print_final_summary(results):

    print("\n" + "=" * 95)

    print("FINAL COMPLAINT MANAGEMENT TEST SUMMARY")

    print("=" * 95)

    print(
        f"{'Testing Module':<36}"
        f"{'Expected':>10}"
        f"{'Passed':>10}"
        f"{'Failed':>10}"
        f"{'Time':>12}"
        f"{'Status':>14}"
    )

    print("-" * 95)

    for result in results:

        passed = (
            str(result["passed"])
            if result["passed"] is not None
            else "N/A"
        )

        failed = (
            str(result["failed"])
            if result["failed"] is not None
            else "N/A"
        )

        duration = f"{result['duration']:.2f}s"

        print(
            f"{result['name']:<36}"
            f"{result['expected']:>10}"
            f"{passed:>10}"
            f"{failed:>10}"
            f"{duration:>12}"
            f"{result['status']:>14}"
        )

    print("-" * 95)

    expected = sum(
        item["expected"]
        for item in results
    )

    passed = sum(
        item["passed"] or 0
        for item in results
    )

    failed = sum(
        item["failed"] or 0
        for item in results
    )

    successful_modules = sum(
        item["success"]
        for item in results
    )

    unverified_modules = sum(
        item["passed"] is None
        for item in results
    )

    print(f"Expected tests       : {expected}")

    print(f"Confirmed passed     : {passed}")

    print(f"Confirmed failed     : {failed}")

    print(
        f"Successful modules   : "
        f"{successful_modules}/{len(results)}"
    )

    print(
        f"Unverified modules   : "
        f"{unverified_modules}"
    )

    return all(
        item["success"]
        for item in results
    )


# ==================================================
# 8. MASTER TEST RUNNER
# ==================================================

def run_all_tests():

    start_time = time.perf_counter()

    print("\n" + "=" * 70)

    print("AI SMART COMPLAINT SYSTEM")

    print("PHASE 4 - FINAL COMPLAINT MANAGEMENT TESTING")

    print("=" * 70)

    print(
        "Started:",
        datetime.now(timezone.utc).isoformat(),
    )

    print("Python:", sys.version.split()[0])

    print("Backend directory:", BACKEND_DIR)

    # Verify MongoDB connectivity.

    db.command("ping")

    print("\nMongoDB connection successful")

    # Check for old temporary collections.

    existing_test_collections = (
        get_test_collections()
    )

    if existing_test_collections:

        print(
            "\nExisting temporary collections found:"
        )

        for name in sorted(
            existing_test_collections
        ):

            print(name)

        print(
            "\nVerify and remove old test collections "
            "before starting the final suite."
        )

        raise SystemExit(1)

    # Capture original application data.

    print("\nOriginal application database:")

    before_snapshot = (
        get_production_snapshot()
    )

    print_production_counts(
        before_snapshot
    )

    results = []

    database_unchanged = True

    # Execute every testing module.

    for test_config in TEST_MODULES:

        result = run_test_module(
            test_config
        )

        results.append(result)

        # Check production data after every module.

        current_snapshot = (
            get_production_snapshot()
        )

        if current_snapshot != before_snapshot:

            database_unchanged = False

            print(
                "\nCRITICAL: Original application "
                "database changed during testing."
            )

            print(
                "Remaining tests cancelled. "
                "Investigate before continuing."
            )

            break

    # Print testing summary.

    all_modules_passed = (
        print_final_summary(results)
    )

    all_modules_executed = (
        len(results) == len(TEST_MODULES)
    )

    # Verify original application database.

    after_snapshot = (
        get_production_snapshot()
    )

    database_unchanged = (
        database_unchanged
        and before_snapshot == after_snapshot
    )

    print("\n" + "=" * 70)

    print("APPLICATION DATABASE INTEGRITY")

    print("=" * 70)

    print_production_counts(
        after_snapshot
    )

    if database_unchanged:

        print(
            "\n[PASS] Original application data "
            "and indexes remain unchanged."
        )

    else:

        print(
            "\n[FAIL] Original application "
            "database was modified."
        )

    # Identify temporary test collections.

    new_test_collections = (
        get_test_collections()
        - existing_test_collections
    )

    print("\n" + "=" * 70)

    print("TEMPORARY TEST COLLECTIONS")

    print("=" * 70)

    for name in sorted(
        new_test_collections
    ):

        print(
            f"{name}: "
            f"{db[name].count_documents({})} documents"
        )

    print(
        "\nTotal temporary collections:",
        len(new_test_collections),
    )

    # Display final result.

    duration = (
        time.perf_counter() - start_time
    )

    final_success = (
        all_modules_passed
        and all_modules_executed
        and database_unchanged
    )

    print("\n" + "=" * 70)

    print(
        "Total execution time:",
        f"{duration:.2f} seconds",
    )

    if final_success:

        print("FINAL RESULT: ALL TESTS PASSED")

    else:

        print(
            "FINAL RESULT: TESTING FAILED "
            "OR INCOMPLETE"
        )

    print("=" * 70)

    print(
        "\nTemporary collections retained "
        "for manual verification."
    )

    if not final_success:

        raise SystemExit(1)


if __name__ == "__main__":

    run_all_tests()
