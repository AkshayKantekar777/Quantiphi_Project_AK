# NewsPulse AI

A news aggregator built with React, TypeScript, Tailwind CSS, FastAPI, and MongoDB. It retrieves and normalizes GNews articles and uses clearly labeled sample stories when no GNews API key is configured.

## Run locally

1. Start MongoDB locally, then launch the API. For local development, set `MONGODB_URI=mongodb://localhost:27017` in your shell (the `.env.example` URI is intended for Docker Compose):

   ```sh
   cd backend
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload
   ```

2. In another terminal, launch the frontend:

   ```sh
   npm install
   npm run dev
   ```

   Open <http://localhost:5173>. Vite proxies `/api` requests to the FastAPI server on port 8000.

## Run with Docker

```sh
docker compose up --build
```

Open <http://localhost:8000>. MongoDB is initialized with sample stories when its articles collection is empty. The API also exposes interactive docs at <http://localhost:8000/docs>.

## Environment and Git

Copy `.env.example` to `.env` before using Docker Compose. Add a GNews API key to `GNEWS_API_KEY` to enable live news; without it, the API returns clearly labeled sample stories. For a local API process connecting to a local MongoDB instance, set `MONGODB_URI=mongodb://localhost:27017`.

The repository includes a `.gitignore` for dependencies, build output, Python virtual environments, and local environment files. Never commit `.env`; use `.env.example` for non-secret configuration.

## API

- `GET /api/health` — API and database health.
- `GET /api/articles?category=Technology&q=AI&page=1&page_size=10` — search/filter with pagination.
- `GET /api/articles/{article_id}` and `GET /api/articles/{article_id}/summary` — article details and a three-bullet extractive summary.
- `POST /api/articles/{article_id}/questions` — article-grounded Q&A with supporting passages and an explicit no-answer response.
- `POST /api/assistant/briefing` with `{"topic":"climate"}` — topic search with up to three source-attributed briefing points.
- `PUT` / `DELETE /api/articles/{article_id}/bookmark` — save or remove an article for the anonymous user.
- `POST /api/articles/{article_id}/read` — record reading history.
- `GET /api/users/me/bookmarks` and `GET /api/users/me/history` — anonymous-user activity.

Summaries, article answers, and topic briefings are generated from text available through GNews using extractive backend logic; no external LLM credentials are required, and the assistant does not invent details missing from source text.

The API assigns each browser a persistent anonymous identity using an HTTP-only `newspulse_user_id` cookie. GNews settings, including the key, country, language, and request timeout, are read from environment variables. Set `ANONYMOUS_COOKIE_SECURE=true` when serving over HTTPS.

`GNEWS_MAX_ARTICLES` defaults to 10 for GNews free-plan compatibility; set it up to 100 for a plan that allows larger responses. Run the backend tests with `pip install -r backend/requirements-dev.txt` followed by `PYTHONPATH=backend python -m unittest discover -s backend/tests -v`.
