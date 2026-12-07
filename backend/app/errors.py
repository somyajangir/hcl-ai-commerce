"""Small business errors. Services raise these; one handler in main.py turns them into JSON + HTTP status."""


class AppError(Exception):
    status_code = 400
    code = "ERROR"

    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class NotFound(AppError):
    status_code = 404
    code = "NOT_FOUND"


class Forbidden(AppError):
    status_code = 403
    code = "FORBIDDEN"


class Unauthorized(AppError):
    status_code = 401
    code = "UNAUTHORIZED"


class BusinessRuleError(AppError):
    status_code = 422
    code = "RULE_VIOLATION"


class Conflict(AppError):
    status_code = 409
    code = "CONFLICT"


class TooManyRequests(AppError):
    status_code = 429
    code = "AI_LIMIT_REACHED"
