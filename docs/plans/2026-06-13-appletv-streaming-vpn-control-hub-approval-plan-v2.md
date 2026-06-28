# Apple TV Streaming Search + VPN Control Hub — Approval Plan v2

Status: planning only. No implementation may start until Aryeh reviews and approves this plan.

Last updated: 2026-06-13

## 1. Working Goal

Build a decoupled system where Aryeh can:

1. Search for a movie/show from WhatsApp `/stream` or the Home Assistant Control Hub Remote dashboard.
2. Select the correct movie/show title.
3. See ranked provider+country options, e.g. `Netflix — 🇺🇸 United States`.
4. Select one provider+country option from WhatsApp or Home Assistant.
5. Trigger a backend orchestration flow that:
   - validates the selection;
   - switches the Apple TV internet exit country via Proton VPN running on the VPS;
   - routes Apple TV traffic through router WireGuard → VPS WireGuard → Gluetun → Proton;
   - launches/relaunches the selected streaming app if and only if app-control is verified;
   - eventually deep-links into the selected title if provider-specific deep-linking is verified.

Target success condition:

From a cold request, title search → location/provider selection → correct Apple TV streaming app reopened on the selected regional catalog in roughly 60 seconds, repeatably for Netflix, Max, Hulu, Prime Video, Disney+, BBC iPlayer, Apple TV, and any other subscribed provider we explicitly support.

Hard rule:

The modules must be decoupled. If dashboard work blocks, WhatsApp search still works. If VPN setup blocks, dashboard search still works. If app launch blocks, VPN status/switching still works. If deep-linking blocks, app launch still works. No module may be allowed to become an implicit prerequisite for unrelated modules.

---

## 2. Current Source-Backed Facts

### 2.1 Existing Hermes streaming search facts

Source files inspected:

- `/home/dennis/.hermes/hermes-agent/tools/streaming_search_tool.py`
- `/home/dennis/.hermes/hermes-agent/gateway/streaming_command.py`
- existing tests under `tests/tools/` and `tests/gateway/`

Confirmed behavior:

- `streaming_search_tool.py` searches TMDb `/search/multi` for movie/TV titles.
- For a selected `tmdb_id` + `media_type`, it calls TMDb watch-provider endpoints:
  - `/movie/{id}/watch/providers`
  - `/tv/{id}/watch/providers`
- It normalizes provider names into Aryeh's subscribed/known platform set.
- It keeps country availability data.
- It resolves provider/API secrets at runtime through Hermes environment/Doppler path.
- It does not require Home Assistant for search logic.
- `gateway/streaming_command.py` implements the deterministic WhatsApp `/stream` fast path.
- Current `/stream` flow:
  1. parse `/stream <query>`;
  2. search TMDb title candidates;
  3. select first usable movie/TV result;
  4. fetch watch providers for that title;
  5. flatten provider/country options;
  6. rank by geo and provider preference;
  7. return 5 rows;
  8. cache state for `more` pagination.
- Current `/stream` pagination state path:
  - `~/.hermes/cache/streaming_command_state.json`

### 2.2 Existing Hermes API server facts

Source file inspected:

- `/home/dennis/.hermes/hermes-agent/gateway/platforms/api_server.py`

Existing route infrastructure confirmed in code:

- `GET /health`
- `GET /health/detailed`
- `GET /v1/health`
- `GET /v1/models`
- `GET /v1/capabilities`
- `POST /v1/chat/completions`
- `POST /v1/responses`
- `GET /api/jobs`
- `GET /v1/runs`
- `POST /v1/runs`
- related run/job helper routes in the same adapter

Live status:

- Default `http://127.0.0.1:8642/health` was not listening during discovery.
- `~/.hermes/config.yaml` did not show an enabled `platforms.api_server` block.
- Therefore any Home Assistant → Hermes HTTP integration requires enabling/configuring the Hermes API server and restarting `hermes-gateway`, with Aryeh approval.

Design decision:

Use the existing Hermes API server adapter rather than the package's standalone `hermes_endpoint.py`, unless enabling the existing API server is blocked. This keeps one auth surface, one process, one route registry, one logging path, and avoids duplicating streaming logic.

### 2.3 Home Assistant facts

Read-only HA discovery was completed. No state-changing service was called during discovery.

HA connectivity:

- HA API reachable at internal URL.
- HA version: `2026.6.1`
- State: `RUNNING`
- Timezone: `Asia/Jerusalem`
- Country: `IL`
- Config source: `storage`

Relevant components loaded:

- `apple_tv`
- `apple_tv.media_player`
- `apple_tv.remote`
- `apple_tv.binary_sensor`
- `lovelace`
- `rest_command`
- `script`
- `automation`
- `input_text`
- `input_select`
- `input_boolean`
- `media_player`
- `remote`
- `hassio`
- `hacs`
- `shell_command`
- `python_script`

Apple TV device/entities:

- Device: Apple TV Box / Living Room
- Manufacturer: Apple
- Model: Apple TV 4K gen 3
- Area: `living_room`
- Software version: `26.5`
- Entities:
  - `media_player.apple_tv_box`
  - `remote.apple_tv_box`
  - `binary_sensor.living_room_apple_tv_box_keyboard_focus`

Current Apple TV behavior during discovery:

- `media_player.apple_tv_box` exposed:
  - `app_name`
  - `app_id`
  - `media_title`
  - `media_content_type`
- It did not expose:
  - `source`
  - `source_list`

Control Hub dashboard:

- Dashboard id: `control_hub`
- Title: `Control Hub`
- URL path: `/control-hub`
- Remote route: `/control-hub/remote`
- Mode: storage
- Views:
  1. Home: `/control-hub/home`
  2. Lights: `/control-hub/lights`
  3. Map: `/control-hub/map`
  4. Remote: `/control-hub/remote`
- Each view uses:
  - `custom:midnight-control-hub-card`
- Remote view passes:
  - `view: remote`

Lovelace resources:

