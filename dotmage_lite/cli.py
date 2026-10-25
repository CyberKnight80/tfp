"""Interactive console for dotmage-lite.

All state lives in memory for the lifetime of the process, so the console is a
REPL: several "profiles" (enrolled devices of different users) can be created
and switched between with `use`, which is how team scenarios are simulated.

Commands can also be piped in:  python -m dotmage_lite < demo/session.txt
"""

from __future__ import annotations

import cmd
import shlex
import sys

from dotmage_lite import crypto
from dotmage_lite.api import Api
from dotmage_lite.client import DotMage, LockedError
from dotmage_lite.crypto import ContentIntegrityError, DecryptionError
from dotmage_lite.db import InMemoryDB
from dotmage_lite.exceptions import DotMageError


def _pairs(args: list[str]) -> dict[str, str]:
    result = {}
    for item in args:
        key, sep, value = item.partition("=")
        if not sep:
            raise ValueError(f"expected KEY=VALUE, got '{item}'")
        result[key] = value
    return result


def _short(value: str | None) -> str:
    return value[:8] if value else "-"


class Console(cmd.Cmd):
    intro = "dotmage-lite — in-memory .env secret manager. Type `help` or `?`."
    prompt = "dotmage> "

    def __init__(self, stdin=None, stdout=None) -> None:
        super().__init__(stdin=stdin, stdout=stdout)
        if stdin is not None and not stdin.isatty():
            self.use_rawinput = False
            self.prompt = ""
            self.intro = None
        self.api = Api(InMemoryDB())
        self.profiles: dict[str, DotMage] = {}
        self.current: DotMage | None = None
        self.bootstrap_secret: str | None = None
        # invitations created in this console: name -> (id, secret); stands in
        # for handing the secret to the invitee out of band
        self.invitations: dict[str, tuple[str, str]] = {}

    # -- plumbing ---------------------------------------------------------- #

    def say(self, text: str = "") -> None:
        self.stdout.write(text + "\n")

    def onecmd(self, line: str) -> bool:
        if line.strip() and not self.use_rawinput:
            self.say(f"> {line.strip()}")
        try:
            return super().onecmd(line)
        except (DotMageError, LockedError, DecryptionError, ContentIntegrityError) as e:
            self.say(f"error: {e}")
        except (ValueError, IndexError) as e:
            self.say(f"usage error: {e}")
        return False

    def emptyline(self) -> bool:
        return False

    def default(self, line: str) -> bool:
        if line.lstrip().startswith("#"):
            return False
        self.say(f"unknown command: {line.split()[0]}")
        return False

    def _client(self) -> DotMage:
        if self.current is None:
            raise DotMageError("no active profile: run `init` first")
        return self.current

    def _add_profile(self, client: DotMage) -> None:
        self.profiles[client.name] = client
        self.current = client
        self.prompt = f"dotmage[{client.name}]> " if self.use_rawinput else ""

    def _user_id(self, name: str) -> str:
        for user in self._client().list_users()["users"]:
            if user["name"] == name:
                return user["id"]
        raise DotMageError(f"user '{name}' not found")

    def _device_id(self, prefix: str) -> str:
        matches = [d["id"] for d in self._client().list_devices() if d["id"].startswith(prefix)]
        if len(matches) != 1:
            raise DotMageError(f"device '{prefix}' not found or ambiguous")
        return matches[0]

    # -- account / profiles ------------------------------------------------ #

    def do_init(self, arg: str) -> None:
        """init [owner_name] — create the vault, its owner and the owner's first device."""
        owner = arg.strip() or "owner"
        result = self.api.init_account(owner)
        self.bootstrap_secret = result["bootstrap_secret"]
        self.say(f"vault created, owner '{owner}', bootstrap secret: {self.bootstrap_secret}")
        client = DotMage(self.api, f"{owner}-laptop")
        client.bootstrap(self.bootstrap_secret, crypto.generate_account_key())
        self._add_profile(client)
        self.say(f"device '{client.name}' enrolled ({_short(client.device_id)}) and selected")

    def do_profiles(self, arg: str) -> None:
        """profiles — list local profiles (enrolled devices)."""
        for name, client in self.profiles.items():
            mark = "*" if client is self.current else " "
            self.say(f" {mark} {name:<24} device {_short(client.device_id)}")

    def do_use(self, arg: str) -> None:
        """use <profile> — switch the acting device."""
        name = arg.strip()
        if name not in self.profiles:
            raise DotMageError(f"no profile '{name}'")
        self._add_profile(self.profiles[name])
        self.say(f"now acting as '{name}'")

    # -- apps / envs ------------------------------------------------------- #

    def do_app(self, arg: str) -> None:
        """app list | app create <name> | app delete <name>"""
        args = shlex.split(arg)
        client = self._client()
        if not args or args[0] == "list":
            apps = client.list_apps()
            if not apps:
                self.say("(no apps)")
            for app in apps:
                envs = ", ".join(f"{e['name']}@{e['latest_rev']}" for e in app["environments"])
                self.say(f"  {app['name']:<16} {envs or '(no envs)'}")
        elif args[0] == "create":
            app = client.create_app(args[1])
            self.say(f"app '{app['name']}' created")
        elif args[0] == "delete":
            client.delete_app(args[1])
            self.say(f"app '{args[1]}' deleted")
        else:
            raise ValueError("app list|create|delete")

    def do_env(self, arg: str) -> None:
        """env list <app> | env create <app> <env> | env delete <app> <env>"""
        args = shlex.split(arg)
        client = self._client()
        if args[0] == "list":
            for env in client.list_envs(args[1]):
                self.say(f"  {env['name']:<12} rev {env['latest_rev']}")
        elif args[0] == "create":
            env = client.create_env(args[1], args[2])
            self.say(f"env '{args[1]}/{env['name']}' created")
        elif args[0] == "delete":
            client.delete_env(args[1], args[2])
            self.say(f"env '{args[1]}/{args[2]}' deleted")
        else:
            raise ValueError("env list|create|delete")

    # -- secrets ----------------------------------------------------------- #

    def do_push(self, arg: str) -> None:
        """push <app> <env> [--base REV] KEY=VALUE ... — replace the whole env with these keys."""
        args = shlex.split(arg)
        base_rev = None
        if len(args) > 3 and args[2] == "--base":
            base_rev = int(args[3])
            del args[2:4]
        result = self._client().push(args[0], args[1], _pairs(args[2:]), base_rev=base_rev)
        self.say(f"pushed {args[0]}/{args[1]} rev {result['rev_number']}")

    def do_set(self, arg: str) -> None:
        """set <app> <env> KEY=VALUE ... — merge keys into the latest revision."""
        args = shlex.split(arg)
        result = self._client().set(args[0], args[1], _pairs(args[2:]))
        self.say(f"pushed {args[0]}/{args[1]} rev {result['rev_number']}")

    def do_unset(self, arg: str) -> None:
        """unset <app> <env> KEY ... — drop keys and push."""
        args = shlex.split(arg)
        result = self._client().unset(args[0], args[1], args[2:])
        self.say(f"pushed {args[0]}/{args[1]} rev {result['rev_number']}")

    def do_pull(self, arg: str) -> None:
        """pull <app> <env> [rev] — decrypt and print a revision as .env text."""
        args = shlex.split(arg)
        rev = args[2] if len(args) > 2 else "last"
        text = self._client().pull_text(args[0], args[1], rev)
        self.stdout.write(text if text else "(empty)\n")

    def do_history(self, arg: str) -> None:
        """history <app> <env> — list revisions, newest first."""
        args = shlex.split(arg)
        for r in self._client().list_revisions(args[0], args[1]):
            note = f" (rollback of {r['rollback_of']})" if r["rollback_of"] else ""
            self.say(
                f"  rev {r['rev_number']:<3} {r['created_at'][:19]}  "
                f"device {_short(r['device_id'])}  hash {_short(r['content_hash'])}{note}"
            )

    def do_rollback(self, arg: str) -> None:
        """rollback <app> <env> <rev> — copy an old revision on top as a new one."""
        args = shlex.split(arg)
        result = self._client().rollback(args[0], args[1], int(args[2]))
        self.say(f"rev {result['rev_number']} = copy of rev {result['copied_from']}")

    def do_diff(self, arg: str) -> None:
        """diff <app> <env> <rev_a> [rev_b] — per-key changes (values hidden)."""
        args = shlex.split(arg)
        b = args[3] if len(args) > 3 else "last"
        diff = self._client().diff(args[0], args[1], args[2], b)
        self.say(f"{diff['app']}:{diff['env']}  rev {diff['rev_a']} -> rev {diff['rev_b']}")
        symbol = {"added": "+", "removed": "-", "changed": "~"}
        for change in diff["changes"]:
            if change["kind"] != "unchanged":
                self.say(f"  {symbol[change['kind']]} {change['key']}")

    def do_status(self, arg: str) -> None:
        """status <app> <env> KEY=VALUE ... — is this local env in sync with the remote?"""
        args = shlex.split(arg)
        drift = self._client().status(args[0], args[1], _pairs(args[2:]))
        self.say(f"{drift['app']}/{drift['env']}: {drift['state']} (remote rev {drift['remote_rev']})")

    # -- devices ----------------------------------------------------------- #

    def do_device(self, arg: str) -> None:
        """device list | device add <name> | device ci <app> <env> [ttl] | device revoke <id>"""
        args = shlex.split(arg)
        client = self._client()
        if not args or args[0] == "list":
            for d in client.list_devices():
                state = "revoked" if d["revoked"] else "active"
                scope = f" scope={d['allowed_app']}/{d['allowed_env']}" if d["allowed_app"] else ""
                self.say(f"  {_short(d['id'])}  {d['name']:<24} {state}{scope}")
        elif args[0] == "add":
            token = client.gen_enroll_token(args[1], "1h")
            new_client = DotMage(self.api, args[1])
            new_client.enroll(token["token"], client.account_key, client.key_gen)
            self._add_profile(new_client)
            self.say(f"device '{args[1]}' enrolled ({_short(new_client.device_id)}) and selected")
        elif args[0] == "ci":
            ttl = args[3] if len(args) > 3 else "30d"
            creds = client.gen_ci_token(args[1], args[2], ttl)
            ci = DotMage(self.api, f"ci:{args[1]}/{args[2]}")
            ci.use_token(creds["device_token"])
            ci.device_id = creds["device_id"]
            ci._session.set_key(client.account_key, client.key_gen)
            self.profiles[ci.name] = ci
            self.say(f"CI profile '{ci.name}' created (use it with `use {ci.name}`)")
        elif args[0] == "revoke":
            device_id = self._device_id(args[1])
            client.revoke_device(device_id)
            self.say(f"device {_short(device_id)} revoked")
        else:
            raise ValueError("device list|add|ci|revoke")

    # -- team -------------------------------------------------------------- #

    def do_user(self, arg: str) -> None:
        """user list | user invite <name> [role] [ttl] | user join <name> <device>
        | user join <invitation> <secret> <device> | user role <name> <role> | user remove <name>"""
        args = shlex.split(arg)
        client = self._client()
        if not args or args[0] == "list":
            data = client.list_users()
            for u in data["users"]:
                self.say(f"  {u['name']:<12} {u['role']:<7} {u['status']:<8} key gen {u['key_gen']}")
            for i in data["invitations"]:
                self.say(f"  {i['name']:<12} {i['role']:<7} invitation {i['status']} ({_short(i['id'])})")
        elif args[0] == "invite":
            role = args[2] if len(args) > 2 else "editor"
            ttl = args[3] if len(args) > 3 else "7d"
            result = client.invite(args[1], role, ttl)
            self.invitations[args[1]] = (result["invitation_id"], result["redeem_secret"])
            self.say(f"invitation {_short(result['invitation_id'])} for {args[1]}, "
                     f"secret {result['redeem_secret']}")
        elif args[0] == "join":
            if len(args) == 3:
                if args[1] not in self.invitations:
                    raise DotMageError(f"no invitation for '{args[1]}' in this console")
                invitation_id, secret = self.invitations[args[1]]
                device_name = args[2]
            else:
                invitation_id, secret, device_name = args[1], args[2], args[3]
            new_client = DotMage(self.api, device_name)
            new_client.join(invitation_id, secret)
            self._add_profile(new_client)
            self.say(f"joined the team, device '{device_name}' enrolled and selected")
        elif args[0] == "role":
            result = client.change_role(self._user_id(args[1]), args[2])
            self.say(f"{result['name']} is now {result['role']}")
        elif args[0] == "remove":
            result = client.remove_user(self._user_id(args[1]))
            self.say(
                f"{result['name']} removed, {result['devices_revoked']} device(s) revoked; "
                "rotate the key now"
            )
        else:
            raise ValueError("user list|invite|join|role|remove")

    # -- rotation / audit -------------------------------------------------- #

    def do_rotate(self, arg: str) -> None:
        """rotate | rotate status — re-encrypt everything under a new account key."""
        client = self._client()
        if arg.strip() == "status":
            status = client.api.rotate_status(client.device_token)
            self.say(f"in progress: {status['in_progress']}, current gen {status['current_key_gen']}")
            return
        result = client.rotate()
        self.say(f"key rotated to gen {result['current_key_gen']}, {result['rewritten']} blob(s) re-encrypted")

    def do_audit(self, arg: str) -> None:
        """audit [app] [env] [limit] — newest events first."""
        args = shlex.split(arg)
        app = args[0] if len(args) > 0 and args[0] != "-" else None
        env = args[1] if len(args) > 1 and args[1] != "-" else None
        limit = int(args[2]) if len(args) > 2 else 20
        for e in self._client().audit(app, env, limit):
            where = "/".join(x for x in (e["app_name"], e["env_name"]) if x)
            rev = f" rev {e['rev_number']}" if e["rev_number"] else ""
            self.say(f"  {e['at'][11:19]}  {e['user'] or '-':<8} {e['action']:<20} {where}{rev}")

    def do_quit(self, arg: str) -> bool:
        """quit — exit (all data is lost: it only lives in memory)."""
        return True

    do_exit = do_quit
    do_EOF = do_quit


def main() -> None:
    Console(stdin=sys.stdin).cmdloop()


if __name__ == "__main__":
    main()
