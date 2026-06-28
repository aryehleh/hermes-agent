# Apple TV Streaming Search + VPN Control Hub Master Plan

> **For Hermes:** This is a Phase 0 / Phase 1 master plan. Do not build from templates blindly. First complete the discovery gates, reconcile against the live environment, and get Aryeh's approval before any code/container/router/Home Assistant changes.

**/goal:** Search a movie/show from either WhatsApp `/stream` or the Home Assistant Control Hub Remote dashboard; select the exact title; show ranked provider+country options; click/select an option such as `Netflix — 🇺🇸 US`; trigger a decoupled VPN/app automation that routes Apple TV traffic through Proton VPN on the VPS, switches exit location, refreshes/quits/relaunches the relevant Apple TV app, and eventually deep-links to the selected title where the platform supports it.

**Success target:** From a cold request, Aryeh can get from title search → provider/country selection → Apple TV app reopened on the correct regional catalog in about 60 seconds, repeatably for Netflix / Max / Hulu / Prime / Disney+.

**Critical architecture principle:** Decouple everything. Search must work without VPN. WhatsApp must work without the Home Assistant dashboard. The dashboard must show search results even if VPN orchestration is not ready. VPN location switching must be callable independently. Apple TV app control must be independently testable. Deep-linking must be a later optional adapter, not a blocker for search or VPN switching.

---

## 0. Current Evidence and Source Map

This plan is source-backed by the following inspected artifacts and live checks.

### 0.1 Package supplied by Aryeh

Zip:
- `/home/dennis/.hermes/document_cache/doc_743c2a5df33a_appletv-vpn-package.zip`

Extracted inspection copy:
- `/tmp/appletv-vpn-package-inspect/vpn-package/`

Important source files:
- `/tmp/appletv-vpn-package-inspect/vpn-package/HERMES-BRIEF-PHASE0.md`
- `/tmp/appletv-vpn-package-inspect/vpn-package/README-HERMES.md`
- `/tmp/appletv-vpn-package-inspect/vpn-package/homeassistant/dashboard-vpn-card.yaml`
- `/tmp/appletv-vpn-package-inspect/vpn-package/homeassistant/configuration-snippet.yaml`
- `/tmp/appletv-vpn-package-inspect/vpn-package/hermes/hermes_endpoint.py`
- `/tmp/appletv-vpn-package-inspect/vpn-package/hermes/switch_location.py`
- `/tmp/appletv-vpn-package-inspect/vpn-package/hermes/status_addon.py`
- `/tmp/appletv-vpn-package-inspect/vpn-package/vps-gluetun/docker-compose.yml`
- `/tmp/appletv-vpn-package-inspect/vpn-package/vps-wireguard/docker-compose.yml`
- `/tmp/appletv-vpn-package-inspect/vpn-package/router/SETUP.md`

Package instructions that must govern execution:
- `README-HERMES.md` says to read `HERMES-BRIEF-PHASE0.md` first and not execute the guide directly.
- `HERMES-BRIEF-PHASE0.md` says the package is a proposed design, not an instruction to execute; Phase 0 must verify environment, reconcile design against reality, produce a tailored plan, and stop for approval.
- The package explicitly forbids repeating failed approaches: `hassio-expressvpn` privileged HA add-on and manual router OpenVPN over SSH.

### 0.2 Existing Hermes streaming search code

Inspected files:
- `tools/streaming_search_tool.py`
- `gateway/streaming_command.py`
- `tests/tools/test_streaming_search_tool.py`
- `tests/gateway/test_stream_command.py`

Existing behavior confirmed from code:
- `tools/streaming_search_tool.py` searches TMDb via `/search/multi`.
- When passed `tmdb_id` + `media_type`, it calls TMDb watch providers:
  - `/movie/{id}/watch/providers`
  - `/tv/{id}/watch/providers`
- It normalizes provider availability to Aryeh's subscribed/known services:
  Netflix, Prime Video, Hulu, Apple TV / Apple TV+, BBC iPlayer, Cellcom TV, Disney+, Max/HBO.
- It preserves country availability and access types internally.
- It resolves secrets from environment/Doppler at runtime and does not return secrets.
- `gateway/streaming_command.py` implements the WhatsApp `/stream` fast path and deterministic `more` pagination.
- `/stream` ranking is already geo-first, then platform.

### 0.3 Existing Hermes API server infrastructure

Inspected file:
- `gateway/platforms/api_server.py`

Current facts:
- The adapter supports an aiohttp API server.
- It has route registration in `connect()` for:
  - `/health`
  - `/health/detailed`
  - `/v1/health`
  - `/v1/models`
  - `/v1/capabilities`
  - `/v1/chat/completions`
  - `/v1/responses`
  - `/api/jobs`
  - `/v1/runs`
- Live check on this VPS: `curl http://127.0.0.1:8642/health` failed; API server is not currently listening on default port 8642.
- `~/.hermes/config.yaml` currently showed no configured `platforms.api_server` block.
- Therefore any new HTTP endpoints for Home Assistant require enabling/configuring/restarting the Hermes gateway API server, with Aryeh approval for restart.

### 0.4 VPS live discovery performed so far

Commands run were read-only except harmless `curl` health checks. No containers or services were started.

