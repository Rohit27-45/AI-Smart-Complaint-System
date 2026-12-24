
from datetime import datetime, timezone

from pymongo import ReturnDocument

from pymongo.errors import (
    PyMongoError,
    DuplicateKeyError
)

from pymongo.collection import Collection

from app.database.mongodb import counters_collection


class ComplaintIDGenerationError(RuntimeError):

    pass


def generate_complaint_id(
    collection: Collection | None = None,
    *,
    year: int | None = None
) -> str:

    # Use the production counters collection by default
    if collection is None:

        collection = counters_collection

    # Get the current UTC year
    if year is None:

        year = datetime.now(timezone.utc).year

    # Validate the year
    if type(year) is not int or not 1000 <= year <= 9999:

        raise ValueError("Invalid complaint year")

    # Create a separate counter key for each year
    counter_id = f"complaint_{year}"

    try:

        try:

            # Atomically increment the yearly counter
            counter = collection.find_one_and_update(

                {"_id": counter_id},

                {"$inc": {"sequence": 1}},

                upsert=True,

                return_document=ReturnDocument.AFTER
            )

        except DuplicateKeyError:

            # Handle a possible concurrent first-time upsert
            counter = collection.find_one_and_update(

                {"_id": counter_id},

                {"$inc": {"sequence": 1}},

                upsert=False,

                return_document=ReturnDocument.AFTER
            )

    except PyMongoError as error:

        raise ComplaintIDGenerationError(
            "Unable to generate complaint ID"
        ) from error

    # Verify that MongoDB returned a valid counter
    if counter is None:

        raise ComplaintIDGenerationError(
            "Complaint counter was not returned"
        )

    sequence = counter.get("sequence")

    if type(sequence) is not int or sequence < 1:

        raise ComplaintIDGenerationError(
            "Invalid complaint counter sequence"
        )

    # Format and return the complaint ID
    return f"CMP-{year}-{sequence:06d}"