- Universal Remote Card
- custom-brand-icons
- Mushroom
- Bubble Card
- card-mod
- `/local/hermes-control-hub/midnight-control-hub-card.js?v=apple-remote-overflow-fix-20260610132521`

Existing HA streaming/VPN artifacts:

Available but should not be treated as the target architecture:

- `script.tmdb_search`
- `rest_command.tmdb_search`
- `sensor.tmdb_search_result`
- `input_text.tmdb_api_key`
- `input_text.streaming_api_key`
- `automation.simple_tmdb_search`
- `automation.trigger_tmdb_search`
- `automation.clear_search_results`
- `automation.update_streaming_options`

Unavailable/orphaned-looking artifacts:

- `input_select.vpn_country`
- `input_select.chosen_stream`
- `input_text.search_query`
- `input_text.vpn_active_country`
- `input_text.search_result`
- `sensor.search_results`
- `script.apple_tv_netflix`
- `script.apple_tv_prime_video`
- `script.apple_tv_max`
- `script.apple_tv_bbc_iplayer`
- `script.apple_tv_hulu`
- `script.apple_tv_expressvpn`
- `script.apple_tv_netflix_deep_link`
- `script.apple_tv_reconnect`

Design decision:

Treat the old HA TMDb/search/VPN helpers as stale artifacts unless later YAML inspection proves they are actively wired. The new architecture should move search/provider logic to Hermes and leave HA as UI/control display.

### 2.4 Apple TV app launch and hard-quit verification result

Aryeh clarified an important distinction: the existing Control Hub Remote app buttons do work for launching apps. The real question for this plan is whether `media_player` supports hard-quitting an Apple TV app.

Read-only verification performed after that clarification:

- Read `media_player.apple_tv_box` state and decoded `supported_features`.
- Inspected `/api/services` schemas for `media_player`, `remote`, and `apple_tv`.
- Inspected loaded Control Hub JavaScript:
  - `/local/hermes-control-hub/midnight-control-hub-card.js`
  - local copy `/home/dennis/ha_control_hub_screenshots/designer-qa/midnight-control-hub-card.js`
- Inspected app-related scripts/entities.
- No HA service calls were made in this read-only verification.

Confirmed current Control Hub app button implementation:

- App buttons are defined as:
  - `TV`
  - `Netflix`
  - `YouTube`
  - `Prime Video`
  - `Disney+`
  - `Max`
- Click handler calls:

```js
source(src)
```

- Which calls Home Assistant:

```js
callService(
  'media_player',
  'select_source',
  { source: src },
  { entity_id: 'media_player.apple_tv_box' }
)
```

Therefore, the currently working Control Hub app buttons use `media_player.select_source` with app names as sources. A previous direct test with `Netflix` did not visibly switch from BBC iPlayer during polling, so there may be timing/context/UI-test differences to reconcile, but the dashboard source-of-truth is clear: the app buttons are wired through `media_player.select_source`, not scripts, URLs, or `remote.send_command`.

Media Player capabilities observed for `media_player.apple_tv_box`:

- `PAUSE`
- `SEEK`
- `VOLUME_SET`
- `PREVIOUS_TRACK`
- `NEXT_TRACK`
- `TURN_ON`
- `TURN_OFF`
- `PLAY_MEDIA`
- `VOLUME_STEP`
- `SELECT_SOURCE`
- `STOP`
- `PLAY`
- `SHUFFLE_SET`
- `BROWSE_MEDIA`
- `REPEAT_SET`

`media_player` services exposed by HA include:

- `turn_on`
- `turn_off`
- `toggle`
- `media_play`
- `media_pause`
- `media_play_pause`
- `media_stop`
- `play_media`
- `select_source`

Hard-quit verdict:

`media_player` itself does not expose a hard-quit / close-app / terminate-app Apple TV capability.

`apple_tv` domain services exposed only keyboard helpers:

- `apple_tv.append_keyboard_text`
- `apple_tv.clear_keyboard_text`
- `apple_tv.set_keyboard_text`

`remote` domain exposes:

- `remote.send_command`
- `remote.turn_on`
- `remote.turn_off`
- `remote.toggle`

Likely hard-quit path:

If hard-quit is possible through Home Assistant, it is not a `media_player` feature. It would likely need to be implemented as a separate remote-control adapter using `remote.send_command` sequences, for example opening the tvOS app switcher and dismissing the foreground app, or through a verified script/automation that performs that sequence. This requires a separate functional test and should not be assumed.

Existing script status:

- `script.apple_tv_power_or_wake` is available.
- App launch scripts such as `script.apple_tv_netflix`, `script.apple_tv_prime_video`, `script.apple_tv_max`, `script.apple_tv_bbc_iplayer`, `script.apple_tv_hulu`, `script.apple_tv_expressvpn`, and `script.apple_tv_netflix_deep_link` exist only as unavailable/orphaned-looking entities during discovery.

Immediate consequence:

The app-control adapter should be split into:

1. `launch_app` using the existing Control Hub-proven `media_player.select_source` path, with further live UI/state verification to reconcile the prior direct Netflix test.
2. `hard_quit_app`, initially blocked, because `media_player` does not support hard quit and a `remote.send_command`/script sequence must be separately designed and tested.
3. `refresh_app`, composed later as hard-quit if verified plus launch-app.

### 2.5 Package / VPN source facts

Package supplied by Aryeh:

- `/home/dennis/.hermes/document_cache/doc_743c2a5df33a_appletv-vpn-package.zip`

Extracted for inspection:

- `/tmp/appletv-vpn-package-inspect/vpn-package/`

Important package files:

- `HERMES-BRIEF-PHASE0.md`
- `README-HERMES.md`
- `homeassistant/dashboard-vpn-card.yaml`
- `homeassistant/configuration-snippet.yaml`
- `hermes/hermes_endpoint.py`
- `hermes/switch_location.py`
- `hermes/status_addon.py`
- `vps-gluetun/docker-compose.yml`
- `vps-wireguard/docker-compose.yml`
- `router/SETUP.md`

Package's topology:

