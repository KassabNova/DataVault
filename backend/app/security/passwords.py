"""Password hashing and policy (E0 R3.1)."""
import bcrypt

MIN_LENGTH = 10


class WeakPassword(ValueError):
    pass


def check_policy(password: str) -> None:
    if len(password) < MIN_LENGTH:
        raise WeakPassword(f"la contraseña debe tener al menos {MIN_LENGTH} caracteres")
    if len(password.encode()) > 72:
        raise WeakPassword("la contraseña es demasiado larga (máximo 72 bytes)")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


# Spent on unknown emails so a failed login takes the same time either way.
_DUMMY = hash_password("timing-equaliser-0000")


def burn_time(password: str) -> None:
    verify_password(password, _DUMMY)
