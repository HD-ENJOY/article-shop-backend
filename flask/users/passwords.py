from pwdlib import PasswordHash


# pwdlib uses Argon2 for its recommended password hasher.
_password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    # pwdlib reads the salt and Argon2 parameters from the stored hash.
    return _password_hasher.verify(password, hashed_password)
