"""Talkback accounts for people who sign in through Casdoor (roles mumble and auth).

A person in the Casdoor group `talkback-director` gets a Mumble account in Crew (and may move
people, like the director); in `talkback-<camera>` an account in that camera's channel. The account
is named like the person's Casdoor user (`X-Forwarded-User` on the hub, so hubd's voice page finds
it), and its password is derived on the hub from a key that never leaves it:

    HKDF-SHA256(key, salt "cobol-talkback-v1", info "person:<name>") -> 16 bytes as hex

    {{ casdoor_users | talkback_people(org, mumble__cameras, reserved_names, key_hex) }}
    {{ 'cam1' | talkback_group }}  -> {name: talkback-cam1, display_name: "Talkback: cam1"}
"""
import hashlib
import hmac
import re

from ansible.errors import AnsibleFilterError

SALT = b"cobol-talkback-v1"
DIRECTOR = "talkback-director"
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


def talkback_group(camera):
    return {"name": f"talkback-{camera}", "display_name": f"Talkback: {camera}"}


def talkback_people(users, org, cameras, reserved, key_hex):
    """Casdoor users (get-users) -> who gets which account.

    Returns {people: {name: {password, channel, director}}, passwords: {name: password},
    skipped: [{name, why}], directors: [...], cameras: mumble__cameras with each camera's people
    added to its phones, report: lines without passwords}.
    """
    camera_names = [c["name"] for c in cameras]
    reserved = {str(r).lower() for r in reserved} | {"superuser"}
    people, skipped = {}, []
    for u in users or []:
        name = str(u.get("name") or "")
        groups = {g.split("/", 1)[1] if g.startswith(f"{org}/") else g for g in u.get("groups") or []}
        director = DIRECTOR in groups
        wanted = [c for c in camera_names if f"talkback-{c}" in groups]
        if not director and not wanted:
            continue
        if u.get("isForbidden") or u.get("isDeleted"):
            skipped.append({"name": name, "why": "forbidden or deleted in Casdoor"})
        elif not NAME.match(name):
            skipped.append({"name": name, "why": "the name has characters Mumble refuses"})
        elif name.lower() in reserved or name.lower() in {p.lower() for p in people}:
            skipped.append({"name": name, "why": "the name is taken by another Mumble account"})
        else:
            if not director and len(wanted) > 1:
                skipped.append({"name": name, "why": f"in several camera groups, got {wanted[0]}"})
            people[name] = {
                "password": talkback_person_secret(key_hex, name),
                "channel": "Crew" if director else wanted[0],
                "director": director,
            }
    merged = []
    for c in cameras:
        extra = [n for n, p in sorted(people.items()) if not p["director"] and p["channel"] == c["name"]]
        merged.append({**c, "phones": list(c.get("phones") or []) + extra})
    return {
        "people": people,
        "passwords": {n: p["password"] for n, p in people.items()},
        "report": [f"{n}: {p['channel']}" for n, p in sorted(people.items())]
        + [f"{s['name']}: {s['why']}" for s in skipped],
        "skipped": skipped,
        "directors": sorted(n for n, p in people.items() if p["director"]),
        "cameras": merged,
    }


class FilterModule:
    def filters(self):
        return {
            "talkback_people": talkback_people,
            "talkback_person_secret": talkback_person_secret,
            "talkback_group": talkback_group,
        }
