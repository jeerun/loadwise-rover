# Dispatch interpretation API

The optional **OpenAI API** map mode sends the operator’s English sentence and a small fleet catalogue to the team’s HTTPS Worker. The Worker calls the OpenAI Responses API and verifies the returned draft against the requested loads, vehicles and destinations. The map highlights the proposed receivers and asks for confirmation before dispatch. Local AI runs in the browser. QNX route admissions retain their existing provenance. [OpenAI Responses API](https://platform.openai.com/docs/api-reference/responses/create) · [Structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

Visitors can choose whose OpenAI project pays for a preview. With a personal key, the team's Worker receives the key transiently and forwards it to OpenAI in the authorization header for that request. The application does not log, persist or return it. OpenAI charges the selected project for inference, including when the visitor subsequently cancels the draft or leaves before confirming. Choosing a personal key keeps that preview on the visitor's account even if their key or quota is rejected. [OpenAI API pricing](https://developers.openai.com/api/docs/pricing/)

## Run the offline checks

From the repository root, run the following with Node 22 or later.

```sh
node --test dispatch_api/worker.test.mjs
```

The tests mock the HTTPS response from OpenAI. They cover team and personal billing selection, removal of personal authorization in transit, refusal of other origins, credential redaction on provider errors and the same rate limit and draft checks for both modes. They also verify the request host, strict output schema, storage setting and a two-vehicle draft. All tests run offline with dummy keys. A live trial requires an authorized OpenAI API project.

## Connect a team deployment

1. Select a team-owned Cloudflare Workers account for hosting and an OpenAI API project with access to the configured model. The sample uses `gpt-6-luna`, a high-volume model supporting Structured Outputs. `OPENAI_MODEL` can select another available GPT model that accepts `reasoning.effort: none` and strict JSON output. Configure usage limits and review billing before enabling the production endpoint. [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) · [OpenAI API quickstart](https://developers.openai.com/api/docs/quickstart) · [OpenAI API pricing](https://openai.com/api/pricing/)
2. In `dispatch_api/wrangler.jsonc`, set `name` to the team's Worker name and `ALLOWED_ORIGIN` to the exact origin of the map. The provided configuration permits `https://jeerun.github.io`. Choose a rate-limit namespace unique within the account. Use a separate configuration with an explicit loopback origin for browser development. A Pages origin applies to all repositories served under that origin.
3. From the repository root, use Wrangler 4.36 or later authenticated to the team’s Cloudflare account. Run `wrangler deploy --config dispatch_api/wrangler.jsonc`. The HTTPS Worker can handle personal-key previews without a team key. To offer team-funded previews as well, run `wrangler secret put OPENAI_API_KEY --config dispatch_api/wrangler.jsonc` and enter the team project key at Wrangler’s hidden prompt. [Cloudflare Worker secrets](https://developers.cloudflare.com/workers/configuration/secrets/)
4. Set `endpoint` in `operator_ui/static/fleet_dispatch_service.json` to the full HTTPS Worker URL ending in `/interpret`. Rebuild and publish the map through its usual release workflow. Leaving `endpoint` as `null` keeps the service disconnected.
5. Open the HTTPS map, select **OpenAI API**, choose a payment source and preview “Send FL1 to Shipping F and FL2 to Packing D”. Inspect the highlighted map destinations and fleet assignments before confirmation. Both API options require the deployment URL configured above. Local AI is available independently.

## Endpoint

For a team-funded preview, `POST /interpret` accepts two JSON fields, `text` and the current map's `catalogue` (`stations`, `vehicles`, `tasks`). A personal preview adds `"credential":"personal"` in the body and sends the visitor key only in the `Authorization: Bearer` header. A missing or malformed personal credential fails before calling OpenAI. The Worker accepts personal keys only from the configured HTTPS map origin over an HTTPS connection, calls the fixed OpenAI Responses endpoint once and rejects redirects. The response on success contains only validated identifiers.

```json
{"ok":true,"legs":[{"task":"loaded-pallet","destination":"shipping","vehicle":"forklift"},{"task":"loaded-pallet","destination":"packing","vehicle":"forklift-2"}]}
```

A `null` vehicle requests automatic allocation in the map. A 401 asks the visitor to check their personal key or model access. A 422 response asks the operator to clarify. A Worker rate-limit response includes `Retry-After: 60`. An OpenAI 429 on a personal preview indicates that the visitor should check their project quota. A 503 offers Local AI when the provider, rate limiter or deadline prevents a usable answer.

Requests are limited to 8 KiB, 350 characters of English input, five current vehicle IDs and 320 generated tokens. The Worker waits up to 12 seconds for inference. A caller timeout can occur after a provider invocation has started. Application code emits no prompt logs and the configuration disables Workers observability. OpenAI receives the sentence and normalized catalogue with `store: false`. The Worker reads up to 16 KiB of response data, discards upstream error text and returns only the validated draft or a fixed message. OpenAI’s API data controls describe any provider-side retention. [OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data) The shared rate limit permits ten valid preview attempts per minute per Cloudflare location. Cloudflare's distributed counters are approximate. CORS restricts browsers by origin and does not authenticate a direct HTTP client. Use account limits or an authenticated gateway for a private deployment. [Cloudflare rate limiting](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/)
