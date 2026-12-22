import logging
import re
from pathlib import Path
from typing import Any, cast

import mutagen
import yt_dlp
from mutagen.flac import FLAC
from mutagen.id3 import ID3
from thefuzz import fuzz

import config
from tools.util_classes import Song, Album
from tools import rw_file, utils

main_logger = logging.getLogger('main')

albums: dict[str, Album] = {}
"""{
    "album id": {'album name', 'albumartist', ['song id', ...]}
    ...
}"""

songs: dict[str, Song] = {}
"""{
    "id": {'id', 'title', 'file path', 'album', 'albumartist', 'artist', 'discnumber', 'tracknumber', 'duration', 'year'},
    ...
}"""

def get_album_id(name: str, albumartist: str, test_id: str | None = None) -> str | None:
    if name == "Unknown":
        albumartist = "Unknown"

    if test_id and test_id in albums.keys():
        album = albums[test_id]
        if album.name == name and album.artist == albumartist:
            return test_id

    for key, album in albums.items():
        if album.name == name and album.artist == albumartist:
            return key

    return None


def convert_songs2class(inp: dict[str, dict[str, str | int]]):
    global songs
    for key, val in inp.items():
        songs[key] = utils.song_dict2class(val)


def convert_songs2dict() -> dict:
    song_dict = {}
    for key, song in songs.items():
        song_dict[key] = utils.song_class2dict(song)

    return song_dict


def convert_albums2dict() -> dict:
    output = {}
    for key, album in albums.items():
        output[key] = {
            'name': album.name,
            'albumartist': album.artist,
            'songs': album.songs,
            'count': album.count
        }

    return output


def convert_albums2class(inp: dict):
    global albums

    for key, val in inp.items():
        name = val.get("name", "Unknown")
        artist = val.get("albumartist", "Unknown")
        if name == "Unknown":
            artist = "Unknown"
        songs = val.get("songs", [])
        count = val.get("count", 0)

        albums[key] = Album(
            name=name,
            artist=artist,
            songs=songs,
            count=count
        )


def build_music_list(reload: bool = False) -> None:
    global songs, albums

    main_logger.info("Read music index...")

    songs.clear()
    albums.clear()

    if not reload:
        albums_dict = rw_file.json_file_read('albums.json') 
        convert_albums2class(albums_dict)
        songs_dict = rw_file.json_file_read('songs.json')
        convert_songs2class(songs_dict)
        if len(albums) > 0 and len(songs) > 0:
            return

    main_logger.info("Music index not exist, start rebuilding...")

    music_folder: list[Path] = []
    for dir in config.MUSIC_DIR:
        music_folder += list(dir.glob('**/*.*'))
    musics = [
        f for f in music_folder
        if f.is_file() and f.suffix in config.SUPPORTED_EXTENSIONS
    ]

    scan_music(musics)

    for key in albums.keys():
        # key: 1. discnumber -> 2. tracknumber
        albums[key].songs = sorted(
            albums[key].songs,
            key=lambda x: (
                utils.int_check(songs[x].discnumber),
                utils.int_check(songs[x].tracknumber)
            )
        )

    albums_dict = convert_albums2dict()
    songs_dict = convert_songs2dict()

    rw_file.json_file_write('albums.json', albums_dict)
    rw_file.json_file_write('songs.json', songs_dict)

    main_logger.info("Build Complete")


