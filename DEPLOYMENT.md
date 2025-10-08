# Deployment checklist

Minimal production checklist for Weekmenu backend:

- Use a production-ready ASGI server (uvicorn behind gunicorn or use uvicorn with --workers) or a process manager (systemd, Supervisor).
- Use an external DB (Postgres) instead of SQLite for concurrency and data integrity. If keeping SQLite, ensure file backups and exclusive locks are handled.
- Configure environment variables:
  - DATABASE_URL
  - KEYWORD_PROMOTION_THRESHOLD (optional)
  - SECRET_KEY / JWT settings if you add auth
- Secure CORS: set CORS origins to your frontend domain.
- Enable HTTPS/SSL via reverse proxy (nginx, Traefik, or cloud provider load balancer).
- Add rate-limiting middleware for endpoints that accept feedback or recipe submission.
- Create scheduled backup tasks for the DB (daily) and store backups off host (S3, etc.).
- Add log rotation and monitoring (Prometheus/Grafana or cloud equivalent).
- Run unit tests and add CI pipeline to run tests on PRs.
- For the frontend, build the production bundle (`npm run build`) and serve with CDN/static hosting.