Apple TV → Asus router WireGuard VPN Fusion → VPS WireGuard server → Gluetun → Proton VPN → internet.

Package's key routing decision:

- Router does not know about countries.
- Router holds one static WireGuard path to the VPS, applied only to Apple TV.
- Country switching happens inside Gluetun/Proton on the VPS.

VPS discovery facts:

- OS: Ubuntu 24.04.4 LTS
- Docker installed
- Docker Compose installed
- `/dev/net/tun` exists
- Current user did not have Docker socket access during discovery
- Port `8000` appeared free
- Port `51820/udp` appeared free
- Port `8642` not listening

Design decision:

The package's VPN topology is conceptually right, but implementation must be reconciled against real VPS/Docker permissions, Hetzner firewall, Gluetun API version, WireGuard routing, and router manual setup before any containers are started.

---

## 3. Non-Negotiable Design Decisions

### Decision 1 — Search belongs in Hermes, not HA frontend

Reason:

- Existing search logic already lives in Hermes.
- Hermes has the secret/runtime environment.
- HA frontend JavaScript is not a safe place for TMDb/RapidAPI/Doppler secrets.
- We need one source of truth for WhatsApp and dashboard results.

Implementation consequence:

- HA dashboard calls Hermes or an HA backend proxy to Hermes.
- HA displays sanitized results only.
- HA must not own TMDb/RapidAPI provider ranking logic.

### Decision 2 — Existing `/stream` must remain a deterministic fast path

Reason:

- Aryeh wants explicit slash command behavior.
- `/stream` already avoids the LLM loop.
- It is fast and state-backed.

Implementation consequence:

- Keep `/stream <title>` working.
- Add `/watch <number>` or interactive row selection as a separate deterministic path.
- Do not replace `/stream` with a general conversational intent.

### Decision 3 — Use one shared result builder for WhatsApp and HA

Reason:

- Avoid two rankers.
- Avoid HA results differing from WhatsApp results.
- Avoid duplicated provider/country normalization.

Implementation consequence:

- Extract a shared backend function from `gateway/streaming_command.py`, e.g.:
  - `build_streaming_search_payload(query, tmdb_id=None, media_type=None, start=0, limit=5)`
- `/stream` and `/api/streaming/search` both call it.

### Decision 4 — App launch is not assumed

Reason:

- Live test showed `media_player.select_source` accepted `Netflix` but did not launch Netflix.
- Apple TV currently exposes `app_name`/`app_id`, not `source`/`source_list`.

Implementation consequence:

- App-launch adapter stays `blocked/not ready` until verified.
- `/api/watch/prepare` must not claim app launch support until an adapter passes functional verification.
- Dashboard result rows can still show search results and VPN readiness even if app launch is unavailable.

### Decision 5 — VPN and app launch are separate stages

Reason:

- VPN switching may work before app launch works.
- App launch may eventually use a method unrelated to VPN.
- Deep links may be provider-specific and fragile.

Implementation consequence:

- Separate endpoints:
  - `/api/vpn/status`
  - `/api/vpn/switch`
  - `/api/appletv/apps/status`
  - `/api/appletv/apps/launch`
  - `/api/watch/prepare`

### Decision 6 — Permanent Apple-TV-only VPS route is the default VPN design, pending router validation

Reason:

- Package explicitly designs static router tunnel and dynamic Gluetun country switching.
- This avoids reconfiguring the router on every selection.
- It keeps country switching centralized on the VPS.

Implementation consequence:

- Router setup is a manual one-time prerequisite.
- Apple TV can be assigned only to this VPN Fusion profile.
- Other devices remain on normal routing.
- If Apple TV needs bypass, that becomes a later router/manual control path, not part of the initial automation.

### Decision 7 — Deep-linking is a later adapter, not v1 acceptance

Reason:

- tvOS app deep links are provider-specific and may not be controllable through HA.
- Launching the correct app after VPN switch is already valuable.
- Requiring deep links upfront risks blocking the reliable base flow.

Implementation consequence:

- v1 target: search → select → switch VPN → launch/relaunch streaming app if verified.
- v2 target: provider-specific deep-link adapters.

### Decision 8 — Control Hub UI belongs in the custom card path

Reason:

- Current Control Hub Remote view is a panel using `custom:midnight-control-hub-card` with `view: remote`.
- Adding generic Lovelace cards would not match the existing design architecture.

Implementation consequence:

- Extend `/local/hermes-control-hub/midnight-control-hub-card.js` if file access permits.
- Bump Lovelace resource cache version after edits.
- Browser-render `/control-hub/remote` before calling dashboard work complete.

### Decision 9 — Every endpoint returns explicit readiness and blockers

Reason:

- The system is intentionally decoupled.
- Users must know whether failure is search, VPN, router, app launch, or deep link.

Implementation consequence:

- Responses include `ready`, `configured`, `blocked_by`, `stage`, and `stage_results` fields.

---

## 4. Complete Endpoint/API Route Inventory

This section lists every relevant route: existing, proposed, Home Assistant, Gluetun, and external provider APIs.

### 4.1 Existing Hermes API Server Routes

These exist in `gateway/platforms/api_server.py` route infrastructure:

1. `GET /health`
   - Purpose: basic API server health.
   - Used by: operators / HA health probe.

2. `GET /health/detailed`
   - Purpose: detailed API server health.
   - Used by: operators.

3. `GET /v1/health`
   - Purpose: OpenAI-compatible-ish health endpoint.
   - Used by: OpenWebUI/API clients.

4. `GET /v1/models`
   - Purpose: list available models.
   - Not directly used by this project.

5. `GET /v1/capabilities`
   - Purpose: expose server capabilities.
   - Must be extended to include streaming/watch capabilities.

6. `POST /v1/chat/completions`
   - Purpose: chat completions API.
   - Not used for deterministic streaming search path.

7. `POST /v1/responses`
   - Purpose: responses API.
   - Not used for deterministic streaming search path.

8. `GET /api/jobs`
   - Purpose: existing job listing.
   - Not used by streaming/VPN unless later job tracking is integrated.