Measured environment:
- Host: `Linux hermes 6.8.0-117-generic x86_64`
- OS: `Ubuntu 24.04.4 LTS (Noble)`
- RAM: 3.7 GiB total, 2.4 GiB available, 2.0 GiB swap with 1.6 GiB free
- Disk `/`: 38G total, 21G available, 42% used
- Docker installed: Docker `29.1.3`, Compose `2.40.3`
- `/dev/net/tun` exists and is world-readable/writable as a char device
- `lsmod | grep wireguard` returned no loaded module output; this does not prove unavailable, only not loaded/visible in this check
- `docker ps` failed for current user due Docker socket permission denied
- Port check:
  - `8000` appeared free
  - `51820/udp` appeared free
  - `8750` appeared free
  - `8642` was not listening
  - `80`, `443`, `22`, `5678`, `3000`, and some localhost/Tailscale addresses are in use

Unconfirmed due permissions/approval:
- Running Docker containers as the current user.
- Existing containers/processes behind Docker.
- Hetzner firewall access for UDP 51820.
- Whether `modprobe wireguard` succeeds.

### 0.5 Home Assistant live discovery, read-only

Discovery completed read-only using HA REST/WebSocket/API reads. No services were called, no device state was changed, no dashboard was saved, and HA was not restarted/reloaded.

Stores checked:
- `/api/`
- `/api/config`
- `/api/states`
- `/api/services`
- WebSocket entity registry
- WebSocket device registry
- WebSocket area registry
- Lovelace dashboards list
- Lovelace resources
- Control Hub Lovelace config
- Loaded Control Hub custom-card JS resource

Connectivity:
- HA reachable at configured internal URL: `http://100.76.3.28:8123`
- `/api/` returned `API running.`
- HA version: `2026.6.1`
- HA state: `RUNNING`
- Timezone: `Asia/Jerusalem`
- Country: `IL`
- Config source: `storage`
- Relevant components loaded include `apple_tv`, `apple_tv.media_player`, `apple_tv.remote`, `apple_tv.binary_sensor`, `lovelace`, `rest_command`, `script`, `automation`, `input_text`, `input_select`, `input_boolean`, `media_player`, `remote`, `hassio`, `hacs`, `shell_command`, and `python_script`.

Apple TV live inventory:
- Device registry: `Apple TV Box / Living Room`
  - Manufacturer: Apple
  - Model: Apple TV 4K gen 3
  - Area: `living_room`
  - Software version: `26.5`
- Entities:
  - `media_player.apple_tv_box`
  - `remote.apple_tv_box`
  - `binary_sensor.living_room_apple_tv_box_keyboard_focus`
- `media_player.apple_tv_box` live state during discovery:
  - state: `playing`
  - app_id: `uk.co.bbc.iplayer`
  - app_name: `BBC iPlayer`
  - media_title: `Bluey`
  - media_content_type: `video`
  - `source_list`: not present in current state attributes
  - `source`: not present in current state attributes
- `remote.apple_tv_box` state: `on`
- `binary_sensor.living_room_apple_tv_box_keyboard_focus` state: `off`
- Apple TV-relevant services available:
  - `media_player.play_media`
  - `media_player.select_source`
  - transport and volume services
  - `media_player.turn_on` / `media_player.turn_off`
  - `media_player.search_media`
  - `remote.send_command`
  - `remote.turn_on` / `remote.turn_off`
  - Apple TV keyboard services only under `apple_tv.*`

Control Hub dashboard live inventory:
- Dashboard list includes storage dashboard:
  - id: `control_hub`
  - title: `Control Hub`
  - url_path: `control-hub`
  - icon: `mdi:home-variant`
  - mode: `storage`
  - shown in sidebar: true
- Control Hub config has 4 views:
  1. `Home`, path `home`, panel true, theme `midnight`, card `custom:midnight-control-hub-card`, `view: home`
  2. `Lights`, path `lights`, panel true, theme `midnight`, card `custom:midnight-control-hub-card`, `view: lights`
  3. `Map`, path `map`, panel true, theme `midnight`, card `custom:midnight-control-hub-card`, `view: map`
  4. `Remote`, path `remote`, panel true, theme `midnight`, card `custom:midnight-control-hub-card`, `view: remote`
- Therefore `/control-hub/remote` is a real intended Lovelace route.
- The Remote view is not ordinary Lovelace cards; it delegates to the custom frontend module `midnight-control-hub-card.js`. The streaming search UI should probably be added to this custom card/module, not as a generic dashboard card, unless later design discovery says otherwise.

Lovelace resources live inventory:
- `/hacsfiles/universal-remote-card/universal-remote-card.min.js?...` type `module`
- `/hacsfiles/custom-brand-icons/custom-brand-icons.js?...` type `module`
- `/hacsfiles/lovelace-mushroom/mushroom.js?...` type `module`
- `/hacsfiles/Bubble-Card/bubble-card.js?...` type `module`
- `/hacsfiles/lovelace-card-mod/card-mod.js?...` type `module`
- `/local/hermes-control-hub/midnight-control-hub-card.js?v=apple-remote-overflow-fix-20260610132521` type `module`

Existing HA streaming/search/VPN artifacts:
- Loaded/available:
  - `script.tmdb_search` exists and is off
  - `rest_command.tmdb_search` exists
  - `sensor.tmdb_search_result` state was `No results found`
  - `input_text.tmdb_api_key` exists; state masked; mode password
  - `input_text.streaming_api_key` exists; state masked; mode password
  - `script.apple_tv_power_or_wake` exists and is off
  - automations: `automation.simple_tmdb_search`, `automation.trigger_tmdb_search`, `automation.clear_search_results`, `automation.update_streaming_options`, `automation.reload_apple_tv_config_if_unavailable`
