# Production Deployment

The production layout uses Vercel for the Vite frontend, Render for FastAPI/PostgreSQL/Redis/Celery, and a private Cloudflare R2 bucket for evidence and generated artifacts. The API and worker both use R2 so they do not depend on a shared local filesystem.

## Before provisioning

1. Create a private R2 bucket. Keep public bucket access disabled. For evidence retention requirements, configure the appropriate R2 retention, versioning, and backup controls for your organization.
2. Create an R2 API token with only the permissions needed for this bucket. Keep the access key and secret out of Git and chat.
3. Review the `region` and compute plans in `render.yaml` before creating resources. The current region is Singapore; Render resources and R2 jurisdiction should meet your data-residency requirements. The Render plans and persistent disk can incur charges.
4. Ensure the GitHub repository is connected to both Render and Vercel.

## Render

Create a Blueprint from the repository root using `render.yaml`. During setup, enter the R2 values for both the API and worker:

- `S3_ENDPOINT_URL`: `https://<account-id>.r2.cloudflarestorage.com`
- `S3_BUCKET_NAME`: the private bucket name
- `S3_ACCESS_KEY` and `S3_SECRET_KEY`: the bucket-scoped R2 credentials
- `CORS_ORIGINS`: the exact Vercel site origin, for example `https://dfir-nexus.vercel.app`

The Blueprint generates `JWT_SECRET_KEY`, provisions PostgreSQL and a private Redis-compatible Key Value service, runs Alembic migrations before starting the API, and attaches a small persistent disk to the API for sample files and bulk retry manifests. Evidence, archives, reports, and certificates are stored in R2.

After the first deploy, verify `/health`, confirm database migrations succeeded, and confirm the API and Celery worker both report healthy. Configure an R2 lifecycle rule for the `staging/` prefix to remove abandoned bulk-upload staging objects after an appropriate retention period.

## Vercel

Create a Vercel project with the repository's `frontend` directory as its root. The `frontend/vercel.json` file configures the Vite build and client-side route fallback.

Set this environment variable for Production (and Preview if needed):

- `VITE_API_BASE_URL`: `https://<render-api-host>/api/v1`

Redeploy after setting or changing the variable. Confirm the Vercel origin matches the API's `CORS_ORIGINS` value.

## Local production-style checks

Build the frontend with `npm --prefix frontend run build`. Run backend tests from `backend` with `python -m pytest`.