9. `GET /v1/runs`
   - Purpose: existing run listing/status.
   - Not required for v1.

10. `POST /v1/runs`
   - Purpose: existing run creation.
   - Not required for v1.

Live status:

- API server not currently listening on `127.0.0.1:8642` during discovery.

Required action before using proposed routes:

- Configure/enable API server.
- Restart `hermes-gateway` after Aryeh approval.
- Verify `/health` and `/v1/capabilities` from Home Assistant network path.

### 4.2 Existing WhatsApp Gateway Commands

1. `/stream <query>`
   - Current status: implemented fast path.
   - Handler: `gateway/streaming_command.py`
   - Purpose: search title and return ranked provider/country results.
   - Current result count: 5 rows at a time.
   - State cache: `~/.hermes/cache/streaming_command_state.json`

2. `more`, `next`, `show more`
   - Current status: implemented.
   - Purpose: paginate last `/stream` result set.

Proposed WhatsApp commands:

3. `/watch <number>`
   - Purpose: select numbered result from last `/stream` response.
   - Calls backend watch orchestrator or dry-run if execution not ready.
   - Must validate stale cache/expiry.

4. `/watch status`
   - Purpose: show VPN/app orchestration readiness.

5. `/watch cancel` or `/watch reset`
   - Purpose: clear active selection/session state.

Optional later:

6. WhatsApp interactive list/button rows
   - Payload carries `option_id`, not raw provider/country strings.
   - Only after platform adapter support is verified.

### 4.3 Proposed Hermes Streaming Routes

#### 4.3.1 `GET /api/streaming/status`

Purpose:

Return readiness of the streaming search subsystem.

Response:

```json
{
  "ok": true,
  "ready": true,
  "configured": true,
  "providers": {
    "tmdb": {"configured": true, "ready": true},
    "rapidapi": {"configured": true, "ready": true, "required_for_v1": false}
  },
  "subscribed_provider_keys": ["netflix", "max", "hulu", "prime", "disney", "apple_tv", "bbc_iplayer", "cellcom_tv"],
  "search_cache": {"enabled": true, "ttl_seconds": 900}
}
```

Failure/not-ready response:

```json
{
  "ok": false,
  "ready": false,
  "configured": false,
  "blocked_by": ["tmdb_key_missing"]
}
```

No side effects.

#### 4.3.2 `POST /api/streaming/search`

Purpose:

Search a query and return sanitized title candidates and provider/country options.

Request:

```json
{
  "query": "mr inbetween",
  "tmdb_id": null,
  "media_type": null,
  "start": 0,
  "limit": 5,
  "include_all_options": false
}
```

Response:

```json
{
  "ok": true,
  "query": "mr inbetween",
  "intent_id": "strm_20260613_abc123",
  "source": "tmdb_watch_providers",
  "selected_title": {
    "tmdb_id": 81358,
    "media_type": "tv",
    "name": "Mr Inbetween",
    "year": "2018",
    "poster_path": null
  },
  "title_candidates": [
    {
      "tmdb_id": 81358,
      "media_type": "tv",
      "name": "Mr Inbetween",
      "year": "2018",
      "rank": 1
    }
  ],
  "page": {
    "start": 0,
    "limit": 5,
    "returned": 5,
    "total_known": 28,
    "has_more": true,
    "next_start": 5
  },
  "options": [
    {
      "option_id": "opt_abc123_0001",
      "rank": 1,
      "provider": "Netflix",
      "provider_key": "netflix",
      "provider_ids": [8],
      "country_code": "US",
      "country_name": "United States",
      "country_proton": "United States",
      "flag": "🇺🇸",
      "access": ["flatrate"],
      "executable": false,
      "execution_blockers": ["vpn_not_ready", "app_launch_not_verified"]
    }
  ]
}
```

Side effects:

- Writes a short-lived sanitized cache entry keyed by `intent_id` / `option_id`.
- Does not touch VPN.
- Does not touch Apple TV.
- Does not touch HA state.

#### 4.3.3 `GET /api/streaming/intent/{intent_id}`

Purpose:

Return cached search intent and options for pagination/selection validation.

Response:

```json
{
  "ok": true,
  "intent_id": "strm_20260613_abc123",
  "query": "mr inbetween",
  "selected_title": {...},
  "options": [...],
  "expires_at": "2026-06-13T08:00:00Z"
}
```

Side effects:

- None.

#### 4.3.4 `POST /api/streaming/select`

Purpose:

Validate a selected `option_id` and return the canonical watch intent object.

Request:

```json
{
  "intent_id": "strm_20260613_abc123",
  "option_id": "opt_abc123_0001"
}
```

Response:

```json
{
  "ok": true,
  "watch_intent": {
    "intent_id": "strm_20260613_abc123",
    "option_id": "opt_abc123_0001",
    "title": {...},
    "selection": {
      "provider": "Netflix",
      "provider_key": "netflix",
      "country_code": "US",
      "country_name": "United States",
      "country_proton": "United States",
      "flag": "🇺🇸"
    },
    "readiness": {
      "search": true,
      "vpn": false,
      "app_launch": false,
      "deeplink": false
    }
  }
}
```

Side effects:

- None except cache access.

### 4.4 Proposed Hermes VPN Routes

#### 4.4.1 `GET /api/vpn/status`

Purpose:

Return current VPN/Gluetun/routing readiness and current public exit country if available.

Response if not installed:

```json
{
  "ok": true,
  "configured": false,
  "ready": false,
  "blocked_by": ["gluetun_not_running", "wireguard_not_running", "router_not_configured"]
}
```

Response if installed:

```json
{
  "ok": true,
  "configured": true,
  "ready": true,
  "gluetun": {
    "reachable": true,
    "vpn_status": "running",
    "control_api": "http://127.0.0.1:8000"
  },
  "exit": {
    "ip": "x.x.x.x",
    "country": "United States",
    "region": "..."
  },
  "wireguard": {
    "server_container": "wg-server",
    "peer": "appletv",
    "port": 51820,
    "ready": true
  },
  "router": {
    "configured": null,
    "reason": "manual confirmation required"
  }
}
```