- Present but unavailable/orphaned-looking:
  - `input_select.chosen_stream`
  - `input_select.vpn_country`
  - `input_text.search_query`
  - `input_text.vpn_active_country`
  - `input_text.search_result`
  - `sensor.search_results`
  - `input_boolean.apple_tv_control_pad`
  - app scripts such as `script.apple_tv_netflix`, `script.apple_tv_prime_video`, `script.apple_tv_max`, `script.apple_tv_bbc_iplayer`, `script.apple_tv_hulu`, `script.apple_tv_expressvpn`, `script.apple_tv_wake`, `script.apple_tv_sleep`, `script.apple_tv_netflix_deep_link`, `script.apple_tv_reconnect`
- No active VPN rest_command was found.
- Tailscale add-on/device exists, but that is not an Apple TV VPN country selector.

Custom Control Hub JS live check:
- `/local/hermes-control-hub/midnight-control-hub-card.js` loaded successfully; size about 27,926 bytes.
- It references:
  - `media_player.apple_tv_box`
  - `remote.apple_tv_box`
  - `script.apple_tv_power_or_wake`
- It contains Remote/source-list logic, but current Apple TV state did not expose `source_list`.
- It did not contain current VPN/search/TMDb integration references:
  - `vpn`: 0 matches
  - `search`: 0 matches
  - `tmdb`: 0 matches
  - `apple_tv_expressvpn`: 0 matches

Home Assistant blockers and implications:
- Current Apple TV entity does not expose `source_list`, so app launch cannot be designed by assuming `media_player.select_source` source names. We must discover/test supported app-launch methods separately and with approval.
- Several previous streaming/VPN helpers/scripts exist only as unavailable entities; treat them as stale artifacts unless later YAML/config inspection proves otherwise.
- The current live Control Hub Remote is a custom JS card; adding the streaming search/dashboard UI cleanly likely means modifying `/local/hermes-control-hub/midnight-control-hub-card.js` and bumping the Lovelace resource cache version, then browser-rendering `/control-hub/remote`.
- Home Assistant still contains API-key helpers (`input_text.tmdb_api_key`, `input_text.streaming_api_key`), but the target architecture should migrate provider lookup/secrets to Hermes and leave HA as UI/control only.

### 0.6 Secret-access note

Doppler secret lookup was attempted via a shell command and was blocked by the safety layer. Do not retry that exact command. For Phase 0, use already configured safe channels or ask Aryeh for explicit approval if a secret inventory check is required. Do not print secrets.

---

## 1. Product Flow, Broken into Decoupled Modules

The system must be split into modules with clear contracts so partial success is useful.

### Module A — Title Search and Availability Lookup

Purpose:
- Convert a user query into title candidates and provider+country availability.

Inputs:
- `query`: string, e.g. `mr inbetween`
- optional `selected_tmdb_id`, `media_type`
- optional pagination `start`, `limit`

Outputs:
- Title candidates OR selected title metadata.
- Ranked provider+country options.

Existing implementation to reuse:
- `tools/streaming_search_tool.py`
- `gateway/streaming_command.py`

Must remain independent of:
- Home Assistant dashboard.
- VPN state.
- Gluetun.
- Apple TV power/app control.

Acceptance if only Module A works:
- WhatsApp `/stream` returns ranked options.
- HA dashboard search returns ranked options.
- No VPN/app action required.

### Module B — Selection Contract / Intent Record

Purpose:
- Standardize what it means to click `Netflix US` or a WhatsApp interactive option.

Canonical object:
```json
{
  "intent_id": "uuid-or-cache-key",
  "query": "mr inbetween",
  "title": {
    "tmdb_id": 81358,
    "media_type": "tv",
    "name": "Mr Inbetween",
    "year": "2018"
  },
  "selection": {
    "provider": "Netflix",
    "provider_key": "netflix",
    "provider_ids": [8],
    "country_code": "US",
    "country_name": "United States",
    "country_proton": "United States",
    "flag": "🇺🇸",
    "access": ["flatrate"]
  },
  "execution": {
    "action": "prepare_watch",
    "deeplink": null,
    "force_quit": false
  }
}
```

Rules:
- This object is passed from UI/WhatsApp to the orchestration endpoint.
- It is stored/cached so a later click can be verified against a recent search result.
- It must not contain secrets.
- It must include enough metadata for future deep linking without coupling search to VPN.

### Module C — VPN Routing Infrastructure

Purpose:
- Make the Apple TV's internet path capable of exiting via Proton country selected by Hermes.

Package-proposed design:
- Apple TV traffic permanently routes from router → WireGuard tunnel → VPS WireGuard server → Gluetun → Proton VPN → internet.
- Router stays static and does not know about countries.
- Gluetun changes country dynamically via local control API.

Design decision to verify:
- Permanent Apple-TV-only VPS route is probably correct and matches package. It avoids having to toggle router routing for every watch action.
- The downside is Apple TV always depends on the VPS/Gluetun path for internet. Mitigation: manual router VPN Fusion disable or an eventual HA/Hermes `bypass` action if supported by router API/manual instructions.

Must remain independent of:
- Search UI.
- Dashboard rendering.
- WhatsApp interactive format.
- Apple TV app relaunch. A VPN switch should be callable and testable by itself.

