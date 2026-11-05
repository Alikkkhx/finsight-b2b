"""Fixed safe errors, without credentials or driver details."""


class SessionError(RuntimeError):
    def __init__(self):
        super().__init__("Session operation failed")


class SessionDenied(SessionError):
    def __init__(self):
        RuntimeError.__init__(self, "Session denied")
