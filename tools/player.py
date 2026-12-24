import logging
import threading
from queue import Queue, Empty

import numpy as np
import sounddevice as sd

from tools.util_classes import Song, Device
from tools.decoder import AudioDecoder
from tools.playqueue import playqueue

player_logger = logging.getLogger('player')


devices: dict[int, Device] = {}
def get_devices():
    devices.clear()
    all_devices = sd.query_devices()
    for api in sd.query_hostapis():
        devices.update({
            all_devices[d]["index"] : Device(
                name=f"{api["name"]}: {all_devices[d]["name"]}",
                is_default=all_devices[d]["index"] == api["default_output_device"],
                default_samplerate=int(all_devices[d]["default_samplerate"]),
                max_output_channels=all_devices[d]["max_output_channels"],
                api=api["name"]
            )
            for d in api["devices"] if all_devices[d]["max_output_channels"] > 0
        })
get_devices()


class AudioPlayer:

    def __init__(
        self,
        device: int,
        sample_rate: int = 44100,
        channels: int = 2,
        max_sec: int = 600
    ) -> None:

        self.device: int = device
        self.sample_rate: int = sample_rate
        self.channels: int = channels
        self.frame: int = 0
        self.set_frame()

        self.decoder = AudioDecoder(
            sample_rate,
            channels
        )

        self._audio_queue: Queue[np.ndarray] | None = None
        self._audio_list: list[np.ndarray] | None = None

        # Play position, a.k.a. index of audio_queue
        self.position: int = 0

        self.volume: float = 1.0

        self.paused: bool = False
        self.running: bool = False
        self.eof: bool = False

        self.lock = threading.Lock()
        self.song_finished = threading.Event()
        self.decode_finished = threading.Event()
        self.decode_stop = threading.Event()
        self.manager_stop = threading.Event()

        self.manager = threading.Thread(
            target=self._playback_manager,
            daemon=True
        )
        self.manager.start()

        self.stream: sd.OutputStream | None = None
        self.decode_thread: threading.Thread | None = None

        # 0 for local, 1 for yt
        self.mode: int = 0

        self.max_sec: int = max_sec
        self.max_len: int = 0
        self.set_max_len()

    def reset_queue(self) -> None:
        self._audio_queue = None
        self._audio_list = None

    def set_frame(self) -> None:
        self.frame = int(self.sample_rate / 100)

    def set_max_len(self) -> None:
        self.max_len = int(self.max_sec * self.sample_rate / self.frame)

    # -------------------------
    # Decode
    # -------------------------

    def _decode_worker(self) -> None:

        datas = self.decoder.get_cache()
        if datas is not None:
            with self.lock:
                self.mode = 0
                self._audio_list = datas
                self.eof = True
            self.decoder.close()
            return

        self._audio_list = []

        if self.mode == 1:
            self._yt_worker()
        else:
            self._local_worker()

        if self.eof and self._audio_list is not None and len(self._audio_list) < self.max_len:
            self.decoder.put_cache(self._audio_list)

        self.decoder.close()

    def _local_worker(self) -> None:
        while not self.decode_stop.is_set():

            data = self.decoder.read(self.frame)

            if data is None:
                self.eof = True
                player_logger.info("Decode Complete!")
                break

            with self.lock:
                if self._audio_list is None:
                    break

                self._audio_list.append(data)

    def _yt_worker(self) -> None:
        self._audio_queue = Queue(maxsize=self.max_len)
        while not self.decode_stop.is_set():

            if self._audio_queue.full():
                threading.Event().wait(0.005)
                continue

            data = self.decoder.read(self.frame)

            if data is None:
                self.eof = True
                player_logger.info("Decode Complete!")
                break

            self._audio_queue.put(data)

            if self._audio_list is not None:
                self._audio_list.append(data)
                if len(self._audio_list) >= self.max_len:
                    self._audio_list = None

    # -------------------------
    # Play Callback
    # -------------------------

    def _callback(
        self,
        outdata,
        frames,
        time,
        status
    ) -> None:

        if status:
            print(status)

        outdata.fill(0)

        with self.lock:
            if self.paused:
                return

        written = 0
        end = False

        while written < frames:

            if self.mode == 1:
                chunk, end = self._yt_callback()
            else:
                chunk, end = self._local_callback()

            with self.lock:
                volume = self.volume
                self.position += 1

            if chunk is None:
                break

            remaining = frames - written

            count = min(
                remaining,
                len(chunk)
            )

            outdata[
                written:written + count
            ] = chunk[:count] * volume

            written += count

        if (self._audio_list is None and self._audio_queue is None) or (self.eof and end):
            self.song_finished.set()
            with self.lock:
                self.running = False
            raise sd.CallbackStop()

    def _local_callback(self) -> tuple[np.ndarray | None, bool]:
        if self._audio_list is None:
            return None, True

        with self.lock:
            pos = self.position
            l = len(self._audio_list)

        if self._audio_list is None or pos >= l:
            return None, True
        
        return self._audio_list[pos], False

    def _yt_callback(self) -> tuple[np.ndarray | None, bool]:
        if self._audio_queue is None:
            return None, True

        try:
            chunk = self._audio_queue.get_nowait()
        except Empty:
            chunk = None

        end = self._audio_queue.empty()
        return chunk, end

    # -------------------------
    # Player Controls
    # -------------------------
    def reset_player(self) -> None:
        self.position = 0
        self.mode = 0
        self.running = False
        self.paused = False
        self.eof = False
        self.reset_queue()

        self.song_finished.clear()
        self.decode_stop.clear()

    def _play_file(self, song: Song, sec: int = 0) -> None:

        with self.lock:
            if self.running:
                return

            self.reset_player()
            self.running = True
            self.position = int(sec * self.sample_rate / self.frame)

        file_path = song.file_path
        if song.song_id == "yt" or song.duration > self.max_sec:
            with self.lock:
                self.mode = 1
            s = sec
        else:
            s = 0

        channels = min(self.channels, song.channels)
        if channels != self.decoder.channels:
            self.decoder = AudioDecoder(self.sample_rate, channels)

        self.decoder.start(file_path, s)
        self.decode_thread = threading.Thread(
            target=self._decode_worker,
            daemon=True
        )
        self.decode_thread.start()

        player_logger.info(f"Playing Song, id = {song.song_id}, sec = {sec}")

        self.stream = sd.OutputStream(
            samplerate=self.sample_rate,
            channels=channels,
            dtype="float32",
            blocksize=self.frame,
            device=self.device,
            callback=self._callback,
        )
        self.stream.start()

    def play(self, song: Song) -> None:
        playqueue.add(song)

        player_logger.info(f"Order Song, id = {song.song_id}")

        with self.lock:
            if self.running:
                return

        self.play_next()

    def play_next(self, prev: bool = False) -> None:

        if prev:
            next_song = playqueue.prev()
        else:
            next_song = playqueue.next()

        if next_song is None:
            self.stop()
            return

        self._play_file(next_song)

    def pause(self) -> None:
        with self.lock:
            self.paused = True

    def resume(self) -> None:
        with self.lock:
            self.paused = False

    def set_volume(self, volume: int) -> int:
        vol = max(
            0,
            min(100, volume)
        )

        self.volume = float(vol) / 100

        return self.get_volume()

    def get_volume(self) -> int:
        return int(100 * self.volume)

    def get_position(self) -> float:
        """
        Return value represent `Second`
        """
        return self.position * self.frame / self.sample_rate

    def stop(self) -> None:
        if self.stream:

            self.stream.stop()
            self.stream.close()

            self.stream = None

        if self.decode_thread:
            self.decode_stop.set()
            self.decode_thread.join()

            self.decode_thread = None

        with self.lock:
            self.reset_player()

    def next(self) -> None:
        player_logger.info("Next")

        self.stop()
        self.play_next()

    def prev(self) -> None:
        player_logger.info("Previous")

        if self.get_position() > 3:
            self.seek(0)
        else:
            self.stop()

            self.play_next(prev=True)

    def replay(self, sec: int = 0) -> None:
        self.stop()
        if playqueue.nowplay is None:
            return
        self._play_file(playqueue.nowplay, sec)

    def seek(self, sec: int) -> None:
        newpos = int(sec * self.sample_rate / self.frame)

        if self.mode == 0:
            with self.lock:
                self.position = newpos
        else:
            if self._audio_queue is None:
                return
            l = self._audio_queue.qsize()
            gap = newpos - self.position
            if gap >= 0 and gap < l:
                for _ in range(gap):
                    self._yt_callback()
                with self.lock:
                    self.position += gap

            else:
                self.stop()
                now = playqueue.nowplay
                if now is None:
                    return

                self._play_file(now, sec)

    def get_devices(self) -> dict[str, str | list[dict[str, str | int | bool]]]:
        get_devices()
        outputd = [
            { "id": id, "name": info.name, "is_default": info.is_default }
            for id, info in devices.items()
        ]

        return {
            "devices": outputd,
            "selected_device_id": f"{self.device}"
        }

    def set_device(self, index: int) -> bool:
        if index not in devices.keys():
            return False

        player_logger.info(f"Change Device, id = {index}")
        self.device = index
        sec = int(self.get_position())

        self.sample_rate = devices[index].default_samplerate
        self.channels = devices[index].max_output_channels
        self.set_frame()
        self.set_max_len()

        if self.sample_rate != self.decoder.sample_rate or self.channels != self.decoder.channels:
            self.decoder = AudioDecoder(
                sample_rate=self.sample_rate,
                channels=self.channels
            )

        pause = self.paused
        self.replay(sec=sec)
        if pause:
            self.pause()

        return True

    def status(self) -> dict:

        song = {}
        current_song = playqueue.nowplay

        if current_song is None:
            song = {
                "id": None,
                "title": None,
                "artist": None,
                "album": None,
                "cover": None
            }
            duration = 0
        else:
            song = {
                "id": current_song.song_id,
                "title": current_song.title,
                "artist": current_song.artist,
                "album": current_song.album,
                "cover": current_song.thumbnail
            }
            duration = current_song.duration

        status = {
            "state": "playing",
            "current_song": song,
            "position": self.get_position(),
            "duration": duration,
            "volume": self.volume * 100,
            "shuffle": playqueue.shuffle,
            "repeat": playqueue.repeat,
            "index": playqueue.pos,
            "output_device": { "id": f"{self.device}", "name": devices[self.device].name }
        }

        if not self.running:
            status['state'] = "stopped"
        if self.paused:
            status['state'] = "paused"

        return status

    def _playback_manager(self) -> None:
        while True:
            self.song_finished.wait()
            if self.manager_stop.is_set():
                return

            player_logger.info("Music Ends")

            with self.lock:
                self.reset_player()
            self.play_next()

    def close(self) -> None:
        self.stop()
        self.manager_stop.set()
        self.song_finished.set()
        self.manager.join()
        self.reset_player()

first_device = sd.query_devices(kind="output")
player = AudioPlayer(
    device=first_device['index'],
    sample_rate=int(first_device['default_samplerate']),
    channels=first_device['max_output_channels'],
)
