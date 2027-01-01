# BriefReady production deployment

## Planned architecture

- Frontend: Vercel, Next.js.
- Backend: Render, Docker-based FastAPI.
- Database: managed PostgreSQL.
- Authentication: existing Supabase project.
- AI: existing Gemini model.

## Production configuration

Use backend/.env.example and frontend/.env.example as configuration
references where available. Verify exact variable names against source.

Never commit actual environment files, database credentials,
Supabase private credentials or Gemini API keys.

Configure all required secrets directly in the hosting dashboards.

## Database preparation

Create a separate managed PostgreSQL database.

Set DATABASE_URL using the provider's connection details.

Apply versioned migrations with:

    python -m alembic upgrade head
    python -m alembic check

Run migrations from an authorized environment before starting the
production backend.

Existing local SQLite records are not automatically transferred.
Back up and verify any required data migration separately.

## Backend deployment

Use backend/Dockerfile with backend as the build context.

Configure all required authentication and application variables.
The Render blueprint is a starting point and does not contain secrets.

Keep one backend instance and one Uvicorn worker until shared
rate-limit and concurrency coordination is implemented.

Production startup requires PostgreSQL, current schema migrations,
valid HTTPS CORS origins and compatible PDF fonts.

## Frontend deployment

Import the GitHub repository into Vercel.
Select frontend as the root directory and Next.js as the framework.
Use the committed package-lock.json and npm ci.
Configure the backend URL and Supabase environment variables
using the exact names required by the frontend source.

## Authentication

Configure the deployed frontend URL in Supabase.
Register the exact deployed authentication callback URL.
Verify Google OAuth settings if Google sign-in is enabled.

## Deployment acceptance

- Hosted CI passes.
- Production database migrations pass.
- Backend starts with production configuration.
- Frontend builds and connects to backend.
- Authentication and project ownership are verified.
- Logout and browser navigation are verified.
- Live AI analysis and PDF generation are verified.
- No secrets are exposed in source control or browser bundles.

## Rollback

Retain the previous verified application release.
Back up production data before schema changes.
Do not automatically downgrade destructive database migrations.

## Current limitations

Docker image execution and hosted service compatibility must be
verified during deployment. This configuration does not create
hosting accounts, provision databases or migrate existing records.

Actual provider pricing, resource limits and account permissions
must be reviewed before provisioning.

## AI provider fallback

BriefReady uses Gemini as its primary AI provider and optionally
Groq as its standby provider.

The backup applies to initial analysis, quality review, clarification
grouping, iterative analysis and execution blueprint generation.

Fallback is attempted for supported transient provider failures.
Both providers must pass the application's existing validation rules.
If neither provider succeeds, existing saved project data is retained.

Backend environment variables:
- GEMINI_API_KEY
- GEMINI_MODEL
- GROQ_API_KEY (optional, secret)
- GROQ_MODEL (optional)

Never expose provider keys in frontend code or commit them to GitHub.
Client data may be processed by either configured AI provider.
Review provider privacy terms and free-tier limits before deployment.

Live provider availability and output quality are not guaranteed.
