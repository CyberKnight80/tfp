"""Client SDK (ported from dotMage/dotmage-python: client.py, session.py, core/diffing.py).

The original talks to the server over HTTP; this one calls `Api` in-process.
Encryption happens here, on the client: the server side only ever sees blobs.
"""

from __future__ import annotations

import secrets

from dotmage_lite import crypto, dotenv
from dotmage_lite.api import Api
from dotmage_lite.exceptions import RevisionNotFoundError
from dotmage_lite.tokens import sha256_hash


class LockedError(Exception):
    pass


class Session:
    """Holds the decrypted account key while a client is unlocked."""

    def __init__(self) -> None:
        self._account_key: bytes | None = None
        self._key_gen: int | None = None

    @property
    def account_key(self) -> bytes:
        if self._account_key is None:
            raise LockedError("session is locked — no account key on this device")
        return self._account_key

    @property
    def key_gen(self) -> int:
        if self._key_gen is None:
            raise LockedError("session is locked — no account key on this device")
        return self._key_gen

    def set_key(self, account_key: bytes, key_gen: int) -> None:
        self._account_key = account_key
        self._key_gen = key_gen

    def encrypt(self, data: dict[str, str]) -> tuple[str, str]:
        return crypto.encrypt_blob(self.account_key, data)

    def decrypt(self, ciphertext: str) -> dict[str, str]:
        return crypto.decrypt_blob(self.account_key, ciphertext)


def compute_diff(
    app: str, env: str, rev_a: int, rev_b: int,
    data_a: dict[str, str], data_b: dict[str, str],
) -> dict:
    """Compute a per-key diff going from ``rev_a`` (``data_a``) to ``rev_b`` (``data_b``)."""
    changes = []
    for key in sorted(set(data_a) | set(data_b)):
        in_a, in_b = key in data_a, key in data_b
        if in_a and not in_b:
            changes.append({"key": key, "kind": "removed", "old": data_a[key], "new": None})
        elif in_b and not in_a:
            changes.append({"key": key, "kind": "added", "old": None, "new": data_b[key]})
        elif data_a[key] != data_b[key]:
            changes.append({"key": key, "kind": "changed", "old": data_a[key], "new": data_b[key]})
        else:
            changes.append({"key": key, "kind": "unchanged", "old": data_a[key], "new": data_b[key]})
    return {"app": app, "env": env, "rev_a": rev_a, "rev_b": rev_b, "changes": changes}


def compute_drift(
    app: str, env: str, local: dict[str, str], remote_hash: str | None, remote_rev: int,
) -> dict:
    """Classify a local env against the latest remote revision (hash comparison)."""
    local_hash = crypto.content_hash(local)
    if remote_rev == 0:
        state = "no_remote"
    elif remote_hash is not None and remote_hash == local_hash:
        state = "synced"
    else:
        state = "diverged"
    return {
        "app": app, "env": env, "state": state,
        "local_hash": local_hash, "remote_hash": remote_hash, "remote_rev": remote_rev,
    }


