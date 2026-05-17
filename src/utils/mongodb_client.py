"""MongoDB Atlas client — singleton connection via MONGODB_URI env variable."""

import logging
import os
from typing import Optional

import certifi
import pymongo
import pymongo.errors
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.database import Database

load_dotenv()

logger = logging.getLogger(__name__)

_client: Optional[MongoClient] = None


def get_client() -> MongoClient:
    """Return a cached MongoClient, creating it on first call.

    Returns:
        A connected MongoClient instance.

    Raises:
        ValueError: If MONGODB_URI is not set.
        pymongo.errors.ConnectionFailure: If the connection cannot be established.
    """
    global _client

    if _client is not None:
        return _client

    uri = os.getenv("MONGODB_URI")
    if not uri:
        raise ValueError("MONGODB_URI environment variable is not set")

    try:
        _client = MongoClient(uri, serverSelectionTimeoutMS=5000, tlsCAFile=certifi.where())
        # Verify connection is actually reachable
        _client.admin.command("ping")
        logger.info("Connected to MongoDB Atlas")
    except pymongo.errors.ConnectionFailure as e:
        logger.error("Could not connect to MongoDB: %s", e)
        raise

    return _client


def get_database(db_name: str) -> Database:
    """Return a handle to the named database.

    Args:
        db_name: Name of the MongoDB database.

    Returns:
        A pymongo Database object.
    """
    return get_client()[db_name]


def close_client() -> None:
    """Close the cached MongoClient (call on shutdown / in tests)."""
    global _client
    if _client is not None:
        _client.close()
        _client = None
        logger.info("MongoDB connection closed")