Side effects:

- None.

#### 4.4.2 `POST /api/vpn/switch`

Purpose:

Switch Gluetun/Proton exit country only.

Request:

```json
{
  "country_proton": "United States",
  "timeout_seconds": 60,
  "dry_run": false,
  "request_id": "req_abc123"
}
```

Response success:

```json
{
  "ok": true,
  "stage": "vpn_switch",
  "country_requested": "United States",
  "country_confirmed": "United States",
  "ip": "x.x.x.x",
  "elapsed_seconds": 23
}
```

Response failure:

```json
{
  "ok": false,
  "stage": "gluetun_set_country",
  "error": "control_api_unreachable",
  "blocked_by": ["gluetun_not_running"]
}
```

Side effects:

- Changes Gluetun/Proton VPN country if `dry_run=false`.
- Does not launch apps.
- Does not call HA.
- Does not change router config.

#### 4.4.3 `POST /api/vpn/refresh-status`

Purpose:

Force a fresh status poll and cache update.

Request:

```json
{"timeout_seconds": 10}
```

Side effects:

- Network/status checks only.
- No VPN country switch.

### 4.5 Proposed Hermes Apple TV App Routes

Because media-player source launch is not verified, these routes start in `not_ready` state until an adapter is proven.

#### 4.5.1 `GET /api/appletv/status`

Purpose:

Return current Apple TV state as seen by HA.

Response:

```json
{
  "ok": true,
  "entity_id": "media_player.apple_tv_box",
  "remote_entity_id": "remote.apple_tv_box",
  "state": "playing",
  "app_name": "BBC iPlayer",
  "app_id": "uk.co.bbc.iplayer",
  "media_title": "Bluey",
  "source": null,
  "source_list": null,
  "app_launch_verified": false
}
```

Side effects:

- None.

#### 4.5.2 `GET /api/appletv/apps/status`

Purpose:

Return app-control capability/readiness.

Response currently expected:

```json
{
  "ok": true,
  "ready": false,
  "verified_methods": [],
  "failed_methods": [
    {
      "method": "media_player.select_source",
      "tested_source": "Netflix",
      "ha_response": "200 OK",
      "result": "accepted_by_ha_but_app_did_not_change"
    }
  ],
  "blocked_by": ["app_launch_method_not_verified"]
}
```

Side effects:

- None.

#### 4.5.3 `POST /api/appletv/apps/launch`

Purpose:

Launch a provider app after a launch method is verified.

Request:

```json
{
  "provider_key": "netflix",
  "method": "auto",
  "dry_run": false,
  "timeout_seconds": 30
}
```

Response while blocked:

```json
{
  "ok": false,
  "stage": "app_launch",
  "error": "app_launch_method_not_verified",
  "blocked_by": ["media_player_select_source_failed_functional_test"]
}
```

Future success response:

```json
{
  "ok": true,
  "stage": "app_launch",
  "provider_key": "netflix",
  "method": "verified_adapter_name",
  "before": {"app_name": "BBC iPlayer"},
  "after": {"app_name": "Netflix"},
  "elapsed_seconds": 8
}
```

Side effects:

- Launches/switches app only if a verified adapter exists and `dry_run=false`.

#### 4.5.4 `POST /api/appletv/apps/quit`

Purpose:

Quit/close current app only after a safe quit method is verified.

Initial status:

- Not implemented in v1.
- Must be tested separately.
- Must not use blind remote command sequences without proof.

Request shape eventually:

```json
{
  "provider_key": "netflix",
  "dry_run": false,
  "method": "verified_adapter_name"
}
```

#### 4.5.5 `POST /api/appletv/apps/refresh`

Purpose:

High-level app refresh: optional quit → launch.

Initial status:

- Blocked until launch/quit methods are verified.

Request:

```json
{
  "provider_key": "netflix",
  "force_quit": false,
  "dry_run": false
}
```

### 4.6 Proposed Hermes Watch Orchestration Routes

#### 4.6.1 `GET /api/watch/readiness`

Purpose:

Return readiness of every stage.

Response:

```json
{
  "ok": true,
  "ready_for_full_watch": false,
  "stages": {
    "search": {"ready": true},
    "selection": {"ready": true},
    "vpn": {"ready": false, "blocked_by": ["gluetun_not_running"]},
    "router": {"ready": false, "blocked_by": ["manual_setup_not_confirmed"]},
    "app_launch": {"ready": false, "blocked_by": ["app_launch_method_not_verified"]},
    "deeplink": {"ready": false, "required_for_v1": false}
  }
}
```

#### 4.6.2 `POST /api/watch/prepare`

Purpose:

Compose the flow after user selects an option.

Request:

```json
{
  "intent_id": "strm_20260613_abc123",
  "option_id": "opt_abc123_0001",
  "dry_run": false,
  "switch_vpn": true,
  "launch_app": true,
  "force_quit": false,
  "attempt_deeplink": false,
  "timeout_seconds": 75
}
```

Response when app launch blocked but VPN can run:

```json
{
  "ok": false,
  "stage": "app_launch",
  "partial_success": true,
  "stage_results": {
    "selection": {"ok": true},
    "vpn": {"ok": true, "country_confirmed": "United States"},
    "app_launch": {"ok": false, "blocked_by": ["app_launch_method_not_verified"]},
    "deeplink": {"attempted": false}
  }
}
```

Response for dry-run:

```json
{
  "ok": true,
  "dry_run": true,
  "would_execute": [
    "validate_selection",
    "switch_vpn_to_United States",
    "launch_app_netflix"
  ],
  "blocked_by": ["app_launch_method_not_verified"]
}
```

Side effects:

- Validates cached selection.
- Switches VPN only if requested and ready.
- Launches app only if requested and verified.
- Does not deep-link unless explicitly requested and adapter verified.

#### 4.6.3 `GET /api/watch/jobs/{job_id}`

Purpose:

