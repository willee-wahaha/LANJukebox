import ctypes
import logging
import queue
import sys
import time
import threading

player_logger = logging.getLogger('player')

class TaskBusyError(Exception):
    pass


class Task:
    def __init__(
            self,
            action,
            param: list | None = None
        ):
        self.action = action
        self.param = param
        self.end = threading.Event()
        pass


class PlayController:
    def __init__(self):

        self.taskque = queue.Queue()
        self.newtask_appear = threading.Event()
        self.end_task = threading.Event()
        self._busy = False
        self._key = None
        self.lock = threading.Lock()

        self.tasker = threading.Thread(
            target=self.exec_task,
            daemon=True
        )
        self.tasker.start()

    def __enter__(self):
        with self.lock:
            if self._busy:
                raise TaskBusyError

        with self.lock:
            self._busy = True
            key = time.time()
            self._key = key
        return key
            
    def __exit__(self, exc_type, exc, tb):
        with self.lock:
            self._busy = False
            self._key = None

    def exec_task(self):
        if sys.platform == "win32":
            ctypes.windll.ole32.CoInitialize(None)

        while not self.end_task.is_set():
            try:
                task = self.taskque.get_nowait()
            except queue.Empty:
                self.newtask_appear.wait()
                self.newtask_appear.clear()
                continue

            
            for t in task:
                try:
                    if t.param is None:
                        t.action()
                    else:
                        t.action(t.param[0])
                except Exception as e:
                    player_logger.error(str(e))
                finally:
                    t.end.set()

            self.taskque.task_done()

        if sys.platform == "win32":
            ctypes.windll.ole32.CoUninitialize()

    def put_task(self, tasks: list[Task], key: float = -1):
        with self.lock:
            if self._busy and key != self._key:
                raise TaskBusyError

        self.taskque.put(tasks)

        self.newtask_appear.set()

    def clear_queue(self):
        while True:
            try:
                t = self.taskque.get_nowait()
                t[-1].end.set()
                self.taskque.task_done()
            except queue.Empty:
                break

        self.taskque.join()


playcontroller = PlayController()