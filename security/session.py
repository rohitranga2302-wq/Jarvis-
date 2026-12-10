class SecuritySession:
    def __init__(self):
        self.role = "guest"

    def authenticate(self, phrase):
        from security.auth import verify_passphrase

        if verify_passphrase(phrase):
            self.role = "owner"
            return True

        return False

    def logout(self):
        self.role = "guest"

    def get_role(self):
        return self.role