If full watch preparation becomes asynchronous, this returns job status.

Initial decision:

- Do not implement unless synchronous endpoint proves too slow/unreliable.
- Keep it in design as optional.

### 4.7 Home Assistant API Routes Used by Hermes

These are not new endpoints we build; they are HA API calls Hermes may use.

1. `GET /api/`
   - Purpose: HA API health.

2. `GET /api/config`
   - Purpose: HA version/config discovery.

3. `GET /api/states`
   - Purpose: read entities.

4. `GET /api/states/media_player.apple_tv_box`
   - Purpose: read Apple TV media state.

5. `GET /api/states/remote.apple_tv_box`
   - Purpose: read Apple TV remote state.

6. `GET /api/services`
   - Purpose: inspect service schemas.

7. `POST /api/services/media_player/select_source`
   - Status: tested with Netflix; not functionally verified.

8. `POST /api/services/media_player/play_media`
   - Candidate future app/deeplink method; not yet tested.

9. `POST /api/services/media_player/search_media`
   - Candidate future search/deeplink method; not yet tested.

10. `POST /api/services/remote/send_command`
   - Candidate for remote navigation/force quit; not yet tested for this flow.

11. `POST /api/services/remote/turn_on`
   - Candidate wake path; not part of app launch verification.

12. WebSocket `lovelace/dashboards/list`
   - Purpose: dashboard discovery.

13. WebSocket `lovelace/config`
   - Purpose: Control Hub config discovery.

14. WebSocket `lovelace/config/save`
   - Purpose: dashboard save if needed; only after approval.

15. WebSocket `lovelace/resources`
   - Purpose: resource discovery.

### 4.8 Gluetun Control API Routes To Verify Against Running Version

Package references these paths, but exact Gluetun version/API must be verified after container setup:

1. `GET http://127.0.0.1:8000/v1/vpn/status`
   - Purpose: VPN status.

2. `PUT/POST http://127.0.0.1:8000/v1/vpn/settings`
   - Purpose: country/server setting change.
   - Exact method/body must be verified.

3. `GET http://127.0.0.1:8000/v1/publicip/ip`
   - Purpose: current public IP/country.

Design rule:

- Bind Gluetun control API to `127.0.0.1` only.
- Never expose it publicly.

### 4.9 External Provider APIs

TMDb:

1. `GET https://api.themoviedb.org/3/search/multi`
   - Used by Hermes search.

2. `GET https://api.themoviedb.org/3/movie/{tmdb_id}/watch/providers`
   - Used by Hermes provider lookup.

3. `GET https://api.themoviedb.org/3/tv/{tmdb_id}/watch/providers`
   - Used by Hermes provider lookup.

RapidAPI / streaming availability:

- Optional for deeplink lookup.
- Not required for v1 search results if TMDb watch providers are sufficient.
- Exact endpoint must be confirmed from current `streaming_search_tool.py` and live provider account before implementing deeplink support.

Proton/Gluetun:

- Proton WireGuard credentials are consumed by Gluetun.
- Hermes should not call Proton directly for v1 if Gluetun manages VPN connection.

---

## 5. Complete Decoupled Module Plan

### Module A — Streaming Search Core

Purpose:

Convert a query into title candidates and provider+country options.

Files:

- Existing: `tools/streaming_search_tool.py`
- Existing: `gateway/streaming_command.py`
- New/refactored: `gateway/streaming_payload.py` or similar

Inputs:

- query
- optional tmdb_id
- optional media_type
- start
- limit

Outputs:

- selected_title
- title_candidates
- options
- intent_id
- pagination metadata

Must not depend on:

- Home Assistant
- VPN
- Apple TV state
- Gluetun
- dashboard UI

Build steps:

1. Extract result-building/ranking logic from `streaming_command.py` into a reusable module.
2. Preserve current WhatsApp formatting exactly unless changing it is approved.
3. Add tests to confirm old `/stream` output behavior still works.
4. Add normalized option IDs.
5. Add sanitized intent cache.
6. Add `/api/streaming/search`.

Independent acceptance:

- `/stream title` works.
- `/api/streaming/search` works.
- No VPN/app readiness required.

### Module B — Selection State / Intent Cache

Purpose:

Make a user's provider+country click deterministic and safe.

Files:

- New: `gateway/streaming_intents.py`
- Cache path: `~/.hermes/cache/streaming_intents.json` or SQLite if preferable

Responsibilities:

- Store search query, selected title, options.
- Map display row numbers and option IDs.
- Expire stale options.
- Prevent arbitrary provider/country injection.

Must not depend on:

- VPN
- HA dashboard
- Apple TV

Build steps:

1. Create intent model.
2. Add option ID generation.
3. Add TTL expiry.
4. Wire WhatsApp state and API state to same cache or compatible abstraction.
5. Add tests for stale/invalid option IDs.

Independent acceptance:

- Given a previous search, `/watch 1` or `POST /api/streaming/select` resolves to the same canonical selection.

### Module C — Hermes API Server Enablement

Purpose:

Expose deterministic backend routes to HA.

Files:

- Existing: `gateway/platforms/api_server.py`
- Config: `~/.hermes/config.yaml`

Build steps:

1. Decide API port/base URL.
2. Enable `platforms.api_server` in Hermes config.
3. Ensure auth is enabled and scoped.
4. Restart `hermes-gateway` only after Aryeh approval.
5. Verify from local VPS:
   - `GET /health`
   - `GET /v1/capabilities`
6. Verify from Home Assistant network path.

Independent acceptance:

- HA can reach Hermes API health route.
- No streaming/VPN features required yet.

### Module D — Control Hub Search UI

Purpose:

Add search/results display to `/control-hub/remote`.

Files:

- Existing: `/local/hermes-control-hub/midnight-control-hub-card.js`
- Lovelace resource cache entry for that file.

Build steps:

1. Locate actual editable file path behind `/local/hermes-control-hub/midnight-control-hub-card.js`.
2. Back up the file.
3. Add a Remote-view search panel in existing design language.
4. Add UI states:
   - idle
   - searching
   - ambiguous title
   - results
   - empty
   - error
   - execution unavailable
   - ready
   - executing
