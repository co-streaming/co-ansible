"""cobol_wg_secret: a secret a backpack and the hub both derive from their WireGuard keys
(broadcast-over-lte ADR 0008), so its hub publish password and SRT passphrase need no vault entry.

X25519(backpack private key, hub public key) == X25519(hub private key, backpack public key) for
the management tunnel wg-m0; HKDF-SHA256 with a label per use gives independent secrets. The same
file is in both repos (broadcast-over-lte ansible/roles/streamd/filter_plugins, co-ansible
playbooks/filter_plugins): keep the two identical.

    {{ private_key | cobol_wg_secret(peer_public_key, 'publish') }}   -> 32 hex characters
"""
import base64

from ansible.errors import AnsibleFilterError

SALT = b"cobol-hub-v1"


def cobol_wg_secret(private_key, peer_public_key, label, length=32):
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    except ImportError as e:
        raise AnsibleFilterError(f"cobol_wg_secret needs python's cryptography on the controller: {e}") from e
    try:
        priv = X25519PrivateKey.from_private_bytes(base64.b64decode(str(private_key).strip()))
        pub = X25519PublicKey.from_public_bytes(base64.b64decode(str(peer_public_key).strip()))
        shared = priv.exchange(pub)
    except Exception as e:  # noqa: BLE001 (a malformed key, whatever the library says)
        raise AnsibleFilterError(f"cobol_wg_secret: not a WireGuard key pair: {e}") from e
    out = HKDF(algorithm=hashes.SHA256(), length=length // 2, salt=SALT, info=str(label).encode()).derive(shared)
    return out.hex()


class FilterModule:
    def filters(self):
        return {"cobol_wg_secret": cobol_wg_secret}
