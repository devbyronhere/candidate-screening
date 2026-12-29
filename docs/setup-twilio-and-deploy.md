# Set up the Twilio sandbox and run the bot

**TL;DR:** join the sandbox from your phone, set five env vars, start the app (locally with a tunnel, or on Railway), paste `https://<your host>/twilio/whatsapp` into the sandbox settings, send "hola". About 15 minutes locally, 30 on Railway.

```
your phone ──WhatsApp──► Twilio sandbox ──POST──► https://<host>/twilio/whatsapp ──► our app
     ▲                                                                                 │
     └──────────────────────────── reply via Twilio's REST API ◄───────────────────────┘
```

## 1. Twilio console (5 min)
1. Log in at console.twilio.com with the account that has the WhatsApp sandbox (see the open question on which account, in [open questions](open-questions.md)).
2. **Account SID and Auth Token:** on the console home page, in **Account Info**. Click the eye icon to reveal the token. Keep the tab open, you'll paste both in step 3.
3. **Sandbox:** left menu, **Messaging** > **Try it out** > **Send a WhatsApp message**.
4. Note two things on that page:
   - the **sandbox number** (often +1 415 523 8886)
   - the **join code**, `join <two-words>`
5. **Check the number matches** `twilio_whatsapp_from` in [config/twilio.yaml](../config/twilio.yaml). If not, change it there to `whatsapp:+<the number>` (digits only after the plus). Replies are sent from this number.

## 2. Join from your phone (1 min)
1. On WhatsApp, message the sandbox number with the join code exactly, for example `join silver-tiger`.
2. Wait for Twilio's "You are all set" reply.
3. Sessions expire 3 days after joining. Rejoin before the demo.

## 3. Env vars (names only, never commit values)
| Name | Where the value comes from |
|---|---|
| `TWILIO_ACCOUNT_SID` | Console home, Account Info |
| `TWILIO_AUTH_TOKEN` | Console home, Account Info |
| `ANTHROPIC_API_KEY` | platform.claude.com, API keys. Every message costs a little |
| `SESSION_SECRET` | Make one: `openssl rand -hex 32` |
| `PHONE_HASH_KEY` | Make one: `openssl rand -hex 32`. Keep the same one for a database: a new key gives the same phone a different hash, and stops upload links already sent |
| `PUBLIC_BASE_URL` | Optional: the app's public address, `https://<host>`, from step 4a or 4b. It turns on the upload link |

**`PUBLIC_BASE_URL` has to be exactly the address Twilio calls,** with `https://` and no path. It's also used to check Twilio's signature, so a wrong or old one gets every message a 403. Leave it out and the chat says a recruiter will send a secure link.


The app refuses to start if `SESSION_SECRET` or `PHONE_HASH_KEY` is missing, or if only one of the two Twilio ones is set. With neither Twilio one it starts with the webhook off and logs a warning, so check both are there.

- Locally: put them in `.env` (git ignores it) and `set -a; source .env; set +a` in the terminal you start the app from.
- On Railway: the service's **Variables** tab.
- `PORT` is set by Railway itself. Don't set it locally.

## 4a. Option A: your laptop plus a tunnel (tonight)
1. Start the app: `uv run screening-serve`. Wait for `Uvicorn running on http://0.0.0.0:8000`.
2. In a second terminal, start a tunnel. Either:
   - `brew install cloudflared`, then `cloudflared tunnel --url http://localhost:8000`, and copy the `https://...trycloudflare.com` address it prints
   - or `ngrok http 8000`, and copy the `https://...ngrok...` forwarding address
3. Check it: open `https://<tunnel address>/healthz` in a browser. It should say `ok`.
4. For the upload page, stop the app, `export PUBLIC_BASE_URL=https://<tunnel address>`, and start it again. The tunnel can stay up.
5. Go to step 5 with `https://<tunnel address>/twilio/whatsapp`.
- The quick tunnel address changes every time you start it: paste the new one into the sandbox and `PUBLIC_BASE_URL` each time.
- If every message gets a 403 in the app's log, the tunnel is rewriting the host. Set `PUBLIC_BASE_URL` to `https://<tunnel address>` and restart.

## 4b. Option B: Railway (for the hand-in)
1. railway.com > **New Project** > **Deploy from GitHub repo** > pick `candidate-screening` and the branch to deploy. It finds the `Dockerfile` and builds from it. The first deploy fails until the variables below are in, that's fine.
2. Service **Settings** (all by hand, Railway doesn't read them from the repo, [why](decisions/hosting-railway-always-on.md)):
   - **Region:** EU West (Amsterdam)
   - **Serverless / App sleeping:** off (the scheduler must keep running)
   - **Replicas:** 1
   - **Healthcheck path:** `/healthz`, timeout 60 seconds
   - **Restart policy:** On Failure, 5 retries
3. **Volume:** right-click the service > **Attach volume**, mount path `/app/data`. The SQLite file and the uploaded photos live there, so without it every redeploy wipes the data.
4. **Variables:** add the first five from step 3, plus `RAILWAY_DEPLOYMENT_DRAINING_SECONDS` = `30`. Railway's default is 0, which kills a running turn on every redeploy, and its reply could be sent twice.
5. **Networking** > **Generate Domain**. Copy the `https://<name>.up.railway.app` address, and add it as the `PUBLIC_BASE_URL` variable. That redeploys once more.
6. Wait for the deploy to go green (the health check is `/healthz`), then go to step 5 with `https://<name>.up.railway.app/twilio/whatsapp`.
- Stop the local copy first. Two copies on one Twilio account would both answer missed messages.

## 5. Point the sandbox at the app (1 min)
1. Back on **Send a WhatsApp message**, open the **Sandbox settings** tab.
2. **When a message comes in:** paste `https://<host>/twilio/whatsapp`, method **POST**.
3. Leave **Status callback URL** empty.
4. **Save**.

## 6. Smoke test (2 min)
1. On WhatsApp, send `hola` to the sandbox number.
2. Expect the greeting and the first question within a few seconds. A slow turn sends "Un segundo…" first.
3. Answer one or two questions. On a yes or no question you should see buttons, or the options as text (`Sí / No`) if the sandbox refuses buttons. Either is fine; note which in [open questions](open-questions.md).
4. Open the portal (`http://localhost:8000` or the Railway address), log in as `demo`. You should be in the list as **in progress**, with the transcript on your card.

## If it doesn't work
| You see | Likely cause |
|---|---|
| No reply, app log shows `403` | Signature failed: wrong `TWILIO_AUTH_TOKEN`, or the URL in the sandbox isn't exactly the one the app sees (see `PUBLIC_BASE_URL` in step 3) |
| "A recruiter will send you a secure link" instead of the link | `PUBLIC_BASE_URL` isn't set |
| No reply, app log shows nothing | The sandbox URL is wrong, or the tunnel stopped. Check `/healthz` through the same address |
| Log warns `inbound To ... is not twilio_whatsapp_from` | Fix the number in [config/twilio.yaml](../config/twilio.yaml), step 1.5 |
| Log shows `twilio_63015` | Your phone hasn't joined the sandbox, or the session expired. Rejoin (step 2) |
| Replies feel canned, or the log shows `background turn failed` | Usually `ANTHROPIC_API_KEY` missing or wrong: the agent falls back to pre-written wording |
| App won't start, asks for `TWILIO_ACCOUNT_SID` | Env vars not loaded in that terminal |
