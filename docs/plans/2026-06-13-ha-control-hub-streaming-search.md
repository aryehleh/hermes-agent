# Home Assistant Control Hub Streaming Search Implementation Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** Add a native-feeling streaming availability search bar inside Aryeh's Home Assistant Control Hub Remote/Apple TV interface, backed by Hermes' existing TMDb/Doppler streaming search logic.

**Architecture:** Home Assistant remains the UI/control layer. Hermes remains the secure backend for TMDb/RapidAPI secrets, provider normalization, subscribed-platform filtering, geo/platform ranking, caching, and result shaping. The HA dashboard/card calls a small authenticated Hermes API endpoint and renders sanitized results; no TMDb/RapidAPI secrets or provider logic are placed in Lovelace/static frontend JS.

**Tech Stack:** Hermes gateway API server (`gateway/platforms/api_server.py`), existing streaming tool (`tools/streaming_search_tool.py`), existing `/stream` ranking/format helpers (`gateway/streaming_command.py`), pytest tests under `tests/gateway/`, Home Assistant Lovelace storage dashboard `control_hub` at `/control-hub`, optional custom frontend asset under `/config/www/` only for UI rendering, HA REST/WebSocket for dashboard save/verify.

---

## Source Package Received

Aryeh provided `appletv-vpn-package.zip`, extracted for inspection at `/tmp/appletv-vpn-package-inspect/vpn-package/` from `/home/dennis/.hermes/document_cache/doc_743c2a5df33a_appletv-vpn-package.zip`.

Authoritative package instruction: read `HERMES-BRIEF-PHASE0.md` first. The package is a proposed design and starting templates, not drop-in final code. Phase 0 discovery must verify the live environment, reconcile against reality, produce a tailored plan, and stop for approval before any code/container/router/HA config changes.

Key package files:
- `HERMES-BRIEF-PHASE0.md` — required Phase 0 discovery and approval workflow.
- `README-HERMES.md` — proposed architecture/build guide.
- `homeassistant/dashboard-vpn-card.yaml` — manual VPN/app control card template.
- `homeassistant/configuration-snippet.yaml` — HA rest_command/status/helper template.
- `hermes/hermes_endpoint.py` — proposed standalone `/watch` and `/watch/select` endpoint template.
- `hermes/switch_location.py` — proposed Gluetun country switch + Apple TV relaunch template.
- `vps-gluetun/`, `vps-wireguard/`, `router/` — proposed VPN network path templates.

## Working Goal

Package `/goal`: enable this flow: a title search returns the countries where it streams; the user picks one via WhatsApp or the HA dashboard; the Apple TV's internet exit switches to that country and the chosen streaming app reloads with the correct regional catalog. Success means from a cold request, the Apple TV plays a region-locked title within ~60 seconds of selection, repeatably, for Netflix / Max / Hulu / Prime / Disney+.

Immediate implementation goal for this plan: first complete Phase 0 discovery/reconciliation and produce the tailored plan for approval; do not build until approved. When approved, build one integrated, production-quality streaming search experience inside the existing Home Assistant Control Hub Remote/Apple TV surface, reusing prior `/stream`, Control Hub, and package work instead of recreating it. Home Assistant should feel like the native UI; Hermes should remain the secure streaming-search/backend-orchestration layer.

## Mandatory Decision Gates Before Coding

These gates direct all implementation decisions for this project:

1. **Documentation/source-of-truth gate:** confirm the current Control Hub implementation docs/package/files and the existing `/stream`/streaming-search code before changing anything.
2. **API endpoint gate:** confirm all required endpoints are available or explicitly create them with tests before wiring UI:
   - existing Hermes API server health/capabilities
   - new deterministic `POST /api/streaming/search`
   - Home Assistant path/proxy/service that can call Hermes
3. **Connection clarity gate:** document the exact request path from the HA search field to Hermes and back before building the final UI.
4. **Design-assets gate:** confirm all design elements/resources used by the existing Control Hub Remote view are available and connected: Lovelace dashboard config, resources, `/config/www` assets if any, custom cards, theme/card-mod resources, Universal Remote Card/Mushroom/card-mod as applicable.
5. **No-redo gate:** inspect prior sessions/code/dashboard state first and extend existing work; do not recreate the Control Hub or duplicate `/stream` logic unless the current implementation is missing or broken.
6. **Rendered-verification gate:** do not call the feature complete until `/control-hub/remote` is browser-rendered and inspected.

