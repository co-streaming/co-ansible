# cobol_dash: hub dashboard for the ČOBOL backpacks

`hubd` and its SPA ([cobol-hub](https://github.com/co-streaming/cobol-hub) ADR 0009, broadcast-over-lte #177) at `https://cobol.<domain>`. It shows
every backpack, what the hub actually receives on `<bp>/1-5` (snapshots), and the actions by
Casdoor group:

| group | may |
|---|---|
| `telemetry` | read everything |
| `cobol` | + stream start/stop/restart, inputs, mute, bitrate, delay, Wi-Fi |
| `admin` | + reboot, services, `STREAMD_*`, clear all overrides, layers |

Every action goes to `/var/lib/hubd/audit.jsonl` (shown on the Audit page).

## Needs
- `cobol_mgmt` on the same host: `/etc/cobol-ctl/backpacks.json`, the hub's wg-m0 key,
  `/etc/hubd/event.json`.
- `stream_proxy`: mediamtx metrics on `localhost:9998`, RTSP on `localhost:8554`.
- `auth`: Casdoor and forward-auth. The group `cobol` is created from `auth__groups`, and people
  are added to it by hand.
- Docker on the host (as for csc), a checkout of [cobol-hub](https://github.com/co-streaming/cobol-hub) next to this repo (`../cobol-hub`)
  (`cobol_dash__source_dir`), and pnpm on the control node (`corepack enable`).
- DNS: `cobol.<domain>` → the host. Caddy gets the certificate.

## Deploy
```sh
ansible-playbook -i inventory/csos.yml playbooks/setup.yml --tags auth,cobol_mgmt,cobol_dash,web_proxy
```
After that, `--tags cobol_dash` alone rebuilds and restarts hubd and the SPA. hubd builds on the
hub (cargo caches in docker volumes `cobol-dash-*`). The SPA builds on the control node with
pnpm and is rsynced over, as csc's is. `--tags cobol_dash,remote_build` builds it on the hub
instead.

The event profile stays in git (`inventory/cobol-profiles/<event>.yml`). The dashboard only
shows it, and names the key to change for every value, then `--tags cobol_mgmt`.

## Debug
```sh
journalctl -u hubd -f
curl -s -H 'X-Forwarded-Email: me' -H 'X-Forwarded-Groups: co-streaming/telemetry' localhost:8098/api/state | jq '.backpacks[].reachable'
```