### Module D — VPN Country Switch Orchestrator

Purpose:
- Given `country_proton`, switch Gluetun to that country and report status.

Inputs:
```json
{"country_proton": "United States", "request_id": "..."}
```

Outputs:
```json
{
  "ok": true,
  "country": "United States",
  "ip": "...",
  "region": "...",
  "elapsed_seconds": 23
}
```

Package template:
- `hermes/switch_location.py`
  - `set_country(country)` uses Gluetun control API
  - `wait_connected(country)` polls `/v1/vpn/status` and `/v1/publicip/ip`

Important caveat from package:
- Gluetun control API paths can shift between versions; Phase 0 must verify the exact control API against the running/pinned Gluetun image before implementing.
- Do not expose Gluetun control API publicly; bind to localhost only.

Must remain independent of:
- Apple TV app relaunch.
- Deep links.
- Dashboard.

### Module E — Apple TV App Refresh / Launch Adapter

Purpose:
- After VPN country is confirmed, refresh the streaming app so it reads the new catalog.

Inputs:
```json
{
  "provider_key": "netflix",
  "title": {...},
  "force_quit": false,
  "deeplink": null
}
```

Outputs:
```json
{"ok": true, "app": "netflix", "method": "select_source", "source": "Netflix"}
```

Package template:
- `switch_location.py` maps provider keys to Apple TV source names via `APP_SOURCES`.
- It calls HA `media_player.select_source` on the Apple TV entity.
- Optional force-quit uses `remote.send_command` sequences.

Must verify live before coding:
- Real `media_player.apple_tv_box` source_list.
- Whether source names are exactly `Netflix`, `Max`, `Hulu`, `Prime Video`, `Disney+`, `TV`, etc.
- Whether Apple TV integration exposes `select_source` when off/unavailable.
- Whether force-quit command sequence is reliable and safe.

Deep-linking reality check:
- Deep links into tvOS streaming apps from Home Assistant are uncertain and app-specific.
- First reliable version should perform app relaunch/source selection after VPN switch.
- Deep-linking should be a separate provider adapter layer, e.g. `deeplink_url` or `remote.open_url` if verified; do not block search/VPN on it.

### Module F — Watch Orchestrator

Purpose:
- Combine selection → VPN switch → app refresh into one user action.

Endpoint concept:
- `POST /api/watch/prepare`

Input:
```json
{
  "intent_id": "...",
  "selection": {...},
  "force_quit": false,
  "launch_app": true,
  "dry_run": false
}
```

Output:
```json
{
  "ok": true,
  "stage_results": {
    "validated_selection": true,
    "vpn_switch": {...},
    "app_refresh": {...},
    "deeplink": {"attempted": false, "reason": "not implemented"}
  }
}
```

Rules:
- Must be idempotent as far as possible.
- Must return stage-specific errors so partial failures are understandable.
- Must never hide a VPN success behind an app relaunch failure.
- Must support `dry_run: true` for QA without changing VPN/app state.

### Module G — WhatsApp Fast Path UI

Purpose:
- Let Aryeh search and select through WhatsApp without entering a full agent loop.

Existing:
- `/stream <title>` returns top 5 options and supports plain `more`.

Needed extension:
- When WhatsApp adapter supports interactive replies/buttons/lists, return clickable provider+country options.
- If interactive WhatsApp is not ready, support deterministic selection by number:
  - `/stream mr inbetween`
  - returns numbered options
  - `1` or `/watch 1` triggers Module F
- This must be deterministic and state-backed like current `more` pagination.

Must remain independent of:
- HA dashboard.

### Module H — Home Assistant Control Hub UI

Purpose:
- Native-feeling dashboard search and result selection inside existing Remote/Apple TV view.

Requirements:
- Integrated search bar within Remote, not a separate generic page unless used as an optional Watch subview.
- Show title candidates if ambiguous.
- Show provider+country results after title selection.
- Allow selecting provider+country.
- Trigger Module F only when VPN/app execution is ready; until then show a disabled or clearly staged action state.
- If VPN setup is not ready, dashboard must still search and show results.

Must remain independent of:
- Gluetun being installed.
- Router manual setup being completed.
- Apple TV app launch being reliable.

---

## 2. Final Architecture Recommendation

### 2.1 Use existing Hermes gateway API server, not the package's standalone mini-server, unless discovery blocks it

Package proposes:
- `hermes_endpoint.py` with `/watch`, `/watch/select`, `/status` on port 8750.

Existing Hermes already has:
- Gateway API server infrastructure in `gateway/platforms/api_server.py`.
- Tool registration and streaming search logic.
- Existing gateway routes and auth pattern.

Recommendation:
- Add deterministic routes to the existing Hermes API server rather than running another HTTP server.

Proposed routes:
- `GET /api/streaming/status`
- `POST /api/streaming/search`
- `POST /api/streaming/select`
- `POST /api/vpn/switch`
- `GET /api/vpn/status`
- `POST /api/appletv/launch`
- `POST /api/watch/prepare`

Why:
- One auth/config surface.
- One process to monitor/restart.
- Existing Hermes skills/tools/tests apply.
- Avoids duplicating `/stream` logic.
- Avoids another token scheme unless the existing API auth is unsuitable.

Fallback:
- If enabling API server is blocked or too disruptive, adapt package `hermes_endpoint.py` as a temporary isolated service, but explicitly mark it as a bridge to be merged later.

