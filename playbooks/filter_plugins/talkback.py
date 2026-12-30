"""Talkback accounts on the hub's Mumble server that come from Casdoor (role mumble).

Admins (Casdoor group `admin`) get a static account each, named like their Casdoor user (what
forward_auth puts into `X-Forwarded-User`, so hubd's voice page finds it). Everybody else gets their
own account from hubd (through Ice) and a place when an admin gives them one (role mumble's README).
Passwords are derived on the hub from a key that never leaves it:

    HKDF-SHA256(key, salt "cobol-talkback-v1", info "person:<name>") -> 16 bytes as hex

    {{ casdoor_users | talkback_admins(org, reserved_names, key_hex) }}
    {{ casdoor_users | talkback_names(reserved_names) }}
    {{ key_hex | talkback_person_secret('root') }}
"""
import hashlib
import hmac
import re

from ansible.errors import AnsibleFilterError

SALT = b"cobol-talkback-v1"
# mumble-server's default `username` rule: a login with another name is refused
NAME = re.compile(r"^[-=\w\[\]{}()@|.]+$")


def hkdf_sha256(key, info, length=16, salt=SALT):
    prk = hmac.new(salt, key, hashlib.sha256).digest()
    out, block, i = b"", b"", 1
    while len(out) < length:
        block = hmac.new(prk, block + info + bytes([i]), hashlib.sha256).digest()
        out, i = out + block, i + 1
    return out[:length]


def talkback_person_secret(key_hex, name):
    try:
        key = bytes.fromhex(str(key_hex).strip())
    except ValueError as e:
        raise AnsibleFilterError(f"talkback_person_secret: the key isn't hex: {e}") from e
    if len(key) < 16:
        raise AnsibleFilterError("talkback_person_secret: the key is shorter than 16 bytes")
    return hkdf_sha256(key, f"person:{name}".encode()).hex()


# What mumble-server accepts as a user name with our `username` rule (mumble-server.ini): word
# characters (any script), spaces and -=[]{}()@|.
NAME_SPACES = re.compile(r"^[-=\w\[\]{}()@|. ]+$")


def mumble_name(text):
    """A display name as Mumble accepts it: other characters become _, spaces collapsed, ≤ 40."""
    cleaned = "".join(c if NAME_SPACES.match(c) else "_" for c in str(text or ""))
    return " ".join(cleaned.split())[:40].strip()


def talkback_names(users, reserved):
    """Casdoor users -> {casdoor name: Mumble name}: their display name (else the part of the e-mail
    before @, else the name), unique (" 2", " 3", … in sign-up order) and not one of `reserved`."""
    taken = {str(r).lower() for r in reserved} | {"superuser"}
    names = {}
    for u in sorted(users or [], key=lambda u: (str(u.get("createdTime") or ""), str(u.get("name") or ""))):
        name = str(u.get("name") or "")
        if not name or u.get("isForbidden") or u.get("isDeleted"):
            continue
        base = mumble_name(u.get("displayName")) or mumble_name(name.split("@")[0]) or "guest"
        candidate, n = base, 1
        while candidate.lower() in taken:
            n += 1
            candidate = f"{base} {n}"
        taken.add(candidate.lower())
        names[name] = candidate
    return names


def talkback_admins(users, org, reserved, key_hex, group="admin"):
    """Casdoor users (get-users) -> what the role needs:
    names: {casdoor name: Mumble name} for everybody (hubd offers it to guests),
    admins: {casdoor name: {user, password}}, passwords: {Mumble name: password} (mumble-crew),
    report: lines without passwords. The password stays derived from the Casdoor name."""
    names = talkback_names(users, reserved)
    admins, passwords, report = {}, {}, []
    for u in users or []:
        name = str(u.get("name") or "")
        groups = {g.split("/", 1)[1] if g.startswith(f"{org}/") else g for g in u.get("groups") or []}
        if group not in groups:
            continue
        if name not in names:
            report.append(f"{name}: skipped, forbidden or deleted in Casdoor")
            continue
        user, pw = names[name], talkback_person_secret(key_hex, name)
        admins[name] = {"user": user, "password": pw}
        passwords[user] = pw
        report.append(f"{user}: admin")
    return {"names": names, "admins": admins, "passwords": passwords, "report": sorted(report)}


class FilterModule:
    def filters(self):
        return {
            "talkback_admins": talkback_admins,
            "talkback_names": talkback_names,
            "talkback_person_secret": talkback_person_secret,
        }