5. Wire search call to Hermes endpoint or HA backend proxy.
6. Do not expose TMDb/RapidAPI/Doppler secrets in frontend.
7. Bump Lovelace resource version.
8. Browser-render `/control-hub/remote`.

Must not depend on:

- VPN setup
- app launch verification
- Gluetun

Independent acceptance:

- User can search from dashboard and see provider+country results.
- Results clearly show if full watch action is not yet available.

### Module E — WhatsApp Selection UX

Purpose:

Allow selecting options from `/stream` without dashboard.

Files:

- Existing: `gateway/streaming_command.py`
- New or modified: gateway command routing for `/watch`
- Existing: `hermes_cli/commands.py`
- Existing: `gateway/run.py`

Build steps:

1. Add `/watch` as `gateway_only=True` command.
2. Dispatch in `gateway/run.py` while agent is busy and normal path.
3. Implement `/watch <number>` using last `/stream` state.
4. Implement `/watch status`.
5. Add tests.
6. Restart gateway only after approval.

Must not depend on:

- HA dashboard
- app launch
- VPN being ready, though execution will be disabled if VPN not ready.

Independent acceptance:

- `/stream title` then `/watch 1` returns dry-run/readiness or triggers approved execution.

### Module F — VPN Infrastructure

Purpose:

Create Apple-TV-only route through VPS/Proton.

Files from package to adapt:

- `vps-gluetun/docker-compose.yml`
- `vps-wireguard/docker-compose.yml`
- `router/SETUP.md`

Production path to decide:

- likely under `~/services/apple-tv-vpn/` or `/opt/apple-tv-vpn/`

Build steps:

1. Resolve Docker permission path.
2. Pin Gluetun image version.
3. Pin linuxserver/wireguard image version.
4. Create Docker network `vpnnet`.
5. Start Gluetun bound to `127.0.0.1:8000`.
6. Verify Gluetun status/public IP endpoints.
7. Start WireGuard server on UDP 51820.
8. Set/persist wg-server default route through Gluetun.
9. Generate `peer_appletv.conf`.
10. Have Aryeh configure Asus VPN Fusion manually.
11. Verify Apple TV public IP/country through browser/app/IP-check method.

Must not depend on:

- HA dashboard
- WhatsApp
- app launch

Independent acceptance:

- Apple TV traffic can exit via selected Proton country after manual router setup.

### Module G — VPN API Adapter

Purpose:

Expose status/switch endpoints to other modules.

Files:

- New: `gateway/vpn_control.py` or similar
- Modified: `gateway/platforms/api_server.py`

Build steps:

1. Implement Gluetun client with version-verified API paths.
2. Implement `GET /api/vpn/status`.
3. Implement `POST /api/vpn/switch`.
4. Add dry-run mode.
5. Add structured errors.
6. Add mocked tests.
7. Add live smoke test only after Gluetun running.

Must not depend on:

- HA
- app launch
- dashboard

Independent acceptance:

- `POST /api/vpn/switch` changes country and returns verified public IP/country.

### Module H — Apple TV App-Control Adapter

Purpose:

Find and wrap a reliable app launch/quit/refresh mechanism.

Current status:

- `media_player.select_source` with `source: Netflix` is NOT VERIFIED.
- It returned 200 OK but did not switch app.

Candidate methods to investigate next:

1. HA `media_player.play_media` with app/deeplink URL.
2. HA `media_player.search_media` if Apple TV supports it usefully.
3. HA `remote.send_command` sequences if reliable and visible.
4. Existing `script.apple_tv_power_or_wake` pattern for power only, not app launch.
5. pyatv/atvremote command-line tools from the VPS if pairing credentials exist or can be created.
6. Apple TV URL schemes/deep links via HA if supported.
7. Shortcuts/HomeKit/Companion route if available, as later fallback.

Proposed endpoints remain blocked until verified:

- `GET /api/appletv/apps/status`
- `POST /api/appletv/apps/launch`
- `POST /api/appletv/apps/quit`
- `POST /api/appletv/apps/refresh`

Build steps:

1. Inventory all HA Apple TV capabilities.
2. Test candidate app-launch methods one at a time with Aryeh approval.
3. Record before/after state for each.
4. Only mark an adapter verified if app_name/app_id changes as expected or physical/rendered evidence confirms launch.
5. Implement adapter only after verification.
6. Keep adapter behind readiness status.

Must not depend on:

- VPN
- search
- dashboard

Independent acceptance:

- Calling app-launch endpoint changes Apple TV app reliably, or reports blocked if no verified method exists.

### Module I — Watch Orchestrator

Purpose:

Compose selection → VPN switch → app refresh/launch.

Files:

- New: `gateway/watch_orchestrator.py`
- Modified: `gateway/platforms/api_server.py`

Build steps:

1. Implement dry-run first.
2. Validate selected option from intent cache.
3. Call VPN switch if requested and ready.
4. Call app-launch adapter only if verified.
5. Return stage-specific response.
6. Never collapse partial failures into a generic error.
7. Add tests for every partial failure combination.

Independent acceptance:

- Dry-run always works if selection exists.
- Live full run only attempts ready stages.

### Module J — Deep-Link Adapter

Purpose:

Open exact title inside provider app where technically possible.

Status:

- Not v1.
- Must not block v1.

Build steps later:

1. Query RapidAPI/direct links for selected title/provider/country.
2. Test provider-specific Apple TV URL schemes.
3. Create adapter registry.
4. Degrade to app launch if deep-link fails.

---

## 6. Exact Step-by-Step Execution Plan After Approval

### Phase 0A — App-control verification follow-up

Status now:

- First app launch path tested and failed functionally.

Next actions before app-control implementation:

1. Document `media_player.select_source` as failed for `Netflix`.
2. Inspect HA Apple TV services more deeply.
3. Test `media_player.play_media` only if we can identify a safe candidate URL/app URI.
4. Test pyatv/atvremote feasibility if available.
5. Stop and report app-control adapter verdict.