## Acceptance Criteria

1. The Control Hub Remote view contains an integrated movie/show search field near the Apple TV remote controls.
2. Submitting a title calls Hermes backend, not TMDb directly from the HA browser.
3. The frontend never receives TMDb/RapidAPI/Doppler secrets.
4. Results use the same ranking contract as WhatsApp `/stream`:
   - geo first: Israel, US, UK, Western Europe, Australasia, Asia, other
   - platform inside geo: Netflix, Max/HBO, Hulu, Prime Video, BBC iPlayer, Apple TV/Apple TV+, Disney+
5. Default display is compact and remote-native: five options max, provider + country flag + country.
6. UI has loading, empty, and error states.
7. If more than five results exist, the UI can request/show the next five without rerunning the full search where practical.
8. Dashboard render is verified in an authenticated browser on the actual `/control-hub/remote` route.
9. No physical device state is changed while implementing/verifying unless Aryeh explicitly approves a test action.

---

## Non-Goals for This Iteration

- Do not auto-change VPN country yet.
- Do not auto-open Netflix/Prime/Apple TV apps yet.
- Do not implement provider deeplink execution yet, except preserving enough metadata for a future action button.
- Do not rewrite the entire Control Hub unless the existing package install/config issue blocks editing the Remote view.

---

## Current Known Code Touchpoints

Hermes repo:
- `tools/streaming_search_tool.py`
  - existing TMDb search/provider logic
  - secret resolution from env/Doppler
  - provider normalization
- `gateway/streaming_command.py`
  - existing `/stream` ranking and five-result formatter
  - useful helpers: `_flatten_ranked_options`, `_ranked_option`, `_format_option_page`
- `gateway/platforms/api_server.py`
  - existing aiohttp API server
  - route registration happens in `connect()` around lines 3397-3423
  - auth is handled by `_check_auth(request)`
- Tests:
  - `tests/gateway/test_stream_command.py`
  - `tests/tools/test_streaming_search_tool.py`
  - create new `tests/gateway/test_streaming_api_endpoint.py`

Home Assistant side:
- Storage-mode dashboard: `control_hub`
- URL path: `/control-hub`
- Remote view: `/control-hub/remote`
- Known Apple TV entities:
  - `media_player.apple_tv_box`
  - `remote.apple_tv_box`
  - `binary_sensor.living_room_apple_tv_box_keyboard_focus`

---

## Security Decision

Use Hermes API as backend. Do not put TMDb/RapidAPI keys in HA JS. Do not call Doppler from the browser. Do not duplicate provider ranking logic in Home Assistant.

The only secret Home Assistant/frontend should know is a narrow Hermes API credential or HA backend proxy credential. If possible, keep even that out of browser JS by routing through HA server-side `rest_command`/custom integration. If a direct browser call is used temporarily, it must be LAN-only, authenticated, CORS-limited, and treated as a phase-1 bridge, not final public exposure.

Preferred secure path:
1. Add Hermes endpoint: `POST /api/streaming/search`.
2. HA backend calls Hermes via `rest_command`/script or custom integration.
3. Dashboard uses HA service/websocket state to display returned sanitized results.

Fallback path if HA backend service wiring is too slow:
1. Custom Lovelace card calls Hermes API directly.
2. Hermes endpoint requires API key and binds only to LAN-safe host.
3. CORS is restricted to the HA origin.
4. Response contains only sanitized data.

---

## Phase 0: Discovery and Environment Gates

### Task 0.1: Check Home Assistant connectivity and current package state

**Objective:** Verify whether the previous exact package install/config-check issue still blocks dashboard work.

**Files:** None yet.

**Steps:**
1. Resolve HA URL/token from environment/Doppler without printing secrets.
2. Query HA `/api/` or `/api/states`.
3. Query Lovelace dashboards via WebSocket: `lovelace/dashboards/list`.
4. Fetch dashboard config for `control_hub` via WebSocket: `lovelace/config` with url path `control-hub` if needed.
5. Check whether `/control-hub/remote` currently exists and what cards/resources it uses.
6. If the remembered package install still has a failing `ha core check`, record the error and do not restart HA until fixed and approved.

