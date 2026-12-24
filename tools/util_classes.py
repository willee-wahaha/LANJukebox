import threading
from collections.abc import Callable
from dataclasses import dataclass, field

@dataclass
class Song:
    song_id: str
    title: str
    file_path: str
    album: str
    albumid: str
    albumartist: str
    artist: str
    discnumber: str
    tracknumber: str
    duration: int
    channels: int
    year: str
    thumbnail: str | None

@dataclass
class Album:
    name: str
    artist: str
    songs: list[str]
    count: int

@dataclass
class Task:
    action: Callable
    param: list | None = None
    end: threading.Event = field(default_factory=threading.Event)

@dataclass
class Device:
    name: str
    is_default: bool
    default_samplerate: int
    max_output_channels: int
    api: str
