# Deploying KerbIQ (free tiers)

- **Web app:** Vercel (Hobby, free, non-commercial). It imports the private GitHub repository and
  redeploys on every push.
- **API:** a Hugging Face Docker Space (free CPU: 2 vCPU, 16 GB RAM). Vercel cannot host the API:
  its Python functions are capped at 250 MB and short run times, while the API needs the
  geospatial stack (about 1.4 GB), worker processes and multi-minute runs.

The browser calls the API directly. **Every API endpoint except `/health` requires sign-in**, so
the Copilot key and simulations are protected even though the Space URL is public.

> **Before you start: a public Space shows its files.** A Space that browsers can reach must be
> **public**, and a public Space shows its source (the API code, model inputs and demo data under
> "Files") to anyone. Secrets (password hash, signing key, Copilot key) stay hidden. Your GitHub
> repository stays private. If the code must stay private, host the API somewhere that runs a
> private container (e.g. Google Cloud Run's free tier, which needs a card).

## 1. Create the sign-in account (once)
```bash
services/sim/.venv/bin/python scripts/add_user.py
```
It asks for a username and password (12+ characters, typed hidden). It writes
`KERBIQ_AUTH_USER`, `KERBIQ_AUTH_PASSWORD_HASH` (scrypt) and `KERBIQ_AUTH_SECRET` to `.env`.
The password itself is stored nowhere. To change the password, run it again and redeploy the API.

## 2. Deploy the API to Hugging Face
1. Sign up at https://huggingface.co.
2. Under **Settings → Access Tokens → Create new token**, choose type **Write** and copy it (`hf_…`).
3. Pick your Vercel URL now. It is `https://<project-name>.vercel.app`; you choose the project name
   in step 3, and can fix it here later.
4. Run, with your Vercel URL. The script asks for the token (hidden), checks it, and uses your
   account name for the Space (`<username>/kerbiq-api`):
```bash
~/.local/bin/uv run --with huggingface_hub \
  python scripts/deploy_hf_space.py --cors https://YOUR-PROJECT.vercel.app
```
The script:
- creates the Space;
- stores the sign-in and Copilot settings from `.env` as **Space secrets**;
- sets `KERBIQ_CORS_ORIGINS`;
- uploads only what the API needs.

The first build takes about 5–10 minutes; watch it on the Space page. When it's running,
`https://YOUR_HF_USERNAME-kerbiq-api.hf.space/health` returns `{"status":"ok"}`.

## 3. Deploy the web app to Vercel
1. Go to https://vercel.com/new and **Import** the GitHub repository. Grant Vercel access to it if asked.
2. Set **Root Directory** to `apps/web`. The framework preset is Next.js (auto-detected).
3. Under **Environment Variables**, add `NEXT_PUBLIC_API_URL` = `https://YOUR_HF_USERNAME-kerbiq-api.hf.space`
   (no trailing slash).
4. Select **Deploy**. Your URL is shown at the end, e.g. `https://kerbiq.vercel.app`.
5. If that URL differs from the `--cors` value in step 2, re-run the step 2 command with the right
   URL. It only updates settings and files.

`NEXT_PUBLIC_API_URL` is built into the web bundle, so after changing it, **Redeploy** in Vercel.

## 4. Check
Open the Vercel URL. You should be sent to **Sign in**. Sign in with the step 1 account:
- every screen loads data;
- the Copilot header shows **Live · model**;
- **Sign out** returns to the login page.

## Updating
- **Web:** `git push`; Vercel redeploys automatically.
- **API:** re-run the step 2 command after changing API code, data or `.env` (account, Copilot model).

## Free-tier behaviour
- The Space **sleeps after about 48 h without visits**. The first request then takes a minute or two.
- The Space disk is **temporary**. The demo snapshot unpacks on every start, but runs created
  online disappear on restart.
- Sessions last 12 hours (`config/params.yaml` → `auth.token_ttl_h`), or until the tab is closed.
- Copilot requests use your provider's free quota and are rate-limited per visitor.