### 2.2 Keep search, selection, VPN, app launch as separate API contracts

Do not make `/api/streaming/search` depend on VPN.
Do not make `/api/vpn/switch` depend on TMDb.
Do not make `/api/appletv/launch` depend on VPN.
Only `/api/watch/prepare` composes them.

This gives us these independent test paths:
- Search works: `/api/streaming/search`
- Status works: `/api/vpn/status`
- VPN switches: `/api/vpn/switch`
- Apple TV launches app: `/api/appletv/launch`
- Full flow works: `/api/watch/prepare`

### 2.3 Permanent Apple-TV-only route through VPS is the default design, pending router validation

Package says router should hold one static WireGuard tunnel assigned only to Apple TV. Gluetun does dynamic country switching. This matches Aryeh's expectation and is probably the correct architecture.

Design implications:
- Router config is a manual one-time step unless programmatic access exists.
- Apple TV traffic is always through VPS/Gluetun when profile is enabled.
- Country changes are fast because router path stays stable; only Gluetun reconnects.
- Other devices remain normal.

Must verify:
- Asus RT-AX59U firmware supports WireGuard VPN Fusion.
- Apple TV can be assigned only to this VPN profile.
- Hetzner UDP 51820 firewall can be opened.
- VPS CPU/RAM/network can support 4K streaming without impacting Hermes/n8n.

---

## 3. Phase 0 Discovery Checklist — Do Before Building

### 3.1 VPS / Docker / network discovery

Read-only checks still needed:
1. Determine Docker access path:
   - Current user got Docker socket permission denied.
   - Need either sudo approval or user added to docker group.
2. List existing containers and images:
   - `docker ps`
   - `docker network ls`
   - `docker volume ls`
3. Confirm no collisions:
   - container names `gluetun`, `wg-server`
   - network `vpnnet`
   - ports `8000`, `51820/udp`, chosen Hermes API port
4. Confirm WireGuard module capability:
   - `sudo modprobe wireguard` or equivalent approval if required.
5. Confirm outbound UDP and inbound firewall ability:
   - Hetzner Cloud firewall must allow UDP 51820.
6. Decide image tags:
   - Pin Gluetun image; do not use `latest` for production once API paths are verified.
   - Pin linuxserver/wireguard image or digest.

Output required:
- VPS capability verdict: GO / BLOCKED / NO-GO.
- Resource verdict with measured numbers.
- Port collision table.

### 3.2 Hermes discovery

Required checks:
1. Confirm current gateway service status:
   - `hermes gateway status` or service manager equivalent.
2. Confirm whether API server platform is configured/enabled.
3. Confirm auth mechanism for API server.
4. Decide API base URL for Home Assistant:
   - likely `http://<vps-private-or-tailscale-ip>:8642`
   - or existing reverse proxy route if present.
5. Confirm current `/stream` tests pass before modifications.
6. Inventory existing streaming-related code to avoid duplication:
   - `tools/streaming_search_tool.py`
   - `gateway/streaming_command.py`
   - tests.

Output required:
- Existing endpoint list.
- New endpoint plan.
- Auth plan.
- Restart requirements.

### 3.3 Home Assistant discovery

Required read-only checks:
1. Confirm HA URL/token access without printing secrets.
2. Query `/api/config` for HA version.
3. Query `/api/states` for relevant entities:
   - media players
   - remotes
   - existing VPN helpers/rest commands/sensors
4. Query WebSocket registries:
   - entity registry
   - device registry
   - area registry
5. Query Lovelace:
   - dashboards list
   - `control_hub` config
   - resources list
6. Confirm current Remote view route and card structure.
7. Confirm design resources actually load:
   - Mushroom
   - card-mod
   - Universal Remote Card
   - custom-brand-icons
   - any existing Control Hub custom JS/CSS
8. Check Apple TV source list exactly:
   - `media_player.apple_tv_box.attributes.source_list`
9. Search existing automations/scripts/rest_commands/helpers:
   - any `watch_select`
   - any `watch_search`
   - any `vpn_country`
   - any `apple_tv_vpn_exit`

Output required:
- Real entity IDs.
- Real app source names.
- Dashboard insertion point.
- Existing HA VPN/search artifacts to reuse/adapt/delete only with approval.

### 3.4 Router discovery

Likely manual user validation unless router API access exists.

Need confirm:
1. Asus RT-AX59U firmware version.
2. WireGuard VPN Fusion support.
3. Apple TV has DHCP reservation or can be assigned stably.
4. User can upload `peer_appletv.conf` manually.
5. No expectation that Hermes scripts router country changes.

Output required:
- Manual steps clearly marked.
- Do not block search/dashboard work on router setup.

### 3.5 Provider/deep-link discovery

Need separate research/verification:
1. TMDb provider IDs for Aryeh's providers.
2. Whether RapidAPI Streaming Availability can provide direct links for selected provider/country/title.
3. Whether Apple TV/Home Assistant can open a URL/deep link reliably.
4. Which providers support Apple TV deep links and what formats.

Plan decision:
- Version 1: app relaunch/source selection only.
- Version 2: provider-specific deep-link adapters where verified.

---

## 4. API Contracts to Build

### 4.1 `POST /api/streaming/search`

Purpose:
- Search title and return ranked provider+country options.

