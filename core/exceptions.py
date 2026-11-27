"""Domain exceptions for WebcamPro."""


class WebcamProError(Exception):
    """Base exception for all WebcamPro domain errors."""


class CameraNotFoundError(WebcamProError):
    """Raised when no usable camera device is detected."""


class CameraOpenError(WebcamProError):
    """Raised when a camera device cannot be opened or configured."""


class FrameReadError(WebcamProError):
    """Raised when reading a frame from an active camera fails."""


class VirtualCamDriverError(WebcamProError):
    """Raised when the virtual camera driver (e.g., OBS Virtual Camera) is unavailable."""


class VirtualCamSendError(WebcamProError):
    """Raised when sending a frame to an active virtual camera fails."""


class InvalidPresetError(WebcamProError):
    """Raised when a preset JSON file is malformed or contains invalid values."""


class PresetNotFoundError(WebcamProError):
    """Raised when a requested preset does not exist in the repository."""


class ModelLoadError(WebcamProError):
    """Raised when an AI vision model file cannot be found or initialized."""


class BackgroundImageError(WebcamProError):
    """Raised when a user-selected virtual background image cannot be loaded."""
