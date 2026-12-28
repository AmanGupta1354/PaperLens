class ApiError(Exception):
    """An error whose message is written for the user."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message

    def body(self) -> dict:
        return {"detail": {"code": self.code, "message": self.message}}
