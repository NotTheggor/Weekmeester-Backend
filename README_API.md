# Weekmenu API (quick reference)

Base URL: http://localhost:8002

Endpoints

- POST /recipes
  - Body: { "text": "...recipe text...", "user_id": <optional> }
  - Stores the raw recipe, classifies it (rule-based + DB keywords) and returns the saved recipe object.

- POST /recipes/{id}/feedback
  - Body: { "new_classification": "lunch", "user_id": <optional> }
  - Records feedback, increments votes for the extracted keyword (from classification or supplied), and may promote the keyword once it reaches the promotion threshold.

- GET /recipes
  - List recent recipes.

- GET /search?q=...&ingredients=...&category=...
  - Fuzzy search across dishes and recipes.

- GET /suggestions
  - Returns time-of-day suggestions (ontbijt/lunch/avondeten) based on simple heuristics.

Scripts

- `migrate_add_keyword_approval.py` — add `approved` and `votes` columns to `category_keywords` (safe SQLite migration; backup created).
- `frontend_feedback_simulator.py` — quick simulator that posts a recipe and submits feedback (useful for testing).
- `classify_recipes.py` — batch classifier with optional scikit-learn fallback.
- `promote_keywords.py` — utility to promote keywords that reached threshold (can be run periodically).
- `stats_report.py` — generates stats JSON/CSV in `App/exports/`.

Notes

- Promotion threshold is currently set in `App/classifier.py` (PROMOTION_THRESHOLD=3). Consider making it configurable with an env var.
- For production, secure endpoints (auth) and add rate limiting to avoid vote spam.