class DotMage:
    """One enrolled device: its token plus the unlocked account key."""

    def __init__(self, api: Api, name: str) -> None:
        self.api = api
        self.name = name
        self.device_token: str | None = None
        self.device_id: str | None = None
        self._session = Session()

    # -- enrollment -------------------------------------------------------- #

    def bootstrap(self, bootstrap_secret: str, account_key: bytes, key_gen: int = 1) -> dict:
        creds = self.api.register_with_bootstrap(bootstrap_secret, self.name)
        self.device_token = creds["device_token"]
        self.device_id = creds["device_id"]
        self._session.set_key(account_key, key_gen)
        return creds

    def enroll(self, enrollment_token: str, account_key: bytes, key_gen: int) -> dict:
        creds = self.api.register_device(enrollment_token, self.name)
        self.device_token = creds["device_token"]
        self.device_id = creds["device_id"]
        self._session.set_key(account_key, key_gen)
        return creds

    def join(self, invitation_id: str, redeem_secret: str) -> dict:
        """Accept a team invitation: unseal the AK, then create user + device."""
        sealed = self.api.redeem(invitation_id, redeem_secret)
        account_key = crypto.open_sealed_account_key(sealed["sealed_ak"], redeem_secret)
        creds = self.api.complete_invitation(invitation_id, redeem_secret, self.name)
        self.device_token = creds["device_token"]
        self.device_id = creds["device_id"]
        self._session.set_key(account_key, sealed["key_gen"])
        return creds

    def use_token(self, device_token: str) -> None:
        """Attach a bare device token (e.g. a CI token) without an account key."""
        self.device_token = device_token

    @property
    def account_key(self) -> bytes:
        return self._session.account_key

    @property
    def key_gen(self) -> int:
        return self._session.key_gen

    # -- apps / envs ------------------------------------------------------- #

    def list_apps(self) -> list[dict]:
        return self.api.list_apps(self.device_token)["apps"]

    def create_app(self, name: str) -> dict:
        return self.api.create_app(self.device_token, name)

    def delete_app(self, name: str) -> None:
        self.api.delete_app(self.device_token, name)

    def list_envs(self, app: str) -> list[dict]:
        return self.api.list_envs(self.device_token, app)["environments"]

    def create_env(self, app: str, name: str) -> dict:
        return self.api.create_env(self.device_token, app, name)

    def delete_env(self, app: str, env: str) -> None:
        self.api.delete_env(self.device_token, app, env)

    def _latest_rev(self, app: str, env: str) -> int:
        for environment in self.list_envs(app):
            if environment["name"] == env:
                return environment["latest_rev"]
        raise RevisionNotFoundError()

    # -- secrets ----------------------------------------------------------- #

    def pull(self, app: str, env: str, rev: int | str = "last") -> dict[str, str]:
        """Fetch and decrypt a revision into an env dict."""
        revision = self.api.get_revision(self.device_token, app, env, str(rev))
        data = self._session.decrypt(revision["blob"])
        crypto.verify_content_hash(data, revision["content_hash"])
        return data

    def pull_text(self, app: str, env: str, rev: int | str = "last") -> str:
        return dotenv.serialize(self.pull(app, env, rev))

    def push(
        self, app: str, env: str, data: dict[str, str] | str, *, base_rev: int | None = None,
    ) -> dict:
        """Encrypt and push a new revision. Raises RevisionConflictError if the remote moved."""
        payload = dotenv.parse(data) if isinstance(data, str) else dict(data)
        parent_rev = base_rev if base_rev is not None else self._latest_rev(app, env)
        ciphertext, content_hash = self._session.encrypt(payload)
        return self.api.push_revision(
            self.device_token, app, env,
            blob=ciphertext, content_hash=content_hash, parent_rev=parent_rev,
        )

    def set(self, app: str, env: str, updates: dict[str, str]) -> dict:
        """Merge ``updates`` into the latest revision and push the result."""
        try:
            current = self.pull(app, env)
        except RevisionNotFoundError:
            current = {}
        current.update(updates)
        return self.push(app, env, current)

    def unset(self, app: str, env: str, keys: list[str]) -> dict:
        current = self.pull(app, env)
        for key in keys:
            current.pop(key, None)
        return self.push(app, env, current)

    # -- revisions --------------------------------------------------------- #

    def list_revisions(self, app: str, env: str) -> list[dict]:
        return self.api.list_revisions(self.device_token, app, env)["revisions"]

    def rollback(self, app: str, env: str, to_rev: int) -> dict:
        return self.api.rollback(self.device_token, app, env, to_rev)

    def diff(self, app: str, env: str, a: int | str, b: int | str = "last") -> dict:
        rev_a = self.api.get_revision(self.device_token, app, env, str(a))
        rev_b = self.api.get_revision(self.device_token, app, env, str(b))
        return compute_diff(
            app, env, rev_a["rev_number"], rev_b["rev_number"],
            self._session.decrypt(rev_a["blob"]), self._session.decrypt(rev_b["blob"]),
        )

    def status(self, app: str, env: str, local: dict[str, str] | str) -> dict:
        local_dict = dotenv.parse(local) if isinstance(local, str) else dict(local)
        revisions = self.list_revisions(app, env)
        if not revisions:
            return compute_drift(app, env, local_dict, None, 0)
        latest = revisions[0]
        return compute_drift(app, env, local_dict, latest["content_hash"], latest["rev_number"])

    # -- devices ----------------------------------------------------------- #

    def list_devices(self) -> list[dict]:
        return self.api.list_devices(self.device_token)["devices"]

    def revoke_device(self, device_id: str) -> None:
        self.api.revoke_device(self.device_token, device_id)

    def gen_enroll_token(self, name: str = "new-device", ttl: str = "1h") -> dict:
        return self.api.enroll_token(self.device_token, name, ttl)

    def gen_ci_token(self, app: str, env: str, ttl: str = "30d") -> dict:
        return self.api.ci_token(self.device_token, app, env, ttl)

    # -- team -------------------------------------------------------------- #

    def list_users(self) -> dict:
        return self.api.list_users(self.device_token)

    def invite(self, name: str, role: str = "editor", ttl: str = "7d") -> dict:
        """Seal the AK with a fresh redeem secret; hand the secret to the invitee out of band."""
        redeem_secret = secrets.token_urlsafe(12)
        result = self.api.invite(
            self.device_token,
            name=name, role=role, ttl=ttl,
            redeem_hash=sha256_hash(redeem_secret),
            sealed_ak=crypto.seal_account_key(self._session.account_key, redeem_secret),
        )
        result["redeem_secret"] = redeem_secret
        return result

    def change_role(self, user_id: str, role: str) -> dict:
        return self.api.change_role(self.device_token, user_id, role)

    def remove_user(self, user_id: str) -> dict:
        return self.api.remove_user(self.device_token, user_id)

    # -- rotation ---------------------------------------------------------- #

    def rotate(self) -> dict:
        """Full AK rotation: new key, re-encrypt every stale blob, cut over."""
        new_gen = self._session.key_gen + 1
        new_key = crypto.generate_account_key()
        self.api.rotate_begin(self.device_token, new_gen)

        status = self.api.rotate_status(self.device_token)
        rewritten = 0
        while status["in_progress"] and status["stale"]:
            for item in status["stale"]:
                data = self._session.decrypt(item["blob"])
                blob, _hash = crypto.encrypt_blob(new_key, data)
                self.api.rotate_put_blob(
                    self.device_token, item["app"], item["env"], item["rev_number"],
                    blob=blob, key_gen=new_gen,
                )
                rewritten += 1
            status = self.api.rotate_status(self.device_token)

        result = self.api.rotate_complete(self.device_token)
        self._session.set_key(new_key, new_gen)
        result["rewritten"] = rewritten
        return result

    # -- audit ------------------------------------------------------------- #

    def audit(self, app: str | None = None, env: str | None = None, limit: int = 100) -> list[dict]:
        return self.api.audit(self.device_token, app, env, limit)["events"]
