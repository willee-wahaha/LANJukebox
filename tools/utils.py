import re
from typing import Any

from flask import abort

from tools.util_classes import Song, Task
from tools.playcontroller import playcontroller, TaskBusyError


def remove_invalid_chars(inp: str) -> str:
    """
    Remove invalid char from string.
    """
    invalid_chars = r'[<>:"/\\|?*]'
    
    return re.sub(invalid_chars, '', inp)


def song_dict2class(s_dict: dict) -> Song:
    return Song(
        song_id = s_dict["id"],
        title = s_dict["title"],
        file_path = s_dict["file path"],
        album = s_dict["album"],
        albumid = s_dict["albumid"],
        albumartist = s_dict["albumartist"],
        artist = s_dict["artist"],
        discnumber = s_dict["discnumber"],
        tracknumber = s_dict["tracknumber"],
        duration = s_dict["duration"],
        channels = s_dict["channels"],
        year = s_dict["year"],
        thumbnail = s_dict["thumbnail"],
    )


def song_class2dict(s_class: Song) -> dict[str, str | int | None]:
    return {
        'id': s_class.song_id,
        'title': s_class.title,
        'file path': s_class.file_path,
        'album': s_class.album,
        'albumid': s_class.albumid,
        'albumartist': s_class.albumartist,
        'artist': s_class.artist,
        'discnumber': s_class.discnumber,
        'tracknumber': s_class.tracknumber,
        'duration': s_class.duration,
        'channels': s_class.channels,
        'year': s_class.year,
        'thumbnail': s_class.thumbnail
    }


def song_class2dict_samll(s_class: Song) -> dict[str, str | int | None]:
    return {
        "id": s_class.song_id,
        "title": s_class.title,
        "artist": s_class.artist,
        "album": s_class.album,
        "album_id": s_class.album,
        "tracknumber": s_class.tracknumber,
        "discnumber": s_class.discnumber,
        "duration": s_class.duration,
        "cover": s_class.thumbnail
    }


def int_check(
        inp: Any,
        default: int = -1
    ) -> int:
    try:
        i = int(inp)
    except:
        i = default

    return i


def put_tasks(tasks: list[Task]) -> None:
    try:
        playcontroller.put_task(tasks)
        tasks[-1].end.wait()
    except TaskBusyError:
        abort(503)
    except:
        abort(500)