Request:
```json
{
  "query": "mr inbetween",
  "tmdb_id": null,
  "media_type": null,
  "start": 0,
  "limit": 5
}
```

Response:
```json
{
  "success": true,
  "source": "tmdb_watch_providers",
  "query": "mr inbetween",
  "title_candidates": [
    {"tmdb_id": 81358, "media_type": "tv", "name": "Mr Inbetween", "year": "2018"}
  ],
  "selected_title": {"tmdb_id": 81358, "media_type": "tv", "name": "Mr Inbetween", "year": "2018"},
  "page": {"start": 0, "limit": 5, "next_start": 5, "has_more": true},
  "options": [
    {
      "option_id": "stable-id",
      "provider": "Netflix",
      "provider_key": "netflix",
      "provider_ids": [8],
      "country_code": "US",
      "country_name": "United States",
      "country_proton": "United States",
      "flag": "🇺🇸",
      "access": ["flatrate"],
      "rank": 1,
      "executable": false,
      "execution_blockers": ["vpn_not_configured"]
    }
  ]
}
```

Notes:
- `executable` is false until VPN/app orchestrator passes readiness checks.
- HA dashboard can still show non-executable results.
- WhatsApp can still list results even if execution blocked.

### 4.2 `GET /api/vpn/status`

Purpose:
- Return current VPN/Gluetun readiness/status.

Response examples:
```json
{"configured": false, "ready": false, "reason": "gluetun_not_running"}
```

```json
{"configured": true, "ready": true, "country": "United States", "ip": "...", "region": "..."}
```

### 4.3 `POST /api/vpn/switch`

Purpose:
- Switch Gluetun country only.

Request:
```json
{"country_proton": "United States", "timeout_seconds": 60, "dry_run": false}
```

Response:
```json
{"ok": true, "country": "United States", "ip": "...", "elapsed_seconds": 21}
```

Failure response must identify stage:
```json
{"ok": false, "stage": "gluetun_set_country", "error": "..."}
```

### 4.4 `POST /api/appletv/launch`

Purpose:
- Launch/relaunch app only.

Request:
```json
{"provider_key": "netflix", "force_quit": false, "dry_run": false}
```

Response:
```json
{"ok": true, "entity_id": "media_player.apple_tv_box", "source": "Netflix", "method": "media_player.select_source"}
```

### 4.5 `POST /api/watch/prepare`

Purpose:
- Full selected-option execution: validate selection → switch VPN → launch/relaunch app → optional deep link.

Request:
```json
{
  "option_id": "...",
  "intent_id": "...",
  "force_quit": false,
  "launch_app": true,
  "attempt_deeplink": false,
  "dry_run": false
}
```

Response:
```json
{
  "ok": true,
  "stage_results": {
    "selection": {"ok": true},
    "vpn": {"ok": true, "country": "United States"},
    "app_launch": {"ok": true, "source": "Netflix"},
    "deeplink": {"attempted": false}
  }
}
```

### 4.6 WhatsApp command extension

Current:
- `/stream <title>`
- `more`

Proposed minimal deterministic selection:
- `/stream <title>` returns numbered options and caches `option_id`s.
- `/watch 1` or `1` after a stream result triggers `/api/watch/prepare` equivalent.

Interactive clickable version:
- Only after adapter support is confirmed.
- Buttons/list rows must pass `option_id`, not raw title/provider/country strings.

---

## 5. Home Assistant Dashboard Design Plan

### 5.1 Control Hub placement

Target:
- Existing `/control-hub/remote` view.

Placement:
- Integrated into Apple TV remote surface, near app/source controls.
- Not a raw diagnostic page.
- Search results should not push core remote controls into unusable positions on mobile.

Sections:
1. Search input card: `Find where to watch`
2. Title candidates if needed.
3. Provider+country result list.
4. Execution status panel: VPN/app readiness, current exit country.
5. Optional manual VPN/app controls from package, tucked behind progressive disclosure.

### 5.2 Dashboard states

Required UI states:
- Idle: search input empty.
- Searching: spinner/progress.
- Title ambiguous: show candidates.
- Results available: show options.
- Results but execution unavailable: show options with disabled `Watch` action and clear small status reason.
- VPN ready: `Watch` action enabled.
- Executing: stage progress: switching VPN → refreshing app → done.
- Error: stage-specific error.

### 5.3 Results display

Default row format:
- `Netflix — 🇺🇸 United States`

Optional metadata in small text only when helpful:
- `included` hidden by default unless Aryeh asks for access type.
- VPN readiness badge can appear separately, not per row.

### 5.4 Design resources required

Before building UI, verify live:
- Current Control Hub theme/card system.
- Whether the Remote view is storage-mode Lovelace or custom `/config/www` UI.
- Mushroom/card-mod availability.
- Universal Remote Card availability.
- Whether existing custom CSS/assets exist.

Decision:
- If existing Control Hub already has a custom card/framework, extend that.
- If it is Lovelace-only, use the least invasive card that can render a proper search UI.
- Do not create a generic Mushroom dump if the existing Control Hub has a polished design language.

### 5.5 Secure HA-to-Hermes connection

Preferred:
- HA backend/server-side call to Hermes API.
- Dashboard calls HA service/script, not Hermes directly from browser.

Fallback:
- Custom card direct call to Hermes API only if HA backend proxy is impractical.
- If fallback used, CORS must be restricted and no TMDb/RapidAPI/Doppler secrets are exposed.
- Hermes API token in browser is still not ideal; mark as temporary and scope it narrowly if possible.