**Verification:**
- Report stores checked: states, entity registry, device registry, area registry, Lovelace dashboards/config/resources, scripts/automations if relevant.
- Confirm whether the Remote tab is editable in storage mode or depends on package files under `/config`.

### Task 0.2: Check Hermes API server availability

**Objective:** Determine whether HA can call Hermes over HTTP.

**Files:** None yet.

**Steps:**
1. Inspect Hermes gateway config for `platforms.api_server` or `API_SERVER_ENABLED`.
2. Run local health check: `curl -s http://127.0.0.1:8642/health` if enabled.
3. Determine network route from HA host/container to Hermes host.
4. Confirm auth mode: `API_SERVER_KEY` required if network-accessible.

**Verification:**
- API health reachable locally.
- Document host/port/origin that HA will call.
- If API server is not enabled, plan config change but do not restart `hermes-gateway` without Aryeh approval.

---

## Phase 1: Backend Endpoint in Hermes

### Task 1.1: Extract reusable ranked streaming payload builder

**Objective:** Reuse `/stream` ranking logic for both WhatsApp and HA API without duplicating behavior.

**Files:**
- Modify: `gateway/streaming_command.py`
- Test: `tests/gateway/test_stream_command.py`

**Implementation direction:**
Add a public-ish helper such as:

```python
def build_streaming_options_payload(
    query: str,
    *,
    page_size: int = 5,
    start: int = 0,
) -> dict[str, Any]:
    """Return sanitized ranked streaming options for API/UI consumers."""
```

It should:
1. Call `streaming_search_tool(query, limit=5)`.
2. Select the first TMDb movie/TV result.
3. Call `streaming_search_tool(query, tmdb_id=..., media_type=..., limit=5)`.
4. Flatten ranked options with `_flatten_ranked_options(provider_payload, limit=None)`.
5. Return JSON-safe sanitized shape:

```json
{
  "success": true,
  "query": "mr inbetween",
  "title": {"name": "Mr Inbetween", "media_type": "tv", "year": "2018", "tmdb_id": 81358},
  "page": {"start": 0, "size": 5, "next_start": 5, "has_more": true},
  "options": [
    {"provider": "Disney+", "country_code": "US", "country": "US", "flag": "🇺🇸", "access": ["flatrate"]}
  ],
  "source": "tmdb_watch_providers"
}
```

Do not include secrets, raw TMDb payloads, or large overviews.

**Tests:**
- Existing `/stream` tests still pass.
- New unit test proves the helper accepts normalized provider-list shape.
- New unit test proves only ranked/subscribed providers appear.
- New unit test proves `has_more` and `next_start` are correct.

**Run:**
`pytest tests/gateway/test_stream_command.py tests/tools/test_streaming_search_tool.py -q`

### Task 1.2: Add authenticated Hermes API endpoint

**Objective:** Expose a deterministic non-agent endpoint for HA UI/backend.

**Files:**
- Modify: `gateway/platforms/api_server.py`
- Create: `tests/gateway/test_streaming_api_endpoint.py`

**Endpoint:**
`POST /api/streaming/search`

**Request:**
```json
{
  "query": "mr inbetween",
  "start": 0,
  "limit": 5
}
```

**Response:** same sanitized shape from Task 1.1.

**Rules:**
- Use `self._check_auth(request)` exactly like other protected API routes.
- Validate JSON body.
- `query` required, string, trimmed, max length 200.
- `start` integer >= 0, default 0.
- `limit` clamped to 1-10, default 5; UI should use 5.
- Return 400 for invalid input.
- Return 502 or 200 `{success:false,error}` for TMDb/tool errors; choose behavior consistent with existing API server error style.
- Do not instantiate full agent loop.

**Route registration:**
Add in `connect()` near existing API routes:

```python
self._app.router.add_post("/api/streaming/search", self._handle_streaming_search)
```

**Tests:**
- Unauthorized request is rejected when API key is configured.
- Missing query returns 400.
- Valid request returns sanitized options.
- Tool failure returns safe error without tracebacks/secrets.

