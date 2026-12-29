# Set up WhatsApp and deploy the bot

**TL;DR:** register a WhatsApp sender in Twilio, deploy to Railway with six variables, point the sender's webhook at `https://<your host>/twilio/whatsapp`, send "hola". Ours has been live on Railway since 29 Dec, but Meta locked our number, so [replies aren't delivered yet](#if-it-doesnt-work). Just want to try it? The [sandbox](#short-alternative-the-twilio-sandbox) and a laptop take about 15 minutes.

```
your phone ──WhatsApp──► our Twilio number ──POST──► https://<host>/twilio/whatsapp ──► our app
     ▲                                                                                    │
     └──────────────────────────── reply via Twilio's REST API ◄──────────────────────────┘
```

| Way | Best for | Number | Host |
|---|---|---|---|
| **Own sender on Railway** | The live demo | A Twilio number registered with WhatsApp | Always on |
| **Sandbox on a laptop** | Trying it yourself | Twilio's shared one, your phone has to join | Down when the laptop is |

## 1. Register the WhatsApp sender
You need a Twilio number that can receive a text, and a Facebook login that can manage a business. In the Twilio console:

1. **Communications** > **Phone numbers & senders** > **Buy and manage** > **WhatsApp** tab.
2. **Set up a new WhatsApp sender,** and pick your Twilio number.
3. **Connect with Facebook.** Choose **Create a new** number, not the virtual number that only shows a display name.
4. Verify by text. The code shows up on the Twilio page.
5. Pick a business portfolio, create a WhatsApp Business account, fill in the business details and approve access.
6. The sender should show **Online**. Ours did straight away, even with the Trust Hub profile still in draft. Online doesn't prove replies arrive, so do the [smoke test](#5-smoke-test-2-min).
7. Set `twilio_whatsapp_from` in [config/twilio.yaml](../config/twilio.yaml) to `whatsapp:+<the number>`. It must be the number candidates write to, or replies fail.
8. Copy the **Account SID** and **Auth Token** from the console home page. You'll need both in step 2.

## 2. Env vars (names only, never commit values)
| Name | Where the value comes from |
|---|---|
| `TWILIO_ACCOUNT_SID` | Twilio console home |
| `TWILIO_AUTH_TOKEN` | Twilio console home |
| `ANTHROPIC_API_KEY` | platform.claude.com, API keys. Every message costs a little |
| `SESSION_SECRET` | Make one: `openssl rand -hex 32` |
| `PHONE_HASH_KEY` | Make one: `openssl rand -hex 32`. Keep the same one for a database: a new key makes a known phone look like a new person, and stops upload links already sent |
| `PUBLIC_BASE_URL` | The app's public address, `https://<host>`. Turns on the upload link, and so booking |

- **`PUBLIC_BASE_URL` has to be exactly the address Twilio calls,** with `https://` and no path. It's also used to check Twilio's signature, so a wrong or old one gets every message a 403. Leave it out and the chat says a recruiter will send a secure link.
- **The app won't start** without `PHONE_HASH_KEY` and `SESSION_SECRET`, or with only one of the two Twilio ones.
- **With neither Twilio one it starts as a portal only,** and logs a warning.

## 3. Deploy to Railway
Settings are made by hand, because Railway doesn't read them from the repo ([why](decisions/hosting-railway-always-on.md)). **Changes are only staged until you click Deploy.**

1. railway.com > **New Project** > **Deploy from GitHub repo** > pick `candidate-screening` and the branch. It finds the `Dockerfile` and builds from it. The first deploy fails until the variables are in, that's fine.
2. **Settings:**
   - **Region:** EU West (Amsterdam)
   - **Serverless / App sleeping:** off, the scheduler must keep running
   - **Replicas:** 1
   - **Healthcheck path:** `/healthz`, timeout 60 seconds
   - **Restart policy:** On Failure, 5 retries
3. **Volume:** right-click the service > **Attach volume**, mount path `/app/data`. The database and the uploaded photos live there. Without it every redeploy wipes them.
4. **Networking** > **Generate Domain**. It asks for a target port: use `8080`.
5. **Variables,** in the service's own **Variables** tab. The project's Shared Variables don't reach the app until they're linked to the service.
   - the six from step 2, with `PUBLIC_BASE_URL` set to the new `https://<name>.up.railway.app`
   - `PORT` = `8080`, to match the domain
   - `RAILWAY_DEPLOYMENT_DRAINING_SECONDS` = `30`. The default is 0, which cuts off a running turn on every redeploy, and its reply could go out twice
6. Click **Deploy** and wait for green. `https://<name>.up.railway.app/healthz` should say `ok`.

**Good to know:**
- **Every push to the connected branch redeploys,** with a short gap. Don't push during a demo.
- **The free trial is 30 days or $5, with 1 GB of memory.** It's fine for a test. The [decision](decisions/hosting-railway-always-on.md) is the paid Hobby plan before anyone relies on it.
- **Run one copy per Twilio account.** Two would both answer missed messages, so stop the local one first.

## 4. Point the number at the app
The webhook is set on the WhatsApp sender, not in the sandbox settings.

1. In the Twilio console: **Communications** > **Phone numbers & senders** > **Buy and manage** > **WhatsApp** tab, then click the number.
2. **Configuration details** > **Edit Details**.
3. **Webhook URL:** `https://<host>/twilio/whatsapp`. **HTTP Format:** `POST`.
4. Leave the status callback empty, then **Save changes**.

## 5. Smoke test (2 min)
1. Send `hola` to the number.
2. Expect the greeting and the first question within a few seconds. A slow turn sends "Un segundo…" first.
3. Answer one or two questions. On a yes or no question you should see buttons, or the options as text (`Sí / No`) if Twilio refused the buttons. Either is fine.
4. Open the app's address, log in as `demo`. You should be in the list as **in progress**, with the transcript on your page.
5. **Don't test STOP on a phone you need again.** Nothing is sent to it after that.

## Short alternative: the Twilio sandbox
A shared Twilio number for testing. Nothing to register, but each phone has to join, and your own templates can't be sent.

1. In the Twilio console, find the WhatsApp sandbox (search "sandbox": the menus differ between accounts, and some new ones don't show it).
2. Note the sandbox number and the **join code**. Set `twilio_whatsapp_from` in [config/twilio.yaml](../config/twilio.yaml) to `whatsapp:+<the sandbox number>`.
3. From your phone, send the join code to that number. **It lasts 3 days,** then you rejoin.
4. Put the variables from step 2 in `.env` (git ignores it), without `PORT`, and load them: `set -a; source .env; set +a`.
5. Start a tunnel: `cloudflared tunnel --url http://localhost:8000` or `ngrok http 8000`. Put the `https://` address it prints in `PUBLIC_BASE_URL`, and load `.env` again.
6. Start the app in that terminal: `uv run screening-serve`. `https://<tunnel address>/healthz` should say `ok`.
7. In the **Sandbox settings**, set **When a message comes in** to `https://<tunnel address>/twilio/whatsapp`, **POST**, and save. Then do the smoke test.

The quick tunnel's address changes every time you start it. Update the sandbox settings and `PUBLIC_BASE_URL` each time.

## If it doesn't work
| You see | Likely cause |
|---|---|
| App won't start, asks for `PHONE_HASH_KEY` or `SESSION_SECRET` | Variables not loaded in that terminal, or still staged on Railway |
| Railway says it's up, but the address shows an error | The domain's target port and `PORT` don't match |
| No reply, app log shows `403` or `signature check failed` | Wrong `TWILIO_AUTH_TOKEN`, or `PUBLIC_BASE_URL` isn't the address Twilio calls |
| No reply, app log shows nothing | The webhook address is wrong, or the tunnel stopped. Check `/healthz` through the same address |
| Log warns `inbound To ... is not twilio_whatsapp_from` | Fix the number in [config/twilio.yaml](../config/twilio.yaml) |
| "A recruiter will send you a secure link" instead of the link | `PUBLIC_BASE_URL` isn't set |
| "Give me a moment", then nothing useful | `ANTHROPIC_API_KEY` is missing or wrong. It tries again after 1, 5 and 15 minutes, then says a recruiter will follow up |
| The portal shows a reply, but nothing reaches the phone. Twilio's log says **Undelivered**, error `63051` | Meta has locked the sender or the WhatsApp account. The sender can still say **Online**, and our portal doesn't show it, since the status callback isn't built. Appeal to Meta. It happened to ours on 29 Dec, with no reason given |
| Log shows `twilio_63015` | Sandbox only: your phone hasn't joined, or the 3 days are up. Send the join code again |
