from enum import StrEnum


class Role(StrEnum):
    USER = "User"
    WRITER = "Writer"
    APPROVER = "Approver"
    ADMIN = "Admin"