Approval required:

- Any further test that changes the visible Apple TV app or playback state.

### Phase 1 — Search payload refactor

1. Create shared payload builder module.
2. Move flatten/ranking logic into it.
3. Keep `/stream` output stable.
4. Add unit tests.
5. Run tests.

No device side effects.

### Phase 2 — Hermes API server enablement

1. Add proposed streaming routes behind API server.
2. Add capability metadata.
3. Configure API server.
4. Request approval to restart `hermes-gateway`.
5. Verify health/capabilities locally and from HA.

No device side effects.

### Phase 3 — Dashboard search-only UI

1. Back up custom Control Hub card.
2. Add search/results UI to Remote view only.
3. Wire to `/api/streaming/search`.
4. Show execution readiness as disabled if VPN/app not ready.
5. Bump resource version.
6. Browser verify `/control-hub/remote`.

No Apple TV/VPN side effects.

### Phase 4 — WhatsApp selection dry-run

1. Add `/watch` command.
2. Use shared intent cache.
3. Return dry-run/readiness for selected option.
4. Add tests.
5. Restart gateway after approval.

No Apple TV/VPN side effects unless explicitly enabled later.

### Phase 5 — VPN infrastructure

1. Resolve Docker permissions.
2. Prepare production compose directory.
3. Start Gluetun.
4. Start WireGuard server.
5. Generate peer config.
6. Manual Asus router VPN Fusion setup.
7. Verify Apple TV traffic path.

Side effects:

- Adds/runs VPN containers.
- Requires router manual setup.
- May affect Apple TV network after router profile enabled.

### Phase 6 — VPN API

1. Implement Gluetun status/switch client.
2. Implement VPN endpoints.
3. Test mocked responses.
4. Live test country switch after approval.

Side effects:

- Changes Proton/Gluetun country during live test.

### Phase 7 — App-control adapter

Only if a launch method is verified.

1. Implement status endpoint.
2. Implement launch endpoint.
3. Implement refresh endpoint if quit/launch verified.
4. Keep quit endpoint blocked unless proven safe.

Side effects:

- Launches/switches Apple TV apps.

### Phase 8 — Full watch orchestration

1. Implement `/api/watch/prepare` dry-run.
2. Add live execution flags.
3. Wire HA dashboard button to dry-run/ready flow.
4. Wire WhatsApp `/watch <number>` to same route.
5. Test staged failures.
6. Live end-to-end test after approval.

Side effects:

- Potential VPN switch and app launch if enabled.

### Phase 9 — Deep links

1. Research provider-specific Apple TV links.
2. Test individually.
3. Add adapter registry.
4. Degrade gracefully.

Not part of v1 approval unless Aryeh explicitly expands scope.

---

## 7. QA Matrix

### Search QA

- `/stream <known title>` returns five ranked results.
- `more` returns next five.
- `/api/streaming/search` returns same options as `/stream` source of truth.
- No secrets in response.
- Bad query returns clean error/empty state.
- Ambiguous title returns candidates.

### Dashboard QA

- `/control-hub/remote` renders.
- Search input is visible on mobile.
- Results fit without breaking remote layout.
- Loading, empty, error, blocked, ready, executing states all render.
- No console errors.
- No CORS/auth errors.
- No TMDb/RapidAPI/Doppler secrets visible in JS or network payload.
- Remote controls remain usable.

### WhatsApp QA

- `/stream title` still works.
- `more` still works.
- `/watch 1` resolves correct option.
- Stale option selection is rejected cleanly.
- Gateway busy bypass works.

### VPN QA

- Gluetun control API bound to localhost only.
- Public IP country matches requested country after switch.
- WireGuard peer active.
- Apple TV only routes through VPN.
- Other devices unaffected.
- Switch time measured.

### App-control QA

- Service call acceptance is not enough.
- Must verify app_name/app_id or physical/browser evidence changed.
- Test launch per provider.
- Test restore/fallback.
- Test unavailable/off state separately.

### Full-flow QA

- Dry-run shows exact intended stages.
- Search-only flow works with VPN down.
- VPN switch works with app launch blocked.
- Full run returns stage-specific output.
- Partial failure is visible and actionable.

---

## 8. Current Blockers

1. App launch through `media_player.select_source` is not verified.
   - Tested with Netflix.
   - HA accepted call but Apple TV did not switch.

2. Hermes API server is not currently listening on default port.
   - Must configure/enable before HA can call new endpoints.

3. Docker permission blocked container discovery/start for current user.
   - Need sudo/docker-group path before VPN containers can be installed.

4. Router setup is manual and not yet confirmed.
   - Asus VPN Fusion/WireGuard profile for Apple TV still needs validation/setup.

5. Gluetun exact API routes must be verified against pinned image.
   - Package route assumptions are not enough.

6. Dashboard UI is a custom card.
   - Need locate/edit deployed `/local/hermes-control-hub/midnight-control-hub-card.js` source path.

---

## 9. Approval Checklist

Before coding starts, Aryeh must approve:

1. This plan's architecture and endpoint set.
2. Search-first/dashboard-first implementation order.
3. Hermes API server enablement/restart.
4. Whether to continue app-control verification beyond the failed `select_source` test.
5. VPN container installation path and Docker permission approach.
6. Router manual setup timing.
7. Whether v1 excludes deep-linking until base flow works.

---

## 10. Immediate Recommendation

Do not start implementation yet.

The first important verification was completed and it changed the plan:

- We cannot assume Apple TV app launching works via `media_player.select_source`.
- App launch/quit/deep-linking must be isolated behind a blocked adapter until a real method is proven.

Recommended next approval decision:

Approve Phase 1 and Phase 2 only first:

1. Shared Hermes streaming payload builder.
2. `/api/streaming/search` endpoint.
3. Dashboard search/results UI inside Control Hub Remote.
4. WhatsApp `/watch` dry-run selection.

These pieces are valuable and decoupled even while VPN/app-control work continues separately.
