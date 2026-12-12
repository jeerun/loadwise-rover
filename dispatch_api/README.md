# Dispatch interpretation API

Open **AI dispatch → AI settings** on the [factory map](https://jeerun.github.io/loadwise-rover/) to choose how to draft the orders.

- **Local AI** starts selected. The interpreter runs in the visitor's browser.
- **My API key** uses the visitor's OpenAI project for one preview. The Worker forwards the key to OpenAI in the authorization header. The application clears the field and excludes credentials from logs, storage and responses.
- **Team API** lets judges preview orders with the team's Cloudflare secret. The Worker enforces a 90-day UTC window ending at `2027-03-12T08:22:09Z`. Reloading the page or redeploying the same configuration preserves the cutoff.

The two online modes send the English request and a fleet catalogue to the Worker. It calls the OpenAI Responses API and verifies the returned draft against the requested loads, vehicles and destinations. Preview can incur a charge even when the operator cancels the draft. The map highlights the proposal and confirms the orders using the existing scheduler and recorded QNX admissions. Switching modes is always explicit. [Responses API](https://platform.openai.com/docs/api-reference/responses/create) · [API pricing](https://developers.openai.com/api/docs/pricing/)

## Run the offline checks

From the repository root, run the following with Node 22 or later.

```sh
node --test dispatch_api/worker.test.mjs
```

The tests mock the HTTPS response from OpenAI. They cover team and personal billing selection, removal of personal authorization in transit, refusal of other origins, credential redaction on provider errors and the same rate limit and draft checks for both modes. They also verify the request host, strict output schema, storage setting and a two-vehicle draft. All tests run offline with dummy keys. A live trial requires an authorized OpenAI API project.

## Connect a team deployment

1. Select the team's Cloudflare Workers account. Each OpenAI project used for a preview needs access to the configured model. The sample uses `gpt-6-luna`. Set `OPENAI_MODEL` to select another model that accepts `reasoning.effort: none` and strict JSON output. [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) · [OpenAI API quickstart](https://developers.openai.com/api/docs/quickstart)
2. In `dispatch_api/wrangler.jsonc`, set `name` to the team's Worker name and `ALLOWED_ORIGIN` to the exact origin of the map. The production configuration also sets `ALLOWED_CUSTOM_ORIGIN` for [loadwiserover.com](https://loadwiserover.com/) alongside `https://jeerun.github.io`. Set `ALLOWED_CUSTOM_ORIGIN` to an empty string on single-origin deployments. Omitting it with `--keep-vars` may preserve the previous value. Check that a preflight from the retired origin returns 403. The www host redirects to the apex before the map loads. Choose a rate-limit namespace unique within the account. Use a separate configuration with an explicit loopback origin for browser development. A Pages origin applies to all repositories served under that origin.
3. Both builds read `operator_ui/static/fleet_dispatch_service.json`. Set `endpoint` to the Worker URL with `/interpret` appended. For team access use `"funding": "team-or-personal"` and specify `team_expires_at` in UTC with second precision. For visitor-only service use `"personal-only"` and omit the cutoff. A null endpoint keeps the map local.
4. From the repository root run `wrangler deploy --keep-vars --config dispatch_api/wrangler.jsonc`. The team uses the Worker secret `OPENAI_API`. To set it, use Cloudflare Settings → Variables and Secrets or Wrangler's interactive `wrangler secret put OPENAI_API --config dispatch_api/wrangler.jsonc`. Existing deployments using `OPENAI_API_KEY` take precedence if both exist. Keep the credential out of site files. [Cloudflare Worker secrets](https://developers.cloudflare.com/workers/configuration/secrets/)
5. Rebuild and publish the map when the configuration changes. Select **Team API** and preview “Send FL1 to Shipping F and FL2 to Packing D”. Verify the assignments before **Confirm 2 orders**. When the window closes, the Worker rejects team requests with HTTP 410 before inference. The expiry controls this service and leaves provider-side key retirement to the owner.

## Endpoint

For a team-funded preview, `POST /interpret` accepts two JSON fields, `text` and the current map's `catalogue` (`stations`, `vehicles`, `tasks`). A personal preview adds `"credential":"personal"` in the body and sends the visitor key only in the `Authorization: Bearer` header. A missing or malformed personal credential fails before calling OpenAI. The Worker accepts personal keys only from a configured HTTPS map origin over an HTTPS connection, calls the fixed OpenAI Responses endpoint once and rejects redirects. The response on success contains only validated identifiers.

```json
{"ok":true,"legs":[{"task":"loaded-pallet","destination":"shipping","vehicle":"forklift"},{"task":"loaded-pallet","destination":"packing","vehicle":"forklift-2"}]}
```

A `null` vehicle requests automatic allocation in the map. A 401 asks the visitor to check their personal key or model access. A 422 response asks the operator to clarify. A Worker rate-limit response includes `Retry-After: 60`. An OpenAI 429 on a personal preview indicates that the visitor should check their project quota. A 503 offers Local AI when the provider, rate limiter or deadline prevents a usable answer.

Requests are limited to 8 KiB, 350 characters of English input, five current vehicle IDs and 320 generated tokens. The Worker waits up to 12 seconds for inference. A caller timeout can occur after a provider invocation has started. Application code emits no prompt logs and the configuration disables Workers observability. OpenAI receives the sentence and normalized catalogue with `store: false`. The Worker reads up to 16 KiB of response data, discards upstream error text and returns only the validated draft or a fixed message. OpenAI’s API data controls describe any provider-side retention. [OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data) The shared rate limit permits ten valid preview attempts per minute per Cloudflare location. Cloudflare's distributed counters are approximate. CORS restricts browsers by origin and does not authenticate a direct HTTP client. Use account limits or an authenticated gateway for a private deployment. [Cloudflare rate limiting](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/)
