# Production environment variable inventory

Source-derived variable names only. No credential values.
This inventory includes optional and development settings.
Review configuration defaults before deployment.

## Backend

- `AUTH_AUDIENCE`
- `AUTH_ISSUER`
- `AUTH_SIGNING_ALGORITHM`
- `BRIEFREADY_CORS_ORIGINS`
- `BRIEFREADY_ENV`
- `BRIEFREADY_PDF_FONT_BOLD`
- `BRIEFREADY_PDF_FONT_REGULAR`
- `DATABASE_URL`
- `GEMINI_API_KEY`
- `GEMINI_MODEL`
- `WINDIR`

## Frontend

- `BRIEFREADY_API_BASE_URL`
- `BRIEFREADY_APP_ORIGIN`
- `BRIEFREADY_AUTH_BODY_BYTES`
- `BRIEFREADY_AUTH_GLOBAL_PER_MINUTE`
- `BRIEFREADY_AUTH_INGRESS_SECRET`
- `BRIEFREADY_AUTH_IP_PER_MINUTE`
- `BRIEFREADY_PROJECT_BODY_BYTES`
- `NODE_ENV`
- `SUPABASE_DEMO_SIGNUP_ENABLED`
- `SUPABASE_EMAIL_PASSWORD_ENABLED`
- `SUPABASE_GOOGLE_ENABLED`
- `SUPABASE_PUBLISHABLE_KEY`
- `SUPABASE_URL`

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
