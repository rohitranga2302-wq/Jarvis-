ROLES = {"OWNER": "owner", "GUEST": "guest"}

GUEST_PERMISSIONS = {
    "chat",
    "time",
    "status",
    "help",
    "remember",
    "memory",
    "tool",
    "tools",
}


def check_permission(role, action):
    role = role.lower()
    action = action.lower()

    if role == ROLES["OWNER"]:
        return True

    if role == ROLES["GUEST"]:
        return action in GUEST_PERMISSIONS

    return False