**Run:**
`pytest tests/gateway/test_streaming_api_endpoint.py -q`

### Task 1.3: Add endpoint to capabilities

**Objective:** Make the endpoint discoverable to external UIs.

**Files:**
- Modify: `gateway/platforms/api_server.py`
- Test: existing/new API capabilities test if present, otherwise `tests/gateway/test_streaming_api_endpoint.py`

**Add capability entry:**
```json
"streaming_search": {"method": "POST", "path": "/api/streaming/search"}
```

**Verification:**
`GET /v1/capabilities` includes the endpoint.

---

## Phase 2: Home Assistant Bridge

### Task 2.1: Choose final HA bridge after discovery

**Objective:** Decide whether to use HA backend proxy or direct custom card HTTP call.

**Decision rules:**
- If we can edit `/config` safely and HA can store/use `secrets.yaml`, prefer HA backend `rest_command` + helper entities/custom card reading HA state.
- If current Control Hub package already uses custom JS and can safely call LAN API, use direct custom-card call as a temporary bridge with Hermes API auth and CORS restriction.
- Do not put TMDb/RapidAPI secrets in HA.

**Verification:**
- Decision documented before coding UI.

### Task 2.2A: Preferred backend-proxy bridge via HA rest_command/script

**Objective:** Have HA server-side call Hermes endpoint.

**Files, if `/config` access is available:**
- Modify/Create: `/config/packages/control_hub_streaming.yaml` or equivalent existing package file
- Potentially modify: `/config/configuration.yaml` includes/packages if not already present

**Entities/helpers:**
- `input_text.control_hub_streaming_query`
- `input_text.control_hub_streaming_results_json` or better a template/sensor if supported cleanly
- `script.control_hub_streaming_search`
- optional `input_number.control_hub_streaming_start`

**Backend call:**
Use `rest_command` to POST to Hermes:

```yaml
rest_command:
  hermes_streaming_search:
    url: "http://<hermes-host>:8642/api/streaming/search"
    method: POST
    headers:
      Authorization: "Bearer !secret hermes_api_key"
      Content-Type: "application/json"
    payload: >
      {"query":"{{ query }}", "start": {{ start | default(0) }}, "limit": 5}
```

Note: Validate exact HA templating support for `rest_command` response capture. If HA cannot capture response directly, use a small custom integration/python_script/AppDaemon/Node-RED/webhook proxy instead of abusing entities.

**Verification:**
- HA service call returns sanitized JSON.
- No secrets appear in frontend/browser console.

### Task 2.2B: Fallback custom card direct call

**Objective:** Add UI quickly while keeping TMDb secrets in Hermes.

**Files, if `/config/www` access is available:**
- Create/Modify: `/config/www/control-hub-streaming-search.js`
- Add Lovelace resource: `/local/control-hub-streaming-search.js?v=<cache-bust>`
- Modify dashboard Remote view to include custom card:

```yaml
- type: custom:control-hub-streaming-search
  title: Watch Finder
  hermes_url: "http://<hermes-host>:8642/api/streaming/search"
```

**Important:** Do not hardcode API key in JS if avoidable. If direct JS is unavoidable, use a short-lived/narrow API key only on LAN and treat as temporary. Better: call an HA-authenticated local proxy endpoint.

**Verification:**
- Browser devtools network tab shows no TMDb/RapidAPI keys.
- Only sanitized query/results cross the browser boundary.

---

## Phase 3: Remote UI Design

### Task 3.1: Design placement in Remote view

**Objective:** Integrate search without making the remote feel cluttered.

**UI placement:**
- Put a compact card/section immediately below the Apple TV status/header or above app-launch shortcuts.
- Label: `Find where to watch`
- Placeholder: `Movie or show…`
- Button: search icon or `Search`
- Results panel collapses/expands below the input.

**Visual style:**
- Dark glass/premium card matching Control Hub.
- Large mobile tap targets.
- No explanatory paragraphs.
- No raw JSON.
- No giant table.

**Result row format:**
`Netflix — 🇺🇸 US`

