"""Talkback accounts on the hub's Mumble server that come from Casdoor (role mumble).

Admins (Casdoor group `admin`) get a static account each, named like their Casdoor user (what
forward_auth puts into `X-Forwarded-User`, so hubd's voice page finds it). Everybody else joins as a
guest; the dispatcher (hubd) registers them when an admin moves them (role mumble's README).
Passwords are derived on the hub from a key that never leaves it:

    HKDF-SHA256(key, salt "cobol-talkback-v1", info "person:<name>") -> 16 bytes as hex

    {{ casdoor_users | talkback_admins(org, reserved_names, key_hex) }}
    {{ key_hex | talkback_person_secret('dispatcher') }}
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


def talkback_admins(users, org, reserved, key_hex, group="admin"):
    """Casdoor users (get-users) -> {passwords: {name: password}, report: [...]} for the admins."""
    reserved = {str(r).lower() for r in reserved} | {"superuser"}
    admins, report = {}, []
    for u in users or []:
        name = str(u.get("name") or "")
        groups = {g.split("/", 1)[1] if g.startswith(f"{org}/") else g for g in u.get("groups") or []}
        if group not in groups:
            continue
        if u.get("isForbidden") or u.get("isDeleted"):
            report.append(f"{name}: skipped, forbidden or deleted in Casdoor")
        elif not NAME.match(name):
            report.append(f"{name}: skipped, the name has characters Mumble refuses")
        elif name.lower() in reserved or name.lower() in {a.lower() for a in admins}:
            report.append(f"{name}: skipped, the name is taken by another Mumble account")
        else:
            admins[name] = talkback_person_secret(key_hex, name)
            report.append(f"{name}: admin")
    return {"passwords": admins, "report": sorted(report)}


class FilterModule:
    def filters(self):
        return {"talkback_admins": talkback_admins, "talkback_person_secret": talkback_person_secret}
