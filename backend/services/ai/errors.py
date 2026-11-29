"""Грешки на AI слоя. code е стабилен ключ (за превод във frontend и за AIAnalysis.error_code)."""


class AIError(Exception):
    code = "ai_error"

    def __init__(self, message: str = "", *, details=None):
        super().__init__(message or self.code)
        self.details = details
        # Записът в AIAnalysis за неуспешния опит (ако е създаден).
        self.analysis = None


class AIConfigurationError(AIError):
    """Липсва или е грешна настройка (ключ, модел, доставчик)."""

    code = "ai_not_configured"


class AIRateLimitExceeded(AIError):
    code = "ai_rate_limited"

    def __init__(self, message: str = "", *, retry_after: int, scope: str):
        super().__init__(message, details={"scope": scope, "retry_after": retry_after})
        self.retry_after = retry_after
        self.scope = scope


class AIProviderError(AIError):
    """Мрежова грешка, таймаут или грешка от доставчика."""

    code = "ai_provider_error"


class AIInvalidResponse(AIError):
    """Отговорът не е валиден JSON или не отговаря на схемата."""

    code = "ai_invalid_response"


class AIUngroundedResponse(AIError):
    """Моделът е използвал показатели или числа, които не са му подадени."""

    code = "ai_ungrounded_response"
