import hashlib
import hmac
import secrets


PBKDF2_ITERATIONS = 600_000
PASSWORD_SCHEME = "pbkdf2_sha256"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return f"{PASSWORD_SCHEME}${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> tuple[bool, bool]:
    """Return whether the password matches and whether its stored hash is legacy."""
    if stored_hash.startswith(f"{PASSWORD_SCHEME}$"):
        try:
            scheme, iteration_text, salt_hex, digest_hex = stored_hash.split("$", 3)
            iterations = int(iteration_text)
            if scheme != PASSWORD_SCHEME or iterations < 1:
                return False, False
            actual = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                bytes.fromhex(salt_hex),
                iterations,
            ).hex()
        except (ValueError, TypeError):
            return False, False
        return hmac.compare_digest(actual, digest_hex), False

    if len(stored_hash) == 64:
        legacy_digest = hashlib.sha256(password.encode("utf-8")).hexdigest()
        if hmac.compare_digest(legacy_digest, stored_hash):
            return True, True
    return False, False