---

## 6. Implementation Phases

### Phase 0 — Discovery and Tailored Plan Approval

Do now, no side effects.

Tasks:
1. Complete VPS/Docker/network discovery.
2. Complete Hermes API/gateway discovery.
3. Complete HA dashboard/entity/resource discovery.
4. Complete router manual prerequisites discovery.
5. Complete app source/deep-link feasibility discovery.
6. Produce reconciliation table:
   - Gluetun: REUSE / ADAPT / BUILD / BLOCKED
   - WireGuard server: REUSE / ADAPT / BUILD / BLOCKED
   - Router setup: MANUAL / BLOCKED
   - Hermes search endpoint: REUSE/ADAPT
   - Hermes VPN endpoint: BUILD/ADAPT
   - HA dashboard search UI: ADAPT existing Control Hub
   - WhatsApp selection: ADAPT existing `/stream`
7. Stop for approval.

Deliverable:
- Phase 0 discovery report with source map and blockers.

### Phase 1 — Search API Extraction and Stabilization

Goal:
- Make search results available to both WhatsApp and HA through one deterministic backend contract.

Tasks:
1. Refactor `gateway/streaming_command.py` to expose reusable payload builder.
2. Add tests for payload builder.
3. Add `POST /api/streaming/search` to Hermes API server.
4. Add tests for auth, bad input, success, error.
5. Add capabilities entry.
6. Keep `/stream` behavior unchanged.

Verification:
- `pytest tests/gateway/test_stream_command.py tests/tools/test_streaming_search_tool.py tests/gateway/test_streaming_api_endpoint.py -q`
- Manual curl to endpoint after gateway restart.

Independent value:
- HA dashboard and WhatsApp can show results even before VPN exists.

### Phase 2 — Dashboard Search UI Only

Goal:
- Search and results inside Control Hub Remote, no VPN/app action dependency.

Tasks:
1. Back up current dashboard config.
2. Add/extend search UI in Remote view.
3. Wire to search endpoint or HA backend proxy.
4. Render result rows.
5. Show execution readiness state as disabled if VPN not ready.
6. Browser-render verify mobile.

Verification:
- Search from HA dashboard returns results.
- No secrets in browser traffic.
- No console errors.
- Remote controls still usable.

Independent value:
- Dashboard feature works even if VPN setup later blocks.

### Phase 3 — VPN Infrastructure Build

Only after approval.

Goal:
- Apple TV traffic can route through VPS/Gluetun/Proton.

Tasks:
1. Resolve Docker permission path.
2. Create production directories, not under `/tmp`.
3. Adapt `vps-gluetun/docker-compose.yml`:
   - pin image tag
   - bind control API to `127.0.0.1:8000`
   - use Proton WireGuard secret from secure env/Doppler/.env
   - set `FIREWALL_OUTBOUND_SUBNETS`
4. Start Gluetun.
5. Verify control API exact paths.
6. Adapt `vps-wireguard/docker-compose.yml`:
   - pin image tag
   - ensure `vpnnet` external network
   - publish UDP 51820
7. Generate `peer_appletv.conf`.
8. Set WireGuard container default route via Gluetun and persist it.
9. Provide manual router setup instructions to Aryeh.
10. Verify Apple TV-only route manually.

Verification:
- Gluetun public IP country reported.
- WireGuard peer config generated.
- Router manual setup confirmed by user.
- Apple TV IP check shows Proton country.
- Other devices unaffected.

Independent value:
- VPN switching can work without dashboard action wiring.

### Phase 4 — VPN API Orchestration

Goal:
- Hermes can switch countries and report status.

Tasks:
1. Implement Gluetun client module in Hermes, not standalone script unless necessary.
2. Add `GET /api/vpn/status`.
3. Add `POST /api/vpn/switch`.
4. Add dry-run mode.
5. Add tests with mocked Gluetun responses.
6. Add live smoke test after Gluetun is installed.

Verification:
- Country switch changes Gluetun public IP country.
- Stage-specific errors are clear.
- Gluetun API never exposed publicly.

Independent value:
- WhatsApp/HA can later call VPN switch, but search remains independent.

### Phase 5 — Apple TV App Launch Adapter

Goal:
- Hermes can relaunch the selected streaming app via HA.

Tasks:
1. Query Apple TV source list.
2. Build real `APP_SOURCES` map from live data.
3. Implement `POST /api/appletv/launch`.
4. Implement dry-run mode.
5. Test `select_source` only with Aryeh approval because it changes TV state.
6. Optionally test force-quit per app only after explicit approval.

Verification:
- HA service call accepted.
- App opens/reopens on Apple TV.
- State/logbook confirms service call.

Independent value:
- App control works separately from VPN switching.

### Phase 6 — Full Watch Orchestrator

Goal:
- One click from provider+country option prepares Apple TV to watch.

Tasks:
1. Implement `POST /api/watch/prepare` composition.
2. Validate `option_id` against recent cached search result.
3. Switch VPN.
4. Relaunch app.
5. Return stage-specific status.
6. Add tests for partial failures.
7. Add dry-run.

Verification:
- Dry-run shows intended stages without side effects.
- Live test only after Aryeh approval.

### Phase 7 — WhatsApp Selection UX

Goal:
- Select provider+country from WhatsApp fast path.

