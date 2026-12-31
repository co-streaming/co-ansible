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
  password, so any phone logs in with it. They wait in **Guest** until an admin gives them a place. Anybody who
  passes Casdoor gets that far, strangers too: Guest is isolated, and Crew is closed to them.
- **Backpacks** (`mumble__backpack_accounts`) log in by themselves; they wait in Guest the same way.
- **`root`** (`mumble__root`): an account for overseeing it all, not tied to a person; every permission
  everywhere. The admins see its password on their voice page. What it changes by hand in the client
  (channels, group ACLs) a deploy puts back; the places it drags people to stay, as an admin's.
- **hubd** ([cobol-hub](https://github.com/co-streaming/cobol-hub)) keeps where admins put people, over Ice: there is no bot account in
  Mumble. Somebody who joined with the server password only (no Ice account) is registered by
  certificate when placed (Mumble 1.5); opening the page later turns that into their own account,
  place and all.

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

On the talkback page, **`https://talk.<domain>`**, an admin (Casdoor group `admin`) sees everybody's
places above their own link; or by a drag in the Mumble app:

| | What happens |
|-|--------------|
| **Place**, or drag to a camera, Crew or Tech | The person may enter it from now on and comes back to it after every reconnect (the server does that, hubd too for another phone). Their earlier place is taken back. On the page also for somebody not connected yet: they land there. |
| **Reset**  | Back to the start: the place is taken back and they go to Guest. An account bound to a certificate is removed; a Casdoor user's own and a backpack's stay. |
| **Kick**, **Message**  | Disconnect somebody (not an admin); a text message to a channel (and its subchannels). |

A drag works because nobody may go where they may not enter: somebody turning up in a channel other
than Guest, their place or (placed) Crew was moved there by an admin, and hubd makes it their place
within a second. A drag back to Guest changes nothing (they may go there themselves): **taking a place
back is on the talkback page (Reset)**. The admins' part also shows everybody's ping, whether their voice goes over TCP
only (UDP blocked: often a bad network) and how long they've been idle; hubd says in Tech when it loses
a backpack and when it has it again.

Anybody an admin placed may also go to Crew by themselves (everybody in Crew works as a party line),
and back to their own channel; nowhere else. Being registered isn't enough: everybody who opened the
page is. Somebody never placed can't leave Guest. Unwanted guests:
kick or ban them (admins may).

The places live in the server's database as per-user ACL entries, written by hubd over Ice: they
take effect at once, without a restart, and a deploy keeps them.

## Connect

| | |
|-|-|
| Server / port | `csos.josefkolar.cz` / `64738` |
| People | `https://talk.<domain>`: their own account (display name, password derived on the hub); voice.<domain> and talkback.<domain> redirect there. Without Ice: the guest link (the server password) |
| Admins | the same page shows their own account and password |
| Backpacks | log in by themselves (voiced) |

Admins' and root's passwords are derived from `/etc/mumble/talkback-people.key` on the hub
(`playbooks/filter_plugins/talkback.py`); hubd gets them, the server password and the backpacks in
`/etc/hubd/talkback.json` (0600). A backpack's password comes from the management tunnel's keys
(broadcast-over-lte ADR 0008), so deploy `cobol_mgmt` first; new tunnel keys mean a new password:
deploy the hub (`--tags cobol_mgmt,mumble`), then the backpack.

One account = one device: a second login with the same name disconnects the first. The links carry
passwords: the guest link only lets you into Guest; an admin's is theirs alone.

## Backpacks over the management network

A backpack connects to `10.99.0.1:64738` over its per-modem WireGuard tunnels (role `cobol_mgmt`,
broadcast-over-lte ADR 0003):

- **TLS (control) is MPTCP.** The server runs under `mptcpize` (a systemd drop-in with
  `LD_PRELOAD` of `libmptcpwrap`, `mumble__mptcp: true`). voiced's connection therefore has a subflow
  in each tunnel and survives a modem dropping out. Phones and the director's desktop speak plain TCP
  and get plain TCP back.
- **Voice (UDP) goes through every tunnel at once, both ways,** so a modem dropping out costs no
  voice:
  - voiced sends each packet through each live tunnel;
  - towards the backpacks, `cobol-mgmt-hub` (role `cobol_mgmt`) copies the server's UDP from
    `cobol_mgmt__dup_udp_ports` (64738) through each tunnel, with the nftables table `ip cobol_dup`;
  - the server and voiced keep the first copy, and Mumble's crypt drops the rest as repeats.
  - How it works and what it depends on:
    [broadcast-over-lte docs/technical/management-network.md](https://github.com/co-streaming/broadcast-over-lte/blob/main/docs/technical/management-network.md#talkback-udp-through-every-tunnel-at-once-240).
- **Check:** `ss -lnM | grep 64738` on the hub lists the listener, and `nft list table ip cobol_dup`
  shows one `dup` per tunnel. On the backpack, `ss -M -t -i` shows voiced's connection without
  `fallback`, and `systemctl status voiced` says "voice over UDP through N tunnels".

## Troubleshooting a backpack or a phone: Tech

An admin places the backpack (or a phone) in **Tech** (or drags it there), joins Tech too, and talks to
it alone: Tech is linked to nothing, so Crew and the cameras hear none of it. Place it back in its
camera when done. The
backpack's status page says **Tech channel** meanwhile, and its ready check warns. An admin in Tech is
out of Crew: they don't hear the cameras until they go back.

## How it is managed

- **Two writers, one database.** `mumble-crew` (this role) owns the channels, the links, the group
  ACLs and the accounts with a password (admins, root, backpacks); everything else of that kind is
  removed. hubd owns people's accounts, the ones it bound to a
  certificate and the per-user ACL entries; `mumble-crew` keeps them. It refuses a database of another Mumble version (1.6 changes the schema).
- **A deploy that changes channels, group ACLs or accounts restarts the server** (clients reconnect in a
  few seconds; everybody comes back to their place). Without changes it doesn't. A new admin in Casdoor
  takes effect with the next deploy.
- **Changing a password** also forgets the client certificate that used the old one; Mumble would
  otherwise keep letting it in.
- **SuperUser** can't log in. The server password (`/etc/mumble/server-password`) is the guests'.
- **Ice** listens on `127.0.0.1:6502` (`mumble__ice_port`) only, with the secret in
  `/etc/mumble/ice-secret` for reading and writing; hubd gets it in `talkback.json`.
- **People's accounts** (an e-mail set) are hubd's: `mumble-crew` keeps them, and a reset takes back
  their place only.
- **Message rate:** `messagelimit` / `messageburst` 5 / 20 per client (Mumble's 1 / 5 drops an
  admin's quick drags in a row).
- **TLS:** Caddy's certificate for `web_proxy__domain`, copied hourly by `mumble-cert-sync.timer`
  and reloaded without a restart. Without Caddy's certificate the deploy and the timer fail (the backpacks
  accept only a publicly trusted one); on a new server let `web_proxy` finish first, then run
  `--tags mumble` again. Self-signed only with `web_proxy__disable_tls` (local dev).
- **Metrics:** `mumble_up` and `mumble_users` through node_exporter's textfile collector.
- **Backup:** the places people were put are in the database only. A lost database means placing
  everybody once more; accounts and channels come back with a deploy.

```shell
journalctl -u mumble-server -f                     # logins, rejected passwords, moves
journalctl -u hubd -f | grep talk                  # places, the admin page's actions
openssl s_client -connect csos.josefkolar.cz:64738 </dev/null | openssl x509 -noout -issuer -dates
```
