# Send a fresh dispatch request to QNX

On the operator's workstation, the square factory map can send a new route request to the local QNX 8 guest. The vehicle type, source, destination, gate state and blocked lanes are operator inputs. The guest decides whether to admit the route and returns the ordered waypoints, distance and minimum straight-aisle side clearance. A separate manual browser simulation supports driving controls.

## Run the presenter bridge

Start the registered guest with its existing project userspace and SSH host key. The workstation needs Python 3.12 or newer and its private project operator configuration. With the QNX 8 SDP environment activated, build the surveyed executable if the local build is missing. Then start the listener in a terminal.

```sh
python -m runtime.square_dispatch --build --qnx
python -m operator_ui.square_live --owner-config <private-operator-config.json> --port 8765
```

Open [the live presenter map](http://127.0.0.1:8765/Factory-Square.html). The listener binds to IPv4 loopback. The SSH destination must belong to a local VirtualBox host-only network or loopback. The bridge validates the existing guest identity, host key, project reference bundle, site hash and the round-tripped route executable. It reuses the verified guest program across sessions when the file is still present. Private configuration and build files stay outside the served directories.

Choose a vehicle, two distinct stations and a network condition, then submit. Each live answer has a new run ID and increasing sequence, the QNX identity and the native decision's measured duration. A disconnected guest yields an unavailable response. Restart the bridge after restoring connectivity, or after reaching its 1,000-request session limit. Ctrl+C stops the listener. The public site and a downloaded HTML file use their own browser controls and saved survey evidence.

## HTTP interface

- `GET /api/square/status` reports readiness, survey SHA-256, run ID, guest identity and an ephemeral token. The token is for requests originating from this local page.
- `POST /api/square/route` requires a matching local HTTP origin, the token in `X-LoadWise-Session`, and a JSON object with `site_sha256`, `vehicle`, `origin_station`, `destination`, `door_open`, `closed_edges` and `observed_at_ms` (current browser time in milliseconds). Survey age reaches the guest with the request. An admitted answer that arrives after its 250 ms validity window is suppressed.
- Native `ADMIT` and `HOLD` answers use HTTP 200. Their JSON contains the underlying request and reply, guest sequence, metric route, guest decision duration and host round-trip duration. A wrong survey, concurrent request or late reply yields 409. A lost guest yields 503. The public Internet has no route to this listener.

## Recorded commissioning

The [HTTP and native reply receipt](receipt.json) records a separate live session, `square-live-190b36fc88cd9a57`. All four requests passed through the actual HTTP handler and existing QNX message-passing executable.

| Request from E outbound to F shipping | Native outcome |
| --- | --- |
| Open shipping gate | Direct route, 6.70 m; 0.70 m side clearance |
| Closed shipping gate | East-arcade detour, 47.40 m; 0.375 m side clearance |
| Closed gate and east exit blocked | Hold, `DOOR_CLOSED` |
| Open gate, measurement already 750 ms old | Hold, `STALE_INPUT` |

Closing the test's actual SSH transport made the next POST return HTTP 503 with no additional native sequence. The accompanying checks also exercised a foreign origin, missing session token, altered survey identity and a private file request.

The current session also fetched the registered driving camera environment through the local presenter. The SHA-256 and byte count in `drive_environment` identify the exact HDR response. [Current HTTP and native decision record](receipt.json) · [Earlier four-decision run from release 7884e8c](receipt-7884e8c.json)

```sh
python -m operator_ui.check_square_live --check --negative
python -m operator_ui.check_square_live --record build/square-live-repeat/receipt.json --owner-config <private-operator-config.json> --negative
```

The portable checker validates the guest protocol, durations, route geometry and HTTP outcomes from the receipt without opening a socket. The second command starts its own disposable HTTP and SSH session, gathers fresh observations, then closes both.
