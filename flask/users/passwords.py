from pwdlib import PasswordHash


# pwdlib uses Argon2 for its recommended password hasher.
_password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)
