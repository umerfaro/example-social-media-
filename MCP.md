# Postroom MCP

Start Postroom on 127.0.0.1 port 8787 with Start-Postroom.command. The local stdio adapter uses the running API. Postroom owns the database, worker and provider connections.

## Setup

From the project directory with the regular Postroom .venv installed:

```sh
.venv/bin/python -m venv .mcp-venv
.mcp-venv/bin/python -m pip install -r requirements-mcp.txt
.mcp-venv/bin/python -B check_mcp.py
```

In your MCP client merge this entry, replacing the example paths with the absolute checkout location.

```json
{
  "mcpServers": {
    "postroom": {
      "command": "/absolute/path/to/postroom/.mcp-venv/bin/python",
      "args": [
        "-B",
        "/absolute/path/to/postroom/postroom_mcp.py"
      ]
    }
  }
}
```

Keep per-tool approval enabled in a trusted local client. The adapter exposes account information, inbox content and scheduled content. All POST operations and OAuth callbacks require confirm=true. The flag is an argument supplied by the client. Use the client permission prompt for human approval. Enter provider secrets in the local settings UI. Complete browser OAuth in the browser.

## Examples

- List connected accounts with postroom_get_accounts using {}.
- Use postroom_get_jobs with {} to inspect scheduled work.
- For a dry run call postroom_post_bulk with preview=true, confirm=true and body containing plans. Each plan has a unique batch UUID and a targets list. Reuse the same batch IDs after approval.
- For postroom_post_media put a file in data/imports or set POSTROOM_IMPORT_DIR to a dedicated import directory. Pass filename relative to that folder with confirm=true. Media above 1 MiB returns a local URL.
- Avoid repeating an uncertain write. Check the schedule and destination first.

## Tool inventory

The adapter reads OpenAPI at startup. Restart the client after route changes. Path and query fields are top-level arguments. JSON payloads use body. Includes the UI and script routes for completeness.

| Tool | Route |
|---|---|
| `postroom_get_settings` | `GET /settings` |
| `postroom_post_settings_provider` | `POST /settings/{provider}` |
| `postroom_get_oauth_provider_callback` | `GET /oauth/{provider}/callback` |
| `postroom_get_home` | `GET /` |
| `postroom_get_app_js` | `GET /app.js` |
| `postroom_get_studio_js` | `GET /studio.js` |
| `postroom_get_backups` | `GET /backups` |
| `postroom_get_accounts` | `GET /accounts` |
| `postroom_get_creator_aid` | `GET /creator/{aid}` |
| `postroom_post_media` | `POST /media` |
| `postroom_get_media_fid` | `GET /media/{fid}` |
| `postroom_get_jobs` | `GET /jobs` |
| `postroom_post_jobs` | `POST /jobs` |
| `postroom_post_jobs_jid` | `POST /jobs/{jid}` |
| `postroom_get_writer` | `GET /writer` |
| `postroom_post_writer` | `POST /writer` |
| `postroom_post_writer_settings` | `POST /writer/settings` |
| `postroom_post_writer_transcript` | `POST /writer/transcript` |
| `postroom_post_writer_models` | `POST /writer/models` |
| `postroom_post_bulk` | `POST /bulk` |
| `postroom_get_library` | `GET /library` |
| `postroom_post_library` | `POST /library` |
| `postroom_get_artwork` | `GET /artwork` |
| `postroom_post_artwork` | `POST /artwork` |
| `postroom_get_artwork_models` | `GET /artwork/models` |
| `postroom_get_health_accounts` | `GET /health/accounts` |
| `postroom_post_health_accounts` | `POST /health/accounts` |
| `postroom_get_analytics` | `GET /analytics` |
| `postroom_post_analytics` | `POST /analytics` |
| `postroom_post_sync` | `POST /sync` |
| `postroom_post_daily` | `POST /daily` |
| `postroom_get_voices` | `GET /voices` |
| `postroom_post_voices` | `POST /voices` |
| `postroom_post_creative` | `POST /creative` |
| `postroom_get_patterns_aid` | `GET /patterns/{aid}` |
| `postroom_get_profiles` | `GET /profiles` |
| `postroom_post_profiles_aid` | `POST /profiles/{aid}` |
| `postroom_get_slots_aid` | `GET /slots/{aid}` |
| `postroom_get_growth_aid` | `GET /growth/{aid}` |
| `postroom_post_rivals_aid` | `POST /rivals/{aid}` |
| `postroom_post_pairs_aid` | `POST /pairs/{aid}` |
| `postroom_post_week_aid` | `POST /week/{aid}` |
| `postroom_get_discover` | `GET /discover` |
| `postroom_post_optimize_fid` | `POST /optimize/{fid}` |
| `postroom_get_inbox` | `GET /inbox` |
| `postroom_post_collect_aid` | `POST /collect/{aid}` |
| `postroom_post_inbox_aid` | `POST /inbox/{aid}` |
| `postroom_post_respond_mid_action` | `POST /respond/{mid}/{action}` |
| `postroom_get_workflow_js` | `GET /workflow.js` |
