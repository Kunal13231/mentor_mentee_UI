# WhatsApp Cloud API Configuration

The integration uses the official Meta Graph/WhatsApp Cloud API and an approved WhatsApp Utility message template. The code defaults to mock mode; it does not send real messages until `WHATSAPP_MODE=cloud` and every required production setting is valid.

## Environment variables

Add these values to the ignored local `.env` or your deployment secret store. Do not commit tokens or app secrets.

| Variable | Required | Purpose |
|---|---:|---|
| `WHATSAPP_MODE` | Yes | `mock` (default, no network call) or `cloud` (explicit production send). |
| `WHATSAPP_ACCESS_TOKEN` | Cloud | Meta system-user access token with the required WhatsApp messaging permissions. |
| `WHATSAPP_PHONE_NUMBER_ID` | Cloud | Numeric phone-number ID assigned in WhatsApp Manager; not the public phone number. |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | Cloud | Numeric WhatsApp Business Account ID. |
| `WHATSAPP_API_VERSION` | Cloud | Supported Meta Graph API version, such as `vNN.0`. |
| `WHATSAPP_TEMPLATE_NAME` | Cloud | Exact name of the approved Utility template, using lowercase letters, digits, and underscores. |
| `WHATSAPP_TEMPLATE_LANGUAGE` | Optional | Exact approved template language/locale; defaults to `en_US`. |
| `WHATSAPP_APP_SECRET` | Cloud | Meta App Secret used to validate `X-Hub-Signature-256`. |
| `WHATSAPP_WEBHOOK_VERIFY_TOKEN` | Cloud | A strong, independently generated verification string configured in both the environment and Meta webhook subscription. |
| `WHATSAPP_WEBHOOK_URL` | Cloud | Public HTTPS URL ending in `/webhooks/whatsapp`, registered as the Meta callback URL. |

The server also requires its existing database and `SESSION_SECRET` settings. No credential is embedded in Python, HTML, CSS, or JavaScript.

## Utility template contract

Create and get Meta approval for a Utility template before using Cloud mode. The sender supplies three text body parameters, in this order:

1. Student name
2. Attendance date in `YYYY-MM-DD`
3. Subject name

The approved body must have three matching placeholders, the selected language must match the approved locale, and the template name must match `WHATSAPP_TEMPLATE_NAME` exactly. Template approval cannot be verified by this application; an operator must confirm approval in WhatsApp Manager before enabling Cloud mode.

## Meta setup sequence

1. Create/configure the Meta Business portfolio and Meta App with WhatsApp product access; complete required business/phone verification and assign a least-privilege system user.
2. Obtain the production access token, WABA ID, and phone-number ID from Meta's WhatsApp setup pages. Configure the requested API version supported by the account.
3. Create the Utility template, submit it for approval, and verify its exact name, language, and three body parameters.
4. Deploy this app at a stable HTTPS origin and set `WHATSAPP_WEBHOOK_URL` to `https://<your-host>/webhooks/whatsapp`. The path is fixed by the app; the public host is deployment-configurable.
5. In the Meta App webhook settings, provide `WHATSAPP_WEBHOOK_VERIFY_TOKEN`, complete GET verification, subscribe the WhatsApp `messages` field, and confirm POST requests reach the endpoint. POST signatures are checked against the raw body using `WHATSAPP_APP_SECRET`.
6. Put secrets in the process/deployment environment, set `WHATSAPP_MODE=cloud`, and restart the worker. Do not enable production sending before the template and webhook are verified.

## Runtime behavior

- The client sends `POST https://graph.facebook.com/{WHATSAPP_API_VERSION}/{WHATSAPP_PHONE_NUMBER_ID}/messages`, using a bearer token only on the server and a 5-second connect/15-second read timeout.
- The payload sends an approved template and its three body parameters. No free-form message text is sent.
- HTTP 429/5xx and transport failures are retried in the background with bounded delays; other API rejections become failed log records. An Admin can explicitly retry a failed record.
- The Cloud API response message ID is stored, then sent/delivered/read/failed status webhooks update the corresponding log. Duplicate status callbacks are idempotent and older statuses cannot move a record backwards from delivered/read.
- Logs contain HTTP status and safe error summaries only, never access tokens or raw API/webhook payloads. Guardian numbers are masked in notification/contact list APIs.
- Mock mode returns/stores `mocked`, not `sent`, and makes no network request.

Meta and MySQL do not share a transaction or idempotency key for a send. If a worker loses the connection after Meta accepts a request but before it persists the message ID, the external outcome is uncertain. This implementation prevents duplicate database queue rows and serializes workers, but does not claim mathematically exactly-once delivery across that failure case.
