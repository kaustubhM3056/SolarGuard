# Cloud tools and deployment study

## Current local application
- Flask serves the frontend and JSON API.
- SQLite is the default local database.
- Open-Meteo is the public forecast API.
- The project can be deployed on a Python-compatible application host.

## Suggested cloud architecture
1. Frontend + Flask API: Render or another Python web host.
2. Relational database: Neon PostgreSQL.
3. Source and processed files: object storage such as S3-compatible storage.
4. Secrets: host environment variables, never committed `.env`.
5. Monitoring: application logs and health endpoint `/api/health`.

## Neon setup
Create a Neon PostgreSQL database, copy its connection string into the hosting environment as `DATABASE_URL`, and use SQLAlchemy's `postgresql+psycopg://` URL form. Keep the password private.

## Important
This repository is configured for local execution first. Cloud resources are not created automatically. Deployment, network permissions, SSL, database migrations, backups and secret management must be configured by the project owner.
