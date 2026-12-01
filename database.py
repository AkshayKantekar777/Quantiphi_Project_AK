from pymongo import MongoClient
from pymongo.collection import Collection

from app.core.config import settings
from app.seed import starter_articles

client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=3000)
articles_collection: Collection | None = None
bookmarks_collection: Collection | None = None
reading_history_collection: Collection | None = None


def connect_database() -> None:
    global articles_collection, bookmarks_collection, reading_history_collection
    client.admin.command("ping")
    database = client[settings.mongodb_database]
    articles_collection = database["articles"]
    bookmarks_collection = database["bookmarks"]
    reading_history_collection = database["reading_history"]
    articles_collection.create_index("published_at")
    articles_collection.create_index("category")
    articles_collection.create_index(
        [("is_sample", 1), ("category", 1), ("published_at", -1)]
    )
    bookmarks_collection.create_index([("user_id", 1), ("article_id", 1)], unique=True)
    bookmarks_collection.create_index([("user_id", 1), ("created_at", -1)])
    reading_history_collection.create_index(
        [("user_id", 1), ("article_id", 1)], unique=True
    )
    reading_history_collection.create_index([("user_id", 1), ("read_at", -1)])
    if articles_collection.count_documents({}) == 0:
        articles_collection.insert_many(
            [{"_id": article["id"], **article} for article in starter_articles()]
        )
    else:
        for article in starter_articles():
            articles_collection.update_one(
                {"_id": article["id"], "is_sample": {"$exists": False}},
                {
                    "$set": {
                        "source": "NewsPulse Sample",
                        "is_sample": True,
                        "content": article["summary"],
                    }
                },
            )


def get_articles_collection() -> Collection:
    if articles_collection is None:
        raise RuntimeError("Database has not been initialized")
    return articles_collection


def get_bookmarks_collection() -> Collection:
    if bookmarks_collection is None:
        raise RuntimeError("Database has not been initialized")
    return bookmarks_collection


def get_reading_history_collection() -> Collection:
    if reading_history_collection is None:
        raise RuntimeError("Database has not been initialized")
    return reading_history_collection


def close_database() -> None:
    client.close()