def scan_music(musics: list[Path]):
    """
    Scan input files' tags.
    """
    global songs

    main_logger.info("Scan musics...")

    count = 0
    albumid = None

    for f in musics:
        try:
            audio = mutagen.File(f, easy=True)
        except:
            audio = None

        if audio is None:
            continue

        album = audio.get("album", ["Unknown"])[0]

        title = audio.get("title", [f.stem])[0]

        album_artist = audio.get("albumartist", ["Unknown"])[0]
        artist = audio.get("artist", ["Unknown"])[0]

        year = audio.get("year", ["Unknown"])[0]
        if year == "Unknown":
            year = audio.get("date", ["Unknown"])[0]
            if year != "Unknown":
                year = year.split('-')[0]


        disknum = re.sub(r"\D", "?", audio.get("discnumber", ["0"])[0]).split("?")[0]
        tracknum = re.sub(r"\D", "?", audio.get("tracknumber", ["0"])[0]).split("?")[0]

        duration = int(audio.info.length)

        albumid = get_album_id(
            name=album,
            albumartist=album_artist,
            test_id=albumid
        )
        if albumid is None:
            albumid = f"{len(albums):09}"
            albums[albumid] = Album(
                name=album,
                artist=album_artist,
                songs=[],
                count=0
            )

        song_id = f"{count:09}"
        count += 1

        song = Song(
            id=song_id,
            title=title,
            file_path=str(f),
            album=album,
            albumid=albumid,
            albumartist=album_artist,
            artist=artist,
            discnumber=disknum,
            tracknumber=tracknum,
            duration=duration,
            year=year,
            thumbnail=None
        )

        albums[albumid].songs.append(song_id)
        albums[albumid].count += 1
        songs[song_id] = song

        if album == "Unknown":
            continue

        image_path = (config.DATA_STORE_DIR / '.thumbnail' / f'{utils.remove_invalid_chars(album + album_artist)}.jpg')

        if not (config.DATA_STORE_DIR / '.thumbnail').exists():
                (config.DATA_STORE_DIR / '.thumbnail').mkdir()

        has_thumb = False
        if image_path.exists():
            has_thumb = True
        # For FLAC files (FLAC tags)
        elif isinstance(audio, FLAC):
            if audio.pictures:
                thumbnail = str(image_path)
                # Save the album art
                with open(thumbnail, "wb") as img_file:
                    img_file.write(audio.pictures[0].data)

                has_thumb = True
        # For MP3 files (ID3 tags)
        elif audio.tags is not None:
            tags = ID3(f)
            apic = tags.get("APIC:")
            if apic is not None:
                thumbnail = str(image_path)
                with open(thumbnail, "wb") as img_file:
                    img_file.write(apic.data)

                has_thumb = True

        if has_thumb:
            songs[song_id].thumbnail = f"/api/covers/{albumid}"


def search(inp: str) -> list[dict]:
    """
    Search Songs by title and artists.
    Return a list of Song.
    """
    results = []

    if len(inp) <= 0:
        return results
    
    for song in songs.values():
        ok1 = fuzz.partial_token_sort_ratio(inp, song.title) >= 90
        ok2 = fuzz.partial_token_sort_ratio(inp, song.artist) >= 90

        if ok1 or ok2:
            song_d = utils.song_class2dict_samll(song)
            song_d["priority"] = int(ok1)
            results.append(song_d)

    results = sorted(results, key=lambda x: -x['priority'])

    return results


def search_youtube(inp: str) -> Song | None:
    """
    search title or url from Youtube.
    Return `None` if not found.
    """
    regex = re.compile(
        "http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*(),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+")

    if re.search(regex, inp):
        result = regex.search(inp)
        if result is None:
            return None
        url = result.group(0)

        if not ("https://www.youtu" in url or "https://youtu.be" in url):
            return None
        
        if "playlist?list=" in url:
            return None
    else:

        options= {
            'format': 'bestaudio/best',
            'default_search': 'auto',
            'noplaylist': True,
            "cookiefile": config.COOKIE_PATH
        }

        with yt_dlp.YoutubeDL(cast(Any, options)) as ydl:
            r = ydl.extract_info(inp, download=False)

        if r is None:
            return None

        videocode = r.get('entries')
        videocode = next(iter(videocode), None) if videocode else None
        if videocode is None:
            return None

        url = f"https://www.youtube.com/watch?v={videocode['id']}"

    options = {
        'format': 'bestaudio',
        'title': True,
        "cookiefile": config.COOKIE_PATH
    }

    with yt_dlp.YoutubeDL(cast(Any, options)) as ydl:
        r = ydl.extract_info(url, download=False)
    if r is None:
        return None

    base_url = str(r.get('url', ""))
    duration = utils.int_check(r.get('duration'), 0)

    thumbnail = r.get('thumbnails')
    thumbnail = next(iter(thumbnail), None) if thumbnail else None
    thumbnail = thumbnail['url'] if thumbnail else None

    return Song(
        id="yt",
        title=str(r.get('title', "Unknown")),
        file_path=base_url,
        album="Unknown",
        albumid="Unknown",
        albumartist="Unknown",
        artist=str(r.get('uploader', "Unkown")),
        discnumber="Unkown",
        tracknumber="Unkown",
        duration=duration,
        year="Unkown",
        thumbnail=thumbnail
    )
