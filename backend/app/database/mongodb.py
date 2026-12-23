
from pymongo import MongoClient, ASCENDING
from app.config.settings import MONGODB_URI, DATABASE_NAME


client = MongoClient(MONGODB_URI)

db = client[DATABASE_NAME]

users_collection = db["users"]


def create_indexes():
    users_collection.create_index(
        [("email", ASCENDING)],
        unique=True
    )
