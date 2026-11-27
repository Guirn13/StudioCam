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
