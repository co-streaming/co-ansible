# mumble

Return audio (IFB + talkback) between the director and the camera operators: Ubuntu's `mumble-server`
(1.5) on port 64738 TCP + UDP. Design:
[broadcast-over-lte ADR 0005](https://github.com/co-streaming/broadcast-over-lte/blob/main/docs/adr/0005-tally-and-return-audio.md),
issue [#39](https://github.com/co-streaming/broadcast-over-lte/issues/39).

No shared accounts and nothing in the vault:

- **Admins** are the Casdoor group `admin` (`mumble__admin_group`): an account each, named like their
  Casdoor user, made on the deploy.
- **Everybody else** signs in through Casdoor at `https://talk.<domain>`: hubd makes them their own
  account right then, through the server's Ice API (localhost only), under their display name, with a
  password derived on the hub and their Casdoor name as the account's e-mail. The link carries that
  password, so any phone logs in with it. They wait in **Guest** until an admin moves them. Anybody who
  passes Casdoor gets that far, strangers too: Guest is isolated, and Crew is closed to them.
- **Backpacks** (`mumble__backpack_accounts`) log in by themselves; they wait in Guest the same way.
- **`root`** (`mumble__root`): an account for overseeing it all, not tied to a person; every permission
  everywhere. The admins see its password on their voice page. What it changes by hand in the client
  (channels, group ACLs) a deploy puts back; the places it drags people to stay, as an admin's.
- **The dispatcher** (inside hubd, broadcast-over-lte) watches the admins' moves and keeps where they
  put people. Somebody who joined with the server password only (no Ice) is registered by certificate
  on the first move; opening the page later turns that into their own account, place and all.

## Channels: who hears whom

```
Root            nobody but admins
└── Crew        the director(s)
    ├── cam01   one per camera (mumble__camera_count, 10)
    ├── …
    ├── cam10
    ├── Tech    troubleshooting: an admin and whoever they moved there
    └── Guest   where everybody new lands
```

| Speaks from | Heard in |
|-------------|----------|
| Crew | Crew and every camera (whisper to one camera: only that one) |
| a camera | that camera and Crew, not the other cameras |
| Tech | Tech only |
| Guest | Guest only (guests hear each other, nobody else hears them) |

The server enforces it: every camera is linked to Crew, and speech crosses a link only into channels
where the speaker may speak. Whoever is in Crew may speak in every camera (`~in` on Crew), an operator
only in their own camera and in Crew.

## Putting people where they belong

An admin drags people in their Mumble client:

| Drag to | What happens |
|---------|--------------|
| a camera, Crew or Tech | The person may enter it from now on and comes back to it after every reconnect (the server does that, also when hubd is down). A guest is registered on the first move: bound to their app's certificate, the name is theirs from then on. Their earlier place is taken back. |
| Guest | Back to the start: the place is taken back, a person is unregistered (a backpack keeps its account). |

Anybody an admin placed may also go to Crew by themselves (everybody in Crew works as a party line),
and back to their own channel; nowhere else. Being registered isn't enough: everybody who opened the
page is. Somebody never placed can't leave Guest. Unwanted guests:
kick or ban them (admins may).

The places live in the server's database as per-user ACL entries, written by the dispatcher over the
Mumble protocol: they take effect at once, without a restart, and a deploy keeps them.

## Connect

| | |
|-|-|
| Server / port | `csos.josefkolar.cz` / `64738` |
| People | `https://talk.<domain>`: their own account (display name, password derived on the hub); voice.<domain> and talkback.<domain> redirect there. Without Ice: the guest link (the server password) |
| Admins | the same page shows their own account and password |
| Backpacks | log in by themselves (voiced) |

Admins' and the dispatcher's passwords are derived from `/etc/mumble/talkback-people.key` on the hub
(`playbooks/filter_plugins/talkback.py`); hubd gets them, the server password and the backpacks in
`/etc/hubd/talkback.json` (0600). A backpack's password comes from the management tunnel's keys
(broadcast-over-lte ADR 0008), so deploy `cobol_mgmt` first; new tunnel keys mean a new password:
deploy the hub (`--tags cobol_mgmt,mumble`), then the backpack.

One account = one device: a second login with the same name disconnects the first. The links carry
passwords: the guest link only lets you into Guest; an admin's is theirs alone.

## Troubleshooting a backpack or a phone: Tech

An admin drags the backpack (or a phone) to **Tech**, joins Tech too, and talks to it alone: Tech is
linked to nothing, so Crew and the cameras hear none of it. Drag it back to its camera when done. The
backpack's status page says **Tech channel** meanwhile, and its ready check warns. An admin in Tech is
out of Crew: they don't hear the cameras until they go back.

## How it is managed

- **Two writers, one database.** `mumble-crew` (this role) owns the channels, the links, the group
  ACLs and the accounts with a password (admins, backpacks, dispatcher); everything else of that kind is
  removed. The dispatcher owns the accounts it registered and the per-user ACL entries; `mumble-crew`
  keeps them. It refuses a database of another Mumble version (1.6 changes the schema).
- **A deploy that changes channels, group ACLs or accounts restarts the server** (clients reconnect in a
  few seconds; everybody comes back to their place). Without changes it doesn't. A new admin in Casdoor
  takes effect with the next deploy.
- **Changing a password** also forgets the client certificate that used the old one; Mumble would
  otherwise keep letting it in.
- **SuperUser** can't log in. The server password (`/etc/mumble/server-password`) is the guests'.
- **Ice** listens on `127.0.0.1:6502` (`mumble__ice_port`) only, with the secret in
  `/etc/mumble/ice-secret` for reading and writing; hubd gets it in `talkback.json`.
- **People's accounts** (an e-mail set) are hubd's: `mumble-crew` keeps them, and dragging somebody to
  Guest takes back their place only.
- **Message rate:** `messagelimit` / `messageburst` 5 / 20 per client (Mumble's 1 / 5 drops the
  dispatcher's ACL updates silently).
- **TLS:** Caddy's certificate for `web_proxy__domain`, copied hourly by `mumble-cert-sync.timer`
  and reloaded without a restart. Without Caddy's certificate the deploy and the timer fail (the backpacks
  accept only a publicly trusted one); on a new server let `web_proxy` finish first, then run
  `--tags mumble` again. Self-signed only with `web_proxy__disable_tls` (local dev).
- **Metrics:** `mumble_up` and `mumble_users` through node_exporter's textfile collector.
- **Backup:** the places people were put are in the database only. A lost database means dragging
  everybody once more; accounts and channels come back with a deploy.

```shell
journalctl -u mumble-server -f                     # logins, rejected passwords, moves
journalctl -u hubd -f | grep dispatcher            # what the dispatcher did
openssl s_client -connect csos.josefkolar.cz:64738 </dev/null | openssl x509 -noout -issuer -dates
```
