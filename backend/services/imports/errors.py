"""Грешки при проверка и четене на файлове за импорт."""


class ImportFileError(Exception):
    """
    Файлът не може да се приеме. message е преводим текст за потребителя
    (без технически детайли), code — машинно четим код за frontend.
    """

    def __init__(self, message, code: str = "invalid_file"):
        super().__init__(str(message))
        self.message = message
        self.code = code
