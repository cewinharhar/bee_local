from app.schemas.device import (
    DeviceConnectRequest,
    DeviceInfoResponse,
    DeviceScanResponse,
    DeviceStatusResponse,
)
from app.schemas.recording import (
    RecordingCreate,
    RecordingPublic,
    RecordingsPublic,
    RecordingUpdate,
)
from app.schemas.transcript import (
    TranscriptCreate,
    TranscriptPublic,
    TranscriptsPublic,
    TranscriptSegment,
)

__all__ = [
    # Device
    "DeviceConnectRequest",
    "DeviceInfoResponse",
    "DeviceScanResponse",
    "DeviceStatusResponse",
    # Recording
    "RecordingCreate",
    "RecordingPublic",
    "RecordingsPublic",
    "RecordingUpdate",
    # Transcript
    "TranscriptCreate",
    "TranscriptPublic",
    "TranscriptsPublic",
    "TranscriptSegment",
]
