import unittest
from unittest.mock import patch

import mongomock
from fastapi.testclient import TestClient

from app.main import app
from app.database import get_articles_collection
from app.services.gnews import GNewsProviderError, normalize_article


class NewsApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mongo = mongomock.MongoClient()
        self.database_client_patch = patch("app.database.client", self.mongo)
        self.health_client_patch = patch("app.api.routes.health.client", self.mongo)
        self.gnews_key_patch = patch("app.core.config.settings.gnews_api_key", "")
        self.database_client_patch.start()
        self.health_client_patch.start()
        self.gnews_key_patch.start()
        self.client = TestClient(app)
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.gnews_key_patch.stop()
        self.health_client_patch.stop()
        self.database_client_patch.stop()

    def test_sample_feed_search_and_pagination(self) -> None:
        response = self.client.get("/api/articles?page=2&page_size=3")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["source_mode"], "sample")
        self.assertEqual(payload["total"], 8)
        self.assertEqual(payload["total_pages"], 3)
        self.assertEqual(len(payload["articles"]), 3)
        self.assertTrue(all(article["is_sample"] for article in payload["articles"]))

        search = self.client.get("/api/articles?q=clean%20energy")
        self.assertEqual(search.status_code, 200)
        self.assertEqual(search.json()["total"], 1)

    def test_article_details_summary_and_not_found(self) -> None:
        response = self.client.get("/api/articles/clean-energy-investment")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["is_sample"])
        self.assertIn("content", response.json())
        self.assertTrue(response.json()["content"])

        summary = self.client.get(
            "/api/articles/clean-energy-investment/summary"
        )
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(len(summary.json()["bullets"]), 3)

        missing = self.client.get("/api/articles/missing-article")
        self.assertEqual(missing.status_code, 404)

    def test_article_question_answers_with_evidence_or_admits_gaps(self) -> None:
        article_id = "clean-energy-investment"
        answer = self.client.post(
            f"/api/articles/{article_id}/questions",
            json={"question": "What energy demand is mentioned?"},
        )
        self.assertEqual(answer.status_code, 200)
        self.assertTrue(answer.json()["grounded"])
        self.assertTrue(answer.json()["evidence"])

        unknown = self.client.post(
            f"/api/articles/{article_id}/questions",
            json={"question": "How many green jobs were created?"},
        )
        self.assertEqual(unknown.status_code, 200)
        self.assertFalse(unknown.json()["grounded"])
        self.assertEqual(unknown.json()["evidence"], [])

        overview = self.client.post(
            f"/api/articles/{article_id}/questions",
            json={"question": "What is this about?"},
        )
        self.assertTrue(overview.json()["grounded"])
        self.assertTrue(overview.json()["evidence"])

        invalid = self.client.post(
            f"/api/articles/{article_id}/questions",
            json={"question": " "},
        )
        self.assertEqual(invalid.status_code, 422)

    def test_topic_assistant_uses_search_and_labeled_sample_stories(self) -> None:
        response = self.client.post(
            "/api/assistant/briefing", json={"topic": "energy"}
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["source_mode"], "sample")
        self.assertTrue(payload["articles"])
        self.assertTrue(payload["key_points"])
        self.assertTrue(all(article["is_sample"] for article in payload["articles"]))

        empty = self.client.post(
            "/api/assistant/briefing", json={"topic": "unmatched-phrase-123"}
        )
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json()["articles"], [])
        self.assertEqual(empty.json()["key_points"], [])

    def test_bookmarks_and_reading_history_are_anonymous_user_scoped(self) -> None:
        identity = self.client.get("/api/users/me")
        self.assertEqual(identity.status_code, 200)
        self.assertIn("httponly", identity.headers["set-cookie"].lower())

        article_id = "clean-energy-investment"
        saved = self.client.put(f"/api/articles/{article_id}/bookmark")
        self.assertEqual(saved.status_code, 200)
        self.assertTrue(saved.json()["bookmarked"])
        self.assertEqual(
            self.client.get("/api/users/me/bookmarks").json()["total"], 1
        )

        read = self.client.post(f"/api/articles/{article_id}/read")
        self.assertEqual(read.status_code, 200)
        self.assertEqual(read.json()["read_count"], 1)
        history = self.client.get("/api/users/me/history")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()["entries"][0]["article"]["id"], article_id)

        self.client.cookies.clear()
        self.assertEqual(
            self.client.get("/api/users/me/bookmarks").json()["total"], 0
        )

    def test_category_validation_and_bookmark_removal(self) -> None:
        invalid = self.client.get("/api/articles?category=not-a-category")
        self.assertEqual(invalid.status_code, 422)

        article_id = "clean-energy-investment"
        self.client.put(f"/api/articles/{article_id}/bookmark")
        removed = self.client.delete(f"/api/articles/{article_id}/bookmark")
        self.assertEqual(removed.status_code, 200)
        self.assertFalse(removed.json()["bookmarked"])

    def test_gnews_results_are_normalized_and_cached(self) -> None:
        article = normalize_article(
            {
                "title": "New technology outlook",
                "description": "A verified report from the publisher.",
                "content": "A verified report from the publisher. More reporting follows.",
                "url": "https://news.example/technology",
                "publishedAt": "2026-12-01T10:00:00Z",
                "source": {"name": "Example News"},
            },
            "Technology",
        )
        assert article is not None
        with (
            patch("app.services.news._has_api_key", return_value=True),
            patch(
                "app.services.news.fetch_articles",
                return_value=([article], 1),
            ) as fetch,
        ):
            response = self.client.get(
                "/api/articles?category=Technology&page_size=100"
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["source_mode"], "gnews")
        self.assertEqual(payload["articles"][0]["category"], "Technology")
        self.assertFalse(payload["articles"][0]["is_sample"])
        self.assertEqual(payload["page_size"], 10)
        self.assertEqual(fetch.call_args.kwargs["page_size"], 10)
        self.assertEqual(
            self.client.get(f"/api/articles/{article['_id']}").status_code, 200
        )

    def test_gnews_failure_uses_cached_live_articles(self) -> None:
        article = normalize_article(
            {
                "title": "Cached technology report",
                "description": "A verified cached article.",
                "url": "https://news.example/cached",
                "publishedAt": "2026-12-01T10:00:00Z",
                "source": {"name": "Example News"},
            },
            "Technology",
        )
        assert article is not None
        get_articles_collection().insert_one(article)
        with (
            patch("app.services.news._has_api_key", return_value=True),
            patch(
                "app.services.news.fetch_articles",
                side_effect=GNewsProviderError("upstream unavailable"),
            ),
        ):
            response = self.client.get("/api/articles?category=Technology")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["source_mode"], "cache")
        self.assertIn("cached", payload["warning"].lower())
        self.assertEqual(payload["articles"][0]["title"], "Cached technology report")

    def test_openapi_documents_backend_routes(self) -> None:
        schema = self.client.get("/openapi.json").json()

        self.assertIn("/api/articles/{article_id}", schema["paths"])
        self.assertIn("/api/articles/{article_id}/summary", schema["paths"])
        self.assertIn("/api/articles/{article_id}/questions", schema["paths"])
        self.assertIn("/api/users/me/history", schema["paths"])
        self.assertIn("/api/assistant/briefing", schema["paths"])


if __name__ == "__main__":
    unittest.main()
