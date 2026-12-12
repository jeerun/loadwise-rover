# Dispatch interpretation API

The optional **OpenAI API** map mode sends the operator’s English sentence and a small fleet catalogue to the team’s HTTPS Worker. The Worker calls the OpenAI Responses API and verifies the returned draft against the requested loads, vehicles and destinations. The map highlights the proposed receivers and asks for confirmation before dispatch. Local AI runs in the browser. QNX route admissions retain their existing provenance. [OpenAI Responses API](https://platform.openai.com/docs/api-reference/responses/create) · [Structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

## Run the offline checks

From the repository root, run the following with Node 22 or later.

```sh
node --test dispatch_api/worker.test.mjs
```

The tests mock the HTTPS response from OpenAI. They verify the request host, server-side authorization, strict output schema, storage setting, two-vehicle drafts and rejection of missing, refused, incomplete or contradictory responses. All tests run offline with a dummy key. A live trial requires an authorized OpenAI API project.

## Connect a team deployment

1. Select a team-owned Cloudflare Workers account for hosting and an OpenAI API project with access to the configured model. The sample uses `gpt-6-luna`, a high-volume model supporting Structured Outputs. `OPENAI_MODEL` can select another available GPT model that accepts `reasoning.effort: none` and strict JSON output. Configure usage limits and review billing before enabling the production endpoint. [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) · [OpenAI API quickstart](https://developers.openai.com/api/docs/quickstart) · [OpenAI API pricing](https://openai.com/api/pricing/)
2. In `dispatch_api/wrangler.jsonc`, set `name` to the team's Worker name and `ALLOWED_ORIGIN` to the exact origin of the map. The provided configuration permits `https://jeerun.github.io`. Choose a rate-limit namespace unique within the account. Use a separate configuration with an explicit loopback origin for browser development. A Pages origin applies to all repositories served under that origin.
3. From the repository root, use Wrangler 4.36 or later authenticated to the team’s Cloudflare account. Run `wrangler deploy --config dispatch_api/wrangler.jsonc`, then `wrangler secret put OPENAI_API_KEY --config dispatch_api/wrangler.jsonc`. Paste the OpenAI project key at Wrangler’s hidden prompt. The Worker accepts previews once the secret is present. Keep the key in the Worker secret store. [Cloudflare Worker secrets](https://developers.cloudflare.com/workers/configuration/secrets/)
4. Set `endpoint` in `operator_ui/static/fleet_dispatch_service.json` to the full HTTPS Worker URL ending in `/interpret`. Rebuild and publish the map through its usual release workflow. Leaving `endpoint` as `null` keeps the service disconnected.
5. On the released map select **OpenAI API** and preview “Send FL1 to Shipping F and FL2 to Packing D”. Inspect the two map destinations and fleet assignments before confirmation. The browser Network panel should show one POST to the configured Worker for that preview.

## Endpoint

`POST /interpret` accepts JSON with exactly two fields, `text` and the current map's `catalogue` (`stations`, `vehicles`, `tasks`). The response on success contains only validated identifiers, for example:

```json
{"ok":true,"legs":[{"task":"loaded-pallet","destination":"shipping","vehicle":"forklift"},{"task":"loaded-pallet","destination":"packing","vehicle":"forklift-2"}]}
```

A `null` vehicle requests automatic allocation in the map. A 422 response with `{"ok":false,"message":"…"}` asks the operator to clarify. A 429 response includes `Retry-After: 60`. A 503 response offers Local AI when the provider, rate limiter or deadline prevents a usable answer.

Requests are limited to 8 KiB, 350 characters of English input, five current vehicle IDs and 320 generated tokens. The Worker waits up to 12 seconds for inference. A caller timeout can occur after a provider invocation has started. Application code emits no prompt logs and the configuration disables Workers observability. OpenAI receives the sentence and normalized catalogue with `store: false`. The Worker reads up to 16 KiB of response data, discards upstream error text and returns only the validated draft or a fixed message. OpenAI’s API data controls describe any provider-side retention. [OpenAI API data controls](https://developers.openai.com/api/docs/guides/your-data) The shared rate limit permits ten valid preview attempts per minute per Cloudflare location. Cloudflare's distributed counters are approximate. CORS restricts browsers by origin and does not authenticate a direct HTTP client. Use account limits or an authenticated gateway for a private deployment. [Cloudflare rate limiting](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/)