Tasks:
1. Extend `/stream` state to store option IDs and selected title.
2. Add `/watch <number>` deterministic command or numeric reply handling.
3. If WhatsApp interactive lists/buttons supported, add clickable rows.
4. Run tests for pagination + selection + stale state.

Verification:
- `/stream title` works unchanged.
- `more` still works.
- `/watch 1` triggers dry-run or live flow depending readiness/approval.

### Phase 8 — Deep-Link Adapters

Goal:
- Open actual title if provider/Apple TV supports it.

Tasks:
1. Research provider-specific Apple TV deep links.
2. Use RapidAPI deeplink where it returns usable links.
3. Test per provider separately.
4. Add adapter registry:
   - netflix
   - max
   - hulu
   - prime
   - disney
   - apple tv
5. Degrade gracefully to app relaunch when deep link fails.

Important:
- Do not block base product on deep links.

---

## 7. QA and Verification Matrix

### 7.1 Unit tests

Hermes:
- streaming payload builder
- endpoint auth
- endpoint validation
- option ID generation/cache
- Gluetun client with mocked responses
- Apple TV launcher with mocked HA API
- watch orchestrator partial failures
- WhatsApp `/stream` regression
- WhatsApp selection stale state

### 7.2 Integration tests

Without side effects:
- `/api/streaming/search` live TMDb call if credentials available.
- `/api/vpn/status` when Gluetun absent returns clean not-ready.
- `/api/watch/prepare` dry-run returns planned stages.

With approval:
- Gluetun country switch.
- Apple TV app launch.
- End-to-end watch prepare.

### 7.3 Home Assistant render QA

Required browser checks:
- `/control-hub/home`
- `/control-hub/remote`
- mobile viewport
- console errors
- network requests contain no TMDb/RapidAPI/Doppler secrets
- search bar visible
- results legible
- result click behavior clear
- remote controls not broken
- no overlapping nav/footer
- no clipped labels
- no raw diagnostics on primary view

### 7.4 Network/VPN QA

- Gluetun public IP country matches requested country.
- Router sends only Apple TV through WireGuard.
- Other devices remain normal.
- Apple TV streaming app catalog changes after relaunch.
- Measure time from selection to ready.
- Test at least one title per provider/country before trusting automation.

---

## 8. Failure Modes and Decoupled Degradation

### Search works, VPN not ready
- HA/WhatsApp show results.
- `Watch` button disabled or says `VPN setup not ready`.
- User still gains availability information.

### VPN works, dashboard not ready
- WhatsApp `/watch` or curl/API can trigger VPN switch.
- Dashboard can be finished later.

### VPN switch works, Apple TV relaunch fails
- Report VPN success and app failure separately.
- User can manually open app.

### Apple TV app relaunch works, deep link fails
- Fall back to opening the app.
- Do not mark full flow failed if deep-link is optional.

### Router manual step incomplete
- Search and dashboard still work.
- VPN switch can be tested at Gluetun layer, but Apple TV traffic won't use it until router profile assigned.

### Gluetun unavailable
- `/api/vpn/status` returns not ready.
- `/api/watch/prepare` blocks before attempting app relaunch unless user explicitly requests app-only.

---

## 9. Secrets and Config Map

Secrets must never appear in frontend JS or browser network payloads.

Expected secrets:
- TMDb credential: currently used by Hermes `streaming_search_tool.py` via env/Doppler.
- RapidAPI key: optional deeplink lookup via Hermes.
- Proton WireGuard private key: Gluetun `.env` or secure env on VPS; not in HA.
- Hermes API key/token: used by HA backend/proxy or protected UI route.
- HA long-lived token: read by Hermes for Apple TV control; stored securely in Hermes env/Doppler, not in browser.
- VPS public IP: config, not secret.

Secret storage decision pending Phase 0:
- Prefer Doppler/Hermes environment for Hermes-side secrets.
- Gluetun may require `.env`; protect file permissions.
- HA should only store a Hermes API credential if using HA backend proxy.

---

## 10. Rollback Strategy

### Dashboard rollback
- Restore backed-up Lovelace dashboard config.
- Remove added resource if any.
- No device state change needed.

### Hermes endpoint rollback
- Revert code commit or disable route.
- Restart gateway after approval.

### VPN container rollback
- Stop Gluetun and WireGuard containers.
- Disable router VPN Fusion profile manually.
- Leave search/dashboard unaffected.

### Apple TV app control rollback
- Disable `/api/appletv/launch` and `/api/watch/prepare` execution path.
- Keep status/search endpoints live.

---

## 11. Approval Gates

Before any build:
- Aryeh approves Phase 0 tailored plan.

Before gateway restart:
- Aryeh approves `hermes-gateway` restart.

Before Home Assistant restart/reload:
- HA config check passes and Aryeh approves restart/reload.

Before physical/device side effects:
- Aryeh approves Apple TV app launch/force-quit tests.

Before router changes:
- Aryeh performs or approves manual Asus VPN Fusion setup.

Before paid/third-party subscription actions:
- Aryeh approves Proton Plus setup/details if not already done.

---

## 12. Immediate Next Actions

1. Complete Phase 0 discovery, especially HA live dashboard/entities/resources and Docker/container access.
2. Produce a reconciliation report with GO/BLOCKED decisions.
3. Update this master plan with exact live entity IDs, endpoint URLs, app source names, and dashboard insertion point.
4. Stop for Aryeh approval.

Do not build until those are complete and approved.
