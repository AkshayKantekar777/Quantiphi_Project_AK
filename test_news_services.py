import json
import sys
import types
import unittest
from datetime import timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from app.services.gnews import fetch_articles, normalize_article, normalize_category
from app.services.summarizer import three_bullet_summary


class GNewsNormalizationTests(unittest.TestCase):
    class _Response:
        def __init__(self, payload: dict) -> None:
            self.payload = json.dumps(payload).encode()

        def __enter__(self):
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def read(self) -> bytes:
            return self.payload

    def test_normalizes_provider_article_for_frontend(self) -> None:
        normalized = normalize_article(
            {
                "title": "<b>Markets</b> move higher",
                "description": "Investors respond to <em>new data</em>.",
                "content": "Investors respond to new data. More context follows.",
                "url": "https://news.example/story",
                "image": "https://news.example/image.jpg",
                "publishedAt": "2026-12-01T10:00:00Z",
                "source": {"name": "Example News"},
                "author": "Alex Reporter",
            },
            "business",
        )

        assert normalized is not None
        self.assertEqual(normalized["title"], "Markets move higher")
        self.assertEqual(normalized["summary"], "Investors respond to new data.")
        self.assertEqual(normalized["category"], "Business")
        self.assertEqual(normalized["source"], "Example News")
        self.assertEqual(normalized["url"], "https://news.example/story")
        self.assertFalse(normalized["is_sample"])
        self.assertIsNotNone(normalized["published_at"].tzinfo)
        self.assertEqual(normalized["published_at"].tzinfo, timezone.utc)

    def test_invalid_provider_articles_are_skipped(self) -> None:
        self.assertIsNone(normalize_article({"title": "Missing link"}))
        self.assertIsNone(
            normalize_article({"title": "Bad link", "url": "javascript:alert(1)"})
        )

    def test_category_aliases_map_to_gnews_categories(self) -> None:
        self.assertEqual(normalize_category("World"), "world")
        self.assertEqual(normalize_category("Culture"), "entertainment")
        self.assertIsNone(normalize_category("For you"))
        with self.assertRaises(ValueError):
            normalize_category("Not a category")

    def test_fetch_uses_environment_key_and_search_pagination(self) -> None:
        settings = types.SimpleNamespace(
            gnews_api_key="test-key",
            gnews_base_url="https://gnews.example/api/v4",
            gnews_language="en",
            gnews_country="us",
            gnews_max_articles=10,
            gnews_timeout_seconds=4,
        )
        fake_config = types.ModuleType("app.core.config")
        fake_config.settings = settings
        response = self._Response({"totalArticles": 24, "articles": []})
        with (
            patch.dict(sys.modules, {"app.core.config": fake_config}),
            patch("urllib.request.urlopen", return_value=response) as urlopen,
        ):
            articles, total = fetch_articles(
                query="climate policy", category=None, page=2, page_size=12
            )

        self.assertEqual(articles, [])
        self.assertEqual(total, 24)
        request = urlopen.call_args.args[0]
        self.assertEqual(urlparse(request.full_url).path, "/api/v4/search")
        self.assertEqual(
            parse_qs(urlparse(request.full_url).query),
            {
                "apikey": ["test-key"],
                "lang": ["en"],
                "country": ["us"],
                "max": ["12"],
                "page": ["2"],
                "nullable": ["description,content,image"],
                "q": ["climate policy"],
            },
        )


class ArticleSummaryTests(unittest.TestCase):
    def test_summary_always_contains_three_distinct_bullets(self) -> None:
        article = {
            "title": "A story headline",
            "source": "Example News",
            "category": "World",
            "summary": "First verified detail. Second verified detail.",
            "content": "First verified detail. Second verified detail.",
        }

        bullets = three_bullet_summary(article)

        self.assertEqual(len(bullets), 3)
        self.assertEqual(len({bullet.casefold() for bullet in bullets}), 3)
        self.assertIn("First verified detail.", bullets)
        self.assertIn("Second verified detail.", bullets)


if __name__ == "__main__":
    unittest.main()
