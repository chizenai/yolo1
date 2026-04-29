import os
from pathlib import Path
from PyQt6.QtCore import QThread, pyqtSignal
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileSystemEvent


class MonitorHandler(FileSystemEventHandler):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def on_created(self, event: FileSystemEvent):
        if not event.is_directory:
            self.callback('created', event.src_path)

    def on_deleted(self, event: FileSystemEvent):
        if not event.is_directory:
            self.callback('deleted', event.src_path)

    def on_modified(self, event: FileSystemEvent):
        if not event.is_directory:
            self.callback('modified', event.src_path)

    def on_moved(self, event: FileSystemEvent):
        if not event.is_directory:
            self.callback('moved', event.dest_path, event.src_path)


class FolderMonitor(QThread):
    file_changed_signal = pyqtSignal(str, str, str)
    error_signal = pyqtSignal(str, str)
    log_signal = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.observers = {}
        self._is_running = True
        self._monitored_folders = set()

    def add_folder(self, folder_path):
        try:
            if folder_path in self._monitored_folders:
                self.log_signal.emit(f"文件夹已在监控中: {folder_path}")
                return False

            if not os.path.exists(folder_path):
                self.error_signal.emit("Monitor Error", f"文件夹不存在: {folder_path}")
                return False

            handler = MonitorHandler(self._on_file_event)
            observer = Observer()
            observer.schedule(handler, folder_path, recursive=True)
            observer.start()

            self.observers[folder_path] = observer
            self._monitored_folders.add(folder_path)
            self.log_signal.emit(f"开始监控文件夹: {folder_path}")
            return True
        except Exception as e:
            self.error_signal.emit("Monitor Error", f"添加监控文件夹失败: {str(e)}")
            return False

    def remove_folder(self, folder_path):
        try:
            if folder_path in self.observers:
                observer = self.observers.pop(folder_path)
                observer.stop()
                observer.join()
                self._monitored_folders.discard(folder_path)
                self.log_signal.emit(f"停止监控文件夹: {folder_path}")
                return True
            return False
        except Exception as e:
            self.error_signal.emit("Monitor Error", f"移除监控文件夹失败: {str(e)}")
            return False

    def stop_all(self):
        try:
            for folder_path, observer in list(self.observers.items()):
                observer.stop()
                observer.join()
            self.observers.clear()
            self._monitored_folders.clear()
            self._is_running = False
            self.log_signal.emit("已停止所有文件夹监控")
        except Exception as e:
            self.error_signal.emit("Monitor Error", f"停止监控失败: {str(e)}")

    def get_monitored_folders(self):
        return list(self._monitored_folders)

    def is_monitoring(self, folder_path):
        return folder_path in self._monitored_folders

    def _on_file_event(self, event_type, file_path, source_path=None):
        try:
            if event_type == 'created':
                self.log_signal.emit(f"[监控] 文件创建: {file_path}")
                self.file_changed_signal.emit('created', file_path, '')
            elif event_type == 'deleted':
                self.log_signal.emit(f"[监控] 文件删除: {file_path}")
                self.file_changed_signal.emit('deleted', file_path, '')
            elif event_type == 'modified':
                self.log_signal.emit(f"[监控] 文件修改: {file_path}")
                self.file_changed_signal.emit('modified', file_path, '')
            elif event_type == 'moved':
                self.log_signal.emit(f"[监控] 文件重命名: {source_path} -> {file_path}")
                self.file_changed_signal.emit('moved', file_path, source_path)
        except Exception as e:
            self.error_signal.emit("Monitor Event Error", f"处理文件事件失败: {str(e)}")

    def run(self):
        while self._is_running:
            self.msleep(100)

    def stop(self):
        self._is_running = False
        self.stop_all()
