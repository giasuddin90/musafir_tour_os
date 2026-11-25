"""Domain errors with a stable `code` used by views and JSON endpoints (contracts/ajax.md)."""


class DomainError(Exception):
    """A business rule refused the action. `code` is stable; `message` is shown to the user."""

    status_code = 400

    def __init__(self, code: str, message: str = "", status_code: int | None = None) -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code.replace("_", " ").capitalize()
        if status_code is not None:
            self.status_code = status_code

    def as_dict(self) -> dict[str, dict[str, str]]:
        """Return the JSON error body used by every endpoint."""
        return {"error": {"code": self.code, "message": self.message}}
