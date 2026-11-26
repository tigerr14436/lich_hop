class DomainError(Exception):
    """Lỗi nghiệp vụ: được main.py đổi thành phản hồi JSON {"detail": ...}."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
