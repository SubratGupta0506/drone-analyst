from dataclasses import dataclass
from typing import Optional


@dataclass
class Frame:
    """Represents a single drone video frame with telemetry and description."""
    frame_id: int
    time: str           # "HH:MM" format
    minutes: int        # minutes since midnight for easy sorting/comparison
    location: str
    altitude_m: float
    x: float
    y: float
    description: str


@dataclass
class DetectedObject:
    """An object detected in a frame description."""
    type: str           # person, truck, van, car, sedan
    color: Optional[str] = None
    make: Optional[str] = None
    activity: Optional[str] = None


@dataclass
class Alert:
    """An alert raised when a rule matches."""
    frame_id: int
    time: str
    location: str
    rule: str           # e.g., "R-A", "R-B"
    severity: str       # HIGH, MEDIUM, LOW
    message: str