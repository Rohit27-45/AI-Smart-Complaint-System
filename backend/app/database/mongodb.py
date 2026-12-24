from pymongo import MongoClient, ASCENDING, DESCENDING
from app.config.settings import MONGODB_URI, DATABASE_NAME


# MongoDB Connection

client = MongoClient(MONGODB_URI)

db = client[DATABASE_NAME]


# Database Collections

users_collection = db["users"]

complaints_collection = db["complaints"]

counters_collection = db["counters"]


# User Indexes

def create_indexes():

    users_collection.create_index(
        [("email", ASCENDING)],
        unique=True
    )


# Complaint Indexes

def create_complaint_indexes():

    # Unique complaint ID
    complaints_collection.create_index(
        [("complaint_id", ASCENDING)],
        unique=True,
        name="unique_complaint_id"
    )

    # Retrieve complaints submitted by a citizen
    complaints_collection.create_index(
        [
            ("user_id", ASCENDING),
            ("created_at", DESCENDING)
        ],
        name="user_created_at_index"
    )

    # Retrieve complaints assigned to an officer
    complaints_collection.create_index(
        [
            ("assigned_officer_id", ASCENDING),
            ("status", ASCENDING)
        ],
        name="officer_status_index"
    )

    # Retrieve complaints assigned to a department
    complaints_collection.create_index(
        [
            ("department_id", ASCENDING),
            ("status", ASCENDING)
        ],
        name="department_status_index"
    )

    # Filter complaints by status and creation date
    complaints_collection.create_index(
        [
            ("status", ASCENDING),
            ("created_at", DESCENDING)
        ],
        name="status_created_at_index"
    )

    # Retrieve recent complaints
    complaints_collection.create_index(
        [("created_at", DESCENDING)],
        name="created_at_index"
    )