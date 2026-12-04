class WebcamProError(Exception):
    pass


class CameraNotFoundError(WebcamProError):
    pass


class CameraOpenError(WebcamProError):
    pass


class FrameReadError(WebcamProError):
    pass


class VirtualCamDriverError(WebcamProError):
    pass


class VirtualCamSendError(WebcamProError):
    pass


class InvalidPresetError(WebcamProError):
    pass


class PresetNotFoundError(WebcamProError):
    pass


class ModelLoadError(WebcamProError):
    pass


class BackgroundImageError(WebcamProError):
    pass
