import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Optional

@dataclass
class Song:
    id: str
    title: str
    file_path: str
    album: str
    albumid: str
    albumartist: str
    artist: str
    discnumber: str
    tracknumber: str
    duration: int
    year: str
    thumbnail: Optional[str]

@dataclass
class Task:
    action: Callable
    param: Optional[list] = None
    end: threading.Event = field(default_factory=threading.Event)

@dataclass
class Device:
    name: str
    is_default: bool
    default_samplerate: int
    max_output_channels: int
    api: str
