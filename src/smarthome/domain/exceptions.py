"""Domain'e özgü hata tipleri.

Tüm hatalar ``SmartHomeError`` sınıfından türer; böylece sunum katmanı
tek bir noktada yakalayıp uygun HTTP koduna çevirebilir.
"""


class SmartHomeError(Exception):
    """Tüm domain hatalarının kökü."""

    code = "SMART_HOME_ERROR"


class DeviceNotFoundError(SmartHomeError):
    code = "DEVICE_NOT_FOUND"

    def __init__(self, device_id: str):
        super().__init__(f"Cihaz bulunamadı: {device_id}")
        self.device_id = device_id


class RoomNotFoundError(SmartHomeError):
    code = "ROOM_NOT_FOUND"

    def __init__(self, room_id: str):
        super().__init__(f"Oda bulunamadı: {room_id}")
        self.room_id = room_id


class DeviceOfflineError(SmartHomeError):
    code = "DEVICE_OFFLINE"

    def __init__(self, device_id: str):
        super().__init__(f"Cihaz çevrimdışı: {device_id}")
        self.device_id = device_id


class InvalidAttributeError(SmartHomeError):
    code = "INVALID_ATTRIBUTE"


class InvalidValueError(SmartHomeError):
    code = "INVALID_VALUE"


class ReadOnlyAttributeError(SmartHomeError):
    code = "READ_ONLY_ATTRIBUTE"


class SecurityError(SmartHomeError):
    code = "SECURITY_ERROR"


class InvalidPinError(SecurityError):
    code = "INVALID_PIN"


class SecurityLockedOutError(SecurityError):
    code = "SECURITY_LOCKED_OUT"


class InvalidTransitionError(SecurityError):
    code = "INVALID_TRANSITION"


class PermissionDeniedError(SmartHomeError):
    code = "PERMISSION_DENIED"


class AuthenticationError(SmartHomeError):
    code = "AUTHENTICATION_FAILED"


class RateLimitedError(SmartHomeError):
    code = "RATE_LIMITED"

    def __init__(self, message: str, retry_after: int):
        super().__init__(message)
        self.retry_after = retry_after


class NothingToUndoError(SmartHomeError):
    code = "NOTHING_TO_UNDO"


class NothingToRedoError(SmartHomeError):
    code = "NOTHING_TO_REDO"


class VersionConflictError(SmartHomeError):
    """İstemcinin gördüğü sürüm eskimiş: cihaz bu arada başka biri tarafından değişti."""

    code = "VERSION_CONFLICT"

    def __init__(self, device_id: str, expected: int, actual: int):
        super().__init__(
            f"{device_id} siz görüntüledikten sonra değişti (beklenen sürüm {expected}, güncel {actual}). "
            "Güncel durumu yükleyip tekrar deneyin."
        )
        self.device_id, self.expected, self.actual = device_id, expected, actual


class UndoConflictError(SmartHomeError):
    """Geri alınmak istenen değer bu arada başka biri tarafından değiştirilmiş."""

    code = "UNDO_CONFLICT"


class RuleNotFoundError(SmartHomeError):
    code = "RULE_NOT_FOUND"


class SceneNotFoundError(SmartHomeError):
    code = "SCENE_NOT_FOUND"


class UnknownDeviceTypeError(SmartHomeError):
    code = "UNKNOWN_DEVICE_TYPE"


class ResidentNotFoundError(SmartHomeError):
    code = "RESIDENT_NOT_FOUND"
