from models import Role


# Public profile responses encode the database role as a number.
ROLE_NUMBERS = {
    Role.USER: 0,
    Role.WRITER: 1,
    Role.APPROVER: 2,
    Role.ADMIN: 3,
}
