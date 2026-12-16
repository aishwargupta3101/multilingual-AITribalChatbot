# Tribal AI v0 Preview Proxy

This is a standalone Next.js service for displaying v0-generated projects inside Tribal AI.

## Why it is separate

Generated previews execute untrusted application code. Deploy this service on a separate registrable domain from Tribal AI, for example:

- Main app: `app.example.com`
- Preview proxy: `tribal-preview.example-preview.com`

Do not use a subdomain of the same registrable domain for the preview proxy.

## Local setup

1. Copy `.env.example` to `.env.local`.
2. Set `V0_API_KEY`.
3. Set `WEBSITE_PREVIEW_SIGNING_SECRET` to exactly the same secret used by FastAPI.
4. Install and run:

```powershell
npm install
npm run dev
```

The proxy listens on `http://localhost:3000`.

## v0 trusted preview host

Before embedding the proxy, add its production hostname to the v0 team's trusted preview hosts. Use the v0 SDK `v0.settings.appendPreviewHosts({ hosts: ["your-preview-host.example"] })` from a trusted server-side setup script, or configure it in the v0 settings/API.

## FastAPI environment

Set in the main Tribal AI `.env`:

```env
WEBSITE_PREVIEW_SIGNING_SECRET=the-same-long-random-secret
PREVIEW_PROXY_BASE_URL=http://127.0.0.1:3000
WEBSITE_GENERATOR_PROVIDER=v0
```

Generate a secret on Windows PowerShell:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Use the same generated value in both services.

## Production

- Deploy this proxy on a separate registrable domain.
- Set `PREVIEW_PROXY_BASE_URL` to its HTTPS origin.
- Set the same signing secret in both services.
- Use Redis or another shared cache for preview details if running multiple proxy instances. The included in-memory cache is suitable only for a single instance/development.
- Configure the preview proxy hostname as a trusted v0 preview host.
- Never expose `V0_API_KEY` to Streamlit or browser code.
