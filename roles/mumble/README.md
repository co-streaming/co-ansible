# mumble

Return audio (IFB + talkback) between the director and the camera operators: Ubuntu's `mumble-server`
(1.5) on port 64738 TCP + UDP. Design:
[broadcast-over-lte ADR 0005](https://github.com/co-streaming/broadcast-over-lte/blob/main/docs/adr/0005-tally-and-return-audio.md),
issue [#39](https://github.com/co-streaming/broadcast-over-lte/issues/39).

## Turn it on

Add a password per person's account to the vault (`ansible-vault edit csos.enc --vault-password-file .pass.env`),
then deploy with `--tags mumble`. Without `credentials.mumble` the role is skipped.

```yaml
credentials:
  mumble:
    - { user: director, pass: ... }
    - { user: cam1, pass: ... }
    - { user: cam2, pass: ... }
```

Use long random passwords of letters and digits (`openssl rand -hex 12`): the port is public, and
they go into links.

A backpack's account (`cobol01`) needs no password in the vault: the hub and the backpack both derive
it from the management tunnel's WireGuard keys, like the publish accounts (broadcast-over-lte ADR 0008).
`mumble__backpack_accounts` says which backpack uses the account, so deploy `cobol_mgmt` first. New
tunnel keys mean a new password: deploy the hub (`--tags cobol_mgmt,mumble`), then the backpack. An
entry in `credentials.mumble` wins; the backpack then needs the same one.

Directors and cameras are listed in `defaults/main.yml`.

## Who hears whom

```
Root          nobody can enter
└── Crew      director(s)
    ├── cam1  the operator of cam1 (phone `cam1`, backpack `cobol01`)
    ├── cam2  the operator of cam2
    └── Tech  troubleshooting: an admin and whoever they moved there, heard by nobody else
```

| Speaks | Heard by |
|--------|----------|
| director, normal push-to-talk | everyone |
| director, whisper to `cam1` (user or channel) | cam1 only |
| operator, normal push-to-talk | the director, not the other operators |

The server enforces this (camera channels linked to Crew + Speak permission), so phones need no
whisper setup. Everyone lands in their own channel after login.

Operators can't enter another camera's channel, but they can enter Crew. There push-to-talk still
works both ways, they only hear the other operators too; the fix is to join their own channel again.
Crew has to stay open because of a bug in Mumble 1.5 (stale permissions after a disconnect, see the
comment at the ACLs in `files/mumble-crew`), which can also put an operator there after a reconnect.

A phone and a backpack of the same camera share a channel, so they hear each other.

## Troubleshooting a backpack or a phone: Tech

An admin (`mumble__admins`, the director by default) drags the backpack (or a phone) to **Tech** in
their Mumble client, joins Tech too, and talks to it alone: Tech is linked to nothing, so Crew and the
cameras hear none of it, and the operator hears only the admin. Drag it back to its camera's channel
when done. Only admins may move anybody; a phone can't enter Tech by itself.

- The backpack's status page says **Tech channel** while it's there, and its ready check warns.
- A backpack stays in Tech over a reconnect or a voiced restart (backpacks may enter Tech; voiced never
  moves itself). A phone that reconnects lands in Crew instead.
- A deploy leaves it there too (`mumble-crew check` counts any known channel as fine). Only a deploy
  that changes channels, accounts or ACLs restarts the server and puts everybody back home.
- A director in Tech is out of Crew: they don't hear the cameras until they go back. For longer
  troubleshooting during an event, use a separate admin account (in `mumble__admins` with a password in
  `credentials.mumble`), which starts in Tech.

## Connect

### Your own account: voice.<domain>

Somebody who signs in through Casdoor gets their own account and their QR code at
`https://voice.<domain>` (hubd's voice page, broadcast-over-lte):

1. An admin adds the person to a Casdoor group: `talkback-director` (an account in Crew that may
   move people, see Tech below) or `talkback-<camera>` (an account in that camera's channel). The
   groups are made by the auth role, one per camera of `mumble__cameras`.
2. Deploy `--tags mumble`: the role reads Casdoor's users and makes an account per person, named
   like their Casdoor user. Its password is derived from `/etc/mumble/talkback-people.key` on the hub
   (`playbooks/filter_plugins/talkback.py`): nothing goes into the vault. The deploy lists who got
   which channel, and who was skipped and why (a name Mumble refuses, a name taken by another
   account, a blocked user).
3. The person opens `voice.<domain>` (signed out and in again, if they were signed in before: the
   groups are read at sign-in) and taps **Open in the Mumble app** on the phone, or scans the code.

Taking someone out of the group and deploying removes the account. Changing who's in which group
restarts the server on the deploy, like every account change (not during an event).

### Shared accounts

| | |
|-|-|
| Server / port | `csos.josefkolar.cz` / `64738` |
| Username / password | the account and its password from the vault (a backpack logs in by itself) |
| Link (QR code) | `mumble://cam1:PASSWORD@csos.josefkolar.cz:64738/` |

One account = one device: a second login with the same account disconnects the first. The link carries
the password, so treat the QR code as a secret.

## How it is managed

- **Channels, accounts, ACLs:** Mumble has no config file for them and its admin interface (Ice) is
  off, so `mumble-crew` writes them to the SQLite database. The role's variables are the only source of
  truth: anything else in the database is removed on deploy. It refuses a database of another Mumble
  version (1.6 changes the schema).
- **A deploy that changes accounts, cameras or the config restarts the server** (clients reconnect in a
  few seconds). Without changes it doesn't. Don't change them during an event.
- **Changing a password** also forgets the client certificate that used the old one; Mumble would
  otherwise keep letting it in.
- **SuperUser** can't log in. Everybody without an account is stopped by a random server password
  (`/etc/mumble/server-password`, nobody needs it).
- **TLS:** Caddy's certificate for `web_proxy__domain`, copied hourly by `mumble-cert-sync.timer`
  and reloaded without a restart. Without Caddy's certificate the deploy and the timer fail (the backpacks
  accept only a publicly trusted one); on a new server let `web_proxy` finish first, then run
  `--tags mumble` again. Self-signed only with `web_proxy__disable_tls` (local dev).
- **Metrics:** `mumble_up` and `mumble_users` through node_exporter's textfile collector.
- **Backup:** none needed, a deploy recreates the database.

```shell
journalctl -u mumble-server -f                     # logins, rejected passwords
openssl s_client -connect csos.josefkolar.cz:64738 </dev/null | openssl x509 -noout -issuer -dates
```
