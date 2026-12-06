# Deployment

Targets: GitHub (source), Render (backend, PostgreSQL, Redis), Vercel (frontend). Deployment is not claimed until a public URL is verified; record the result in [PROJECT_STATUS.md](PROJECT_STATUS.md).

## 1. Push to GitHub

Run from the project root. Confirm `.env` is not tracked (`git status` must not list it).

```powershell
git init
git add .
git status
git commit -m "StudioAgent AI initial implementation"
git branch -M main
git remote add origin https://github.com/<your-user>/studioagent-ai.git
git push -u origin main
```

## 2. Backend on Render

Option A, blueprint (recommended): in the Render dashboard choose New, Blueprint, select the repository. `render.yaml` provisions the web service (Docker), a PostgreSQL database and a Redis-compatible key-value instance.

Option B, manual: create a PostgreSQL instance and a Key Value instance, then a Web Service with Runtime Docker, Dockerfile path `./Dockerfile`, health check path `/health`.

Set these environment variables on the web service (secrets are entered in the dashboard only):

| Variable | Value |
| --- | --- |
| `CLOUDFLARE_ACCOUNT_ID` | your Cloudflare account ID (default free-tier image provider) |
| `CLOUDFLARE_API_TOKEN` | your Cloudflare Workers AI API token |
| `GEMINI_API_KEY` | your Gemini key (used for free-tier text intent planning) |
| `ENABLE_PAID_IMAGE_PROVIDERS` | `false` (keeps paid fal.ai/Gemini image calls disabled) |
| `APP_ACCESS_TOKEN` | a long random string; required on any public deployment |
| `CORS_ORIGINS` | your Vercel URL, for example `https://studioagent-ai.vercel.app` |
| `DAILY_GENERATION_LIMIT` | `25` (protects the shared free-tier neuron quota) |
| `RATE_LIMIT_PER_MINUTE` | `4` |

`DATABASE_URL` and `REDIS_URL` are wired by the blueprint. Tables are created on first start.

Verify:

```powershell
curl https://<render-service>.onrender.com/health
```

Expect `"status":"ok"`, the database dialect `postgresql`, and `redis.backend` equal to `redis`.

Note: Render free web services sleep after inactivity and the first request is slow; free PostgreSQL instances expire. Use a paid plan for anything beyond a demo.

## 3. Frontend on Vercel

```powershell
npm install -g vercel
cd frontend
vercel login
vercel link
vercel env add NEXT_PUBLIC_API_URL production    # enter https://<render-service>.onrender.com
vercel --prod
```

Alternatively import the repository in the Vercel dashboard, set the root directory to `frontend` and add `NEXT_PUBLIC_API_URL`.

After the Vercel URL exists, update `CORS_ORIGINS` on Render to that exact origin and redeploy the backend. In the app Settings page enter the `APP_ACCESS_TOKEN` value.

## 4. Docker Compose (local or single host)

```powershell
copy .env.example .env
docker compose up --build
```

## Security checklist

- No keys in the repository or frontend environment (`NEXT_PUBLIC_*` values are public).
- `APP_ACCESS_TOKEN` set for public deployments.
- `DAILY_BUDGET_USD` and `MAX_COST_PER_REQUEST_USD` set conservatively; also set spend limits in the fal.ai and Google AI dashboards.
- `CORS_ORIGINS` restricted to the production frontend origin.
