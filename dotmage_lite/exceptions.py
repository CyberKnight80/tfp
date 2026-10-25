"""Domain errors (ported from src/core/auth/exceptions.py; HTTP codes kept as `code`)."""

from __future__ import annotations


class DotMageError(Exception):
    code: int = 500
    message: str = "Internal error"

    def __init__(self, message: str | None = None) -> None:
        if message is not None:
            self.message = message
        super().__init__(self.message)


class NotAuthenticatedError(DotMageError):
    code = 401
    message = "Not authenticated: run `login` or `use` first"


class InvalidTokenError(DotMageError):
    code = 401
    message = "Invalid device token"


class DeviceRevokedError(DotMageError):
    code = 401
    message = "Device has been revoked"


class TokenExpiredError(DotMageError):
    code = 401
    message = "Device token expired"


class InvalidEnrollmentTokenError(DotMageError):
    code = 401
    message = "Invalid enrollment token"


class EnrollmentTokenRevokedError(DotMageError):
    code = 401
    message = "Enrollment token already used"


class EnrollmentTokenExpiredError(DotMageError):
    code = 401
    message = "Enrollment token expired"


class AccountExistsError(DotMageError):
    code = 409
    message = "Account already initialized"


class InvalidBootstrapError(DotMageError):
    code = 403
    message = "Invalid bootstrap secret"


class AccountNotFoundError(DotMageError):
    code = 404
    message = "Account not initialized: run `init` first"


class AppExistsError(DotMageError):
    code = 409

    def __init__(self, name: str) -> None:
        super().__init__(f"App '{name}' already exists")


class AppNotFoundError(DotMageError):
    code = 404

    def __init__(self, name: str) -> None:
        super().__init__(f"App '{name}' not found")


class EnvExistsError(DotMageError):
    code = 409

    def __init__(self, name: str) -> None:
        super().__init__(f"Environment '{name}' already exists")


class EnvNotFoundError(DotMageError):
    code = 404

    def __init__(self, name: str) -> None:
        super().__init__(f"Environment '{name}' not found")


class AppOrEnvNotFoundError(DotMageError):
    code = 404
    message = "App or environment not found"


class RevisionConflictError(DotMageError):
    code = 409

    def __init__(self, server_rev: int, parent_rev: int) -> None:
        self.server_rev = server_rev
        self.parent_rev = parent_rev
        super().__init__(
            f"Conflict: server is at rev {server_rev}, you pushed on top of rev {parent_rev}"
        )


class BadRevisionError(DotMageError):
    code = 400

    def __init__(self, rev: str) -> None:
        super().__init__(f"Bad revision '{rev}': expected a number or 'last'")


class RevisionNotFoundError(DotMageError):
    code = 404

    def __init__(self, rev: int | str = 0) -> None:
        super().__init__(f"Revision {rev} not found" if rev else "No revisions yet")


class RotationInProgressError(DotMageError):
    code = 409
    message = "Key rotation in progress: writes are refused until it completes"


class RotationConflictError(DotMageError):
    code = 409

    def __init__(self, detail: str) -> None:
        super().__init__(f"Rotation conflict: {detail}")


class RotationNotActiveError(DotMageError):
    code = 405
    message = "No key rotation in progress"


class RotationIncompleteError(DotMageError):
    code = 409

    def __init__(self, stale: int) -> None:
        self.stale = stale
        super().__init__(f"Rotation incomplete: {stale} revision(s) still use the old key")


class DeviceNotFoundError(DotMageError):
    code = 404
    message = "Device not found"


class DeviceScopeError(DotMageError):
    code = 403
    message = "This device token is scoped to another app/env"


class NotAnOwnerError(DotMageError):
    code = 403
    message = "Only an owner can do this"


class RoleForbiddenError(DotMageError):
    code = 403
    message = "Viewers are read-only"


class UserExistsError(DotMageError):
    code = 409

    def __init__(self, name: str) -> None:
        super().__init__(f"User '{name}' already exists")


class UserNotFoundError(DotMageError):
    code = 404
    message = "User not found"


class LastOwnerError(DotMageError):
    code = 409
    message = "Cannot demote or remove the last active owner"


class InvitationInvalidError(DotMageError):
    code = 403
    message = "Invitation is invalid, expired or already used"