Optional secondary microcopy only if needed:
- loading: `Searching…`
- empty: `No matches on your ranked platforms.`
- error: `Search failed. Try again.`
- pagination: `More`

### Task 3.2: Implement result interactions

**Objective:** Make rows useful now and extensible later.

**Initial behavior:**
- Row tap selects/highlights the option.
- No automatic physical action yet.
- Optional button text after select: `Use this option` disabled/placeholder or hidden until execution flow is defined.

**Future metadata to preserve:**
- `tmdb_id`
- `media_type`
- `provider`
- `provider_ids`
- `country_code`
- `access`

**No physical device actions:**
- Do not switch VPN.
- Do not wake Apple TV.
- Do not open apps during UI verification.

---

## Phase 4: Dashboard Save and Render Verification

### Task 4.1: Save dashboard changes safely

**Objective:** Update Control Hub Remote view without disturbing other views.

**Steps:**
1. Fetch current Lovelace config.
2. Back up current dashboard JSON/YAML locally with timestamp.
3. Modify only the Remote view/card insertion point.
4. Save via WebSocket `lovelace/config/save` or exact package file route discovered in Phase 0.
5. Fetch config back and verify the card exists.

**Verification:**
- Dashboard still has Home, Remote, Details views.
- Referenced resources exist.
- No missing entity references introduced.

### Task 4.2: Browser-render verify

**Objective:** Prove it actually works in the rendered HA UI.

**Steps:**
1. Open authenticated browser to `/control-hub/remote`.
2. Mobile viewport first.
3. Check console errors.
4. Confirm search bar visible and not pushing essential remote controls unusably below fold.
5. Search a fixture/live title such as `Mr Inbetween`.
6. Verify loading state appears.
7. Verify result rows render compactly.
8. Verify no TMDb/RapidAPI secrets in browser network payloads.
9. Click `More` if available.
10. Capture screenshot for review.

**Acceptance:**
- No custom-card error.
- No clipped labels.
- No dark-on-dark unreadable text.
- No overlapping footer/nav.
- Remote controls remain usable.
- Search returns ranked options.

---

## Phase 5: Tests and Regression Gates

### Task 5.1: Hermes unit tests

**Run:**
```bash
pytest tests/gateway/test_stream_command.py tests/gateway/test_streaming_api_endpoint.py tests/tools/test_streaming_search_tool.py -q
```

**Expected:** all pass.

### Task 5.2: HA config checks

**Run only if package/YAML files changed and HA CLI access is available:**
```bash
ha core check
```

**Expected:** valid config. If it fails, stop and fix; do not restart.

### Task 5.3: Service restart approvals

**Hermes gateway restart:**
- Required after adding API endpoint.
- Ask Aryeh before restarting `hermes-gateway` if it disrupts active sessions.

**Home Assistant restart/reload:**
- Only if package/custom resource changes require it.
- Do not restart HA until `ha core check` passes and Aryeh approves.

---

## Rollback Plan

1. Restore backed-up Lovelace dashboard config.
2. Remove the streaming search card/resource from Remote view.
3. Keep Hermes endpoint code if harmless and tested, or revert commit if it causes gateway issues.
4. Restart/reload only the affected service with approval.

---

## Implementation Order Summary

1. Discover live HA dashboard/package state and Hermes API availability.
2. Add reusable Hermes streaming payload builder.
3. Add authenticated `POST /api/streaming/search` endpoint and tests.
4. Choose HA bridge: preferred HA backend proxy; fallback direct custom card with strict auth/CORS.
5. Add integrated search UI to Remote view.
6. Save dashboard safely with backup.
7. Render-test `/control-hub/remote` in browser.
8. Run tests/config checks.
9. Report what changed, what was verified, device states changed, limitations, and next options.

---

## Open Questions Before Execution

1. Is the current Control Hub still blocked by the remembered package install `ha core check` failure, or has that been fixed?
2. Should the first UI version only show results, or should tapping a result start a guided action flow for VPN/app launch?
3. Is a temporary direct custom-card-to-Hermes call acceptable if HA backend response capture is awkward, provided no TMDb/RapidAPI secrets are exposed?

Default assumption if Aryeh says "go": build result display only first, no physical actions, Hermes API backend, browser-verified Remote UI.
