"""Short, human-friendly join codes."""

import secrets

# Uppercase letters and digits without the look-alikes 0/O and 1/I.
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LENGTH = 6


def generate_join_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))


def normalize_join_code(code: str) -> str:
    """Accept what people actually type: lowercase, spaces, a stray dash."""
    return code.strip().upper().replace(" ", "").replace("-", "")


def is_valid_join_code(code: str) -> bool:
    return len(code) == LENGTH and all(c in ALPHABET for c in code)
