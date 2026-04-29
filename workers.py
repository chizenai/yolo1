import os
import hashlib
import shutil
from pathlib import Path
from datetime import datetime
from PyQt6.QtCore import QThread, pyqtSignal


class BaseWorker(QThread):
    progress_signal = pyqtSignal(int, int, str)
    finished_signal = pyqtSignal(bool, str)
    error_signal = pyqtSignal(str, str)
    log_signal = pyqtSignal(str)
    result_signal = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self._is_running = True
        self._is_paused = False

    def stop(self):
        self._is_running = False

    def pause(self):
        self._is_paused = True

    def resume(self):
        self._is_paused = False

    def calculate_file_hash(self, file_path, algorithm='md5'):
        try:
            hash_obj = hashlib.new(algorithm)
            with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(8192), b''):
                    if not self._is_running:
                        return None
                    hash_obj.update(chunk)
            return hash_obj.hexdigest()
        except Exception as e:
            self.error_signal.emit("Hash Error", f"计算文件哈希失败: {file_path}, 错误: {str(e)}")
            return None

    def get_file_info(self, file_path):
        try:
            stat = os.stat(file_path)
            return {
                'file_path': str(file_path),
                'file_name': Path(file_path).name,
                'file_size': stat.st_size,
                'file_extension': Path(file_path).suffix.lower(),
                'created_at': datetime.fromtimestamp(stat.st_ctime).isoformat(),
                'modified_at': datetime.fromtimestamp(stat.st_mtime).isoformat()
            }
        except Exception as e:
            self.error_signal.emit("File Info Error", f"获取文件信息失败: {file_path}, 错误: {str(e)}")
            return None


class FileScannerWorker(BaseWorker):
    def __init__(self, folder_path, recursive=True):
        super().__init__()
        self.folder_path = folder_path
        self.recursive = recursive

    def run(self):
        try:
            self.log_signal.emit(f"开始扫描文件夹: {self.folder_path}")
            
            files = []
            if self.recursive:
                for root, dirs, filenames in os.walk(self.folder_path):
                    for filename in filenames:
                        if not self._is_running:
                            self.finished_signal.emit(False, "扫描已取消")
                            return
                        files.append(os.path.join(root, filename))
            else:
                files = [os.path.join(self.folder_path, f) 
                        for f in os.listdir(self.folder_path) 
                        if os.path.isfile(os.path.join(self.folder_path, f))]

            total_files = len(files)
            self.log_signal.emit(f"发现 {total_files} 个文件")

            scanned_files = []
            for index, file_path in enumerate(files):
                if not self._is_running:
                    self.finished_signal.emit(False, "扫描已取消")
                    return
                
                while self._is_paused and self._is_running:
                    self.msleep(100)
                
                file_info = self.get_file_info(file_path)
                if file_info:
                    scanned_files.append(file_info)
                
                progress = int((index + 1) / total_files * 100)
                self.progress_signal.emit(index + 1, total_files, f"扫描中: {file_path[:50]}...")

            self.result_signal.emit(scanned_files)
            self.finished_signal.emit(True, f"扫描完成，共 {len(scanned_files)} 个文件")
        except Exception as e:
            self.error_signal.emit("Scan Error", str(e))
            self.finished_signal.emit(False, f"扫描失败: {str(e)}")


class HashCalculatorWorker(BaseWorker):
    def __init__(self, files, calculate_md5=True, calculate_sha256=True):
        super().__init__()
        self.files = files
        self.calculate_md5 = calculate_md5
        self.calculate_sha256 = calculate_sha256
        self._results = []

    def run(self):
        try:
            total_files = len(self.files)
            self.log_signal.emit(f"开始计算 {total_files} 个文件的哈希值")

            results = []
            for index, file_path in enumerate(self.files):
                if not self._is_running:
                    self.finished_signal.emit(False, "哈希计算已取消")
                    return
                
                while self._is_paused and self._is_running:
                    self.msleep(100)
                
                hash_md5 = None
                hash_sha256 = None
                file_size = 0
                file_name = Path(file_path).name

                try:
                    file_size = os.path.getsize(file_path)
                except:
                    pass

                if self.calculate_md5:
                    hash_md5 = self.calculate_file_hash(file_path, 'md5')
                
                if self.calculate_sha256:
                    hash_sha256 = self.calculate_file_hash(file_path, 'sha256')

                if hash_md5 or hash_sha256:
                    result = {
                        'file_path': file_path,
                        'file_name': file_name,
                        'file_size': file_size,
                        'hash_md5': hash_md5,
                        'hash_sha256': hash_sha256
                    }
                    results.append(result)

                progress = int((index + 1) / total_files * 100)
                self.progress_signal.emit(index + 1, total_files, 
                                         f"计算哈希: {file_name[:40]}...")

            self._results = results
            self.result_signal.emit(results)
            self.finished_signal.emit(True, f"哈希计算完成，共处理 {len(results)} 个文件")
        except Exception as e:
            self.error_signal.emit("Hash Calculation Error", str(e))
            self.finished_signal.emit(False, f"哈希计算失败: {str(e)}")


class FileOrganizerWorker(BaseWorker):
    def __init__(self, source_folder, target_folder, organize_by='extension', dry_run=False):
        super().__init__()
        self.source_folder = source_folder
        self.target_folder = target_folder
        self.organize_by = organize_by
        self.dry_run = dry_run
        self._results = []

    def run(self):
        try:
            self.log_signal.emit(f"开始整理文件: {self.source_folder}")
            
            files = []
            for root, dirs, filenames in os.walk(self.source_folder):
                for filename in filenames:
                    if not self._is_running:
                        self.finished_signal.emit(False, "整理已取消")
                        return
                    files.append(os.path.join(root, filename))

            total_files = len(files)
            self.log_signal.emit(f"发现 {total_files} 个文件需要整理")

            organized_count = 0
            errors = []
            results = []

            for index, file_path in enumerate(files):
                if not self._is_running:
                    self.finished_signal.emit(False, "整理已取消")
                    return
                
                while self._is_paused and self._is_running:
                    self.msleep(100)

                try:
                    target_subfolder = self._get_target_subfolder(file_path)
                    target_path = os.path.join(self.target_folder, target_subfolder, 
                                              Path(file_path).name)
                    
                    actual_target = target_path
                    status = "成功"
                    
                    if not self.dry_run:
                        try:
                            target_dir = os.path.dirname(target_path)
                            os.makedirs(target_dir, exist_ok=True)
                            
                            if os.path.exists(target_path):
                                base, ext = os.path.splitext(target_path)
                                counter = 1
                                while os.path.exists(target_path):
                                    target_path = f"{base}_{counter}{ext}"
                                    counter += 1
                                actual_target = target_path
                            
                            shutil.move(file_path, target_path)
                        except PermissionError as pe:
                            status = f"权限被拒绝: {str(pe)}"
                            errors.append(f"{file_path}: 权限被拒绝")
                            self.error_signal.emit("Organize Error", f"权限被拒绝: {file_path}")
                        except OSError as oe:
                            status = f"系统错误: {str(oe)}"
                            errors.append(f"{file_path}: {str(oe)}")
                            self.error_signal.emit("Organize Error", f"系统错误: {file_path}, {str(oe)}")
                        except Exception as e:
                            status = f"错误: {str(e)}"
                            errors.append(f"{file_path}: {str(e)}")
                            self.error_signal.emit("Organize Error", f"整理文件失败: {file_path}, {str(e)}")
                    else:
                        status = "预览"
                    
                    if status == "成功" or status == "预览":
                        organized_count += 1
                    
                    results.append({
                        'source': file_path,
                        'target': actual_target,
                        'status': status
                    })
                    
                    if status == "成功" or status == "预览":
                        self.log_signal.emit(f"{'预览: ' if self.dry_run else ''}{file_path} -> {actual_target}")

                except Exception as e:
                    errors.append(f"{file_path}: {str(e)}")
                    self.error_signal.emit("Organize Error", f"整理文件失败: {file_path}, 错误: {str(e)}")
                    results.append({
                        'source': file_path,
                        'target': '',
                        'status': f"错误: {str(e)}"
                    })

                progress = int((index + 1) / total_files * 100)
                self.progress_signal.emit(index + 1, total_files, 
                                         f"整理中: {Path(file_path).name[:40]}...")

            self._results = results
            self.result_signal.emit(results)
            
            if errors:
                self.log_signal.emit(f"整理完成，成功 {organized_count} 个文件，失败 {len(errors)} 个")
            else:
                self.log_signal.emit(f"整理完成，共 {'预览 ' if self.dry_run else ''}{organized_count} 个文件")
            
            self.finished_signal.emit(True, f"文件整理完成")
        except Exception as e:
            self.error_signal.emit("Organize Error", str(e))
            self.finished_signal.emit(False, f"文件整理失败: {str(e)}")

    def _get_target_subfolder(self, file_path):
        ext = Path(file_path).suffix.lower().lstrip('.')
        
        if self.organize_by == 'extension':
            return ext if ext else '无扩展名'
        elif self.organize_by == 'type':
            return self._get_file_type_category(ext)
        elif self.organize_by == 'date':
            try:
                stat = os.stat(file_path)
                modified_date = datetime.fromtimestamp(stat.st_mtime)
                return f"{modified_date.year}\\{modified_date.month:02d}"
            except:
                return '未知日期'
        else:
            return '其他'

    def _get_file_type_category(self, ext):
        image_extensions = {'jpg', 'jpeg', 'png', 'gif', 'bmp', 'tiff', 'webp', 'svg', 'ico'}
        document_extensions = {'doc', 'docx', 'pdf', 'txt', 'xls', 'xlsx', 'ppt', 'pptx', 'odt', 'ods'}
        video_extensions = {'mp4', 'avi', 'mkv', 'mov', 'wmv', 'flv', 'webm'}
        audio_extensions = {'mp3', 'wav', 'flac', 'aac', 'ogg', 'wma'}
        archive_extensions = {'zip', 'rar', '7z', 'tar', 'gz', 'bz2'}
        code_extensions = {'py', 'js', 'ts', 'html', 'css', 'java', 'c', 'cpp', 'h', 'go', 'rs', 'rb', 'php'}

        ext_lower = ext.lower()
        if ext_lower in image_extensions:
            return '图片'
        elif ext_lower in document_extensions:
            return '文档'
        elif ext_lower in video_extensions:
            return '视频'
        elif ext_lower in audio_extensions:
            return '音频'
        elif ext_lower in archive_extensions:
            return '压缩包'
        elif ext_lower in code_extensions:
            return '代码'
        else:
            return '其他'


class DuplicateFinderWorker(BaseWorker):
    def __init__(self, files):
        super().__init__()
        self.files = files
        self._results = []

    def run(self):
        try:
            self.log_signal.emit("开始查找重复文件...")
            
            total_files = len(self.files)
            self.log_signal.emit(f"分析 {total_files} 个文件")

            size_groups = {}
            for index, file_path in enumerate(self.files):
                if not self._is_running:
                    self.finished_signal.emit(False, "查找已取消")
                    return
                
                while self._is_paused and self._is_running:
                    self.msleep(100)
                
                try:
                    file_size = os.path.getsize(file_path)
                    if file_size not in size_groups:
                        size_groups[file_size] = []
                    size_groups[file_size].append(file_path)
                except Exception as e:
                    self.error_signal.emit("Duplicate Find Error", f"获取文件大小失败: {file_path}")

                progress = int((index + 1) / total_files * 100)
                self.progress_signal.emit(index + 1, total_files, f"分析文件大小: {Path(file_path).name[:40]}...")

            potential_duplicates = {size: paths for size, paths in size_groups.items() if len(paths) > 1}
            self.log_signal.emit(f"发现 {len(potential_duplicates)} 组可能的重复文件（按大小）")

            duplicates = []
            total_groups = len(potential_duplicates)
            for group_idx, (size, paths) in enumerate(potential_duplicates.items()):
                if not self._is_running:
                    self.finished_signal.emit(False, "查找已取消")
                    return

                hash_groups = {}
                for file_path in paths:
                    file_hash = self.calculate_file_hash(file_path, 'md5')
                    if file_hash:
                        if file_hash not in hash_groups:
                            hash_groups[file_hash] = []
                        hash_groups[file_hash].append(file_path)

                for file_hash, dup_paths in hash_groups.items():
                    if len(dup_paths) > 1:
                        duplicates.append({
                            'hash_md5': file_hash,
                            'file_size': size,
                            'files': dup_paths
                        })

                progress = int((group_idx + 1) / total_groups * 100) if total_groups > 0 else 100
                self.progress_signal.emit(group_idx + 1, total_groups, 
                                         f"对比哈希值: 第 {group_idx + 1}/{total_groups} 组")

            self._results = duplicates
            self.result_signal.emit(duplicates)
            self.log_signal.emit(f"查找完成，发现 {len(duplicates)} 组重复文件")
            self.finished_signal.emit(True, f"重复文件查找完成")
        except Exception as e:
            self.error_signal.emit("Duplicate Find Error", str(e))
            self.finished_signal.emit(False, f"重复文件查找失败: {str(e)}")


class FileDeleterWorker(BaseWorker):
    def __init__(self, files_to_delete, delete_permanently=False):
        super().__init__()
        self.files_to_delete = files_to_delete
        self.delete_permanently = delete_permanently

    def run(self):
        try:
            total_files = len(self.files_to_delete)
            self.log_signal.emit(f"开始删除 {total_files} 个文件")

            deleted_count = 0
            errors = []

            for index, file_path in enumerate(self.files_to_delete):
                if not self._is_running:
                    self.finished_signal.emit(False, "删除已取消")
                    return
                
                while self._is_paused and self._is_running:
                    self.msleep(100)

                try:
                    if os.path.exists(file_path):
                        if self.delete_permanently:
                            os.remove(file_path)
                            self.log_signal.emit(f"已永久删除: {file_path}")
                        else:
                            try:
                                import send2trash
                                send2trash.send2trash(file_path)
                                self.log_signal.emit(f"已移至回收站: {file_path}")
                            except ImportError:
                                os.remove(file_path)
                                self.log_signal.emit(f"send2trash未安装，已永久删除: {file_path}")
                        deleted_count += 1
                except PermissionError as pe:
                    errors.append(f"{file_path}: 权限被拒绝")
                    self.error_signal.emit("Delete Error", f"权限被拒绝: {file_path}")
                except OSError as oe:
                    errors.append(f"{file_path}: {str(oe)}")
                    self.error_signal.emit("Delete Error", f"系统错误: {file_path}, {str(oe)}")
                except Exception as e:
                    errors.append(f"{file_path}: {str(e)}")
                    self.error_signal.emit("Delete Error", f"删除文件失败: {file_path}, 错误: {str(e)}")

                progress = int((index + 1) / total_files * 100)
                self.progress_signal.emit(index + 1, total_files, 
                                         f"删除中: {Path(file_path).name[:40]}...")

            if errors:
                self.log_signal.emit(f"删除完成，成功 {deleted_count} 个文件，失败 {len(errors)} 个")
            else:
                self.log_signal.emit(f"删除完成，共 {deleted_count} 个文件")
            
            self.result_signal.emit({'deleted': deleted_count, 'errors': len(errors)})
            self.finished_signal.emit(True, f"文件删除完成")
        except Exception as e:
            self.error_signal.emit("Delete Error", str(e))
            self.finished_signal.emit(False, f"文件删除失败: {str(e)}")


import re
from fnmatch import fnmatch


class FileSearchWorker(BaseWorker):
    def __init__(self, search_path, search_pattern, extensions=None, 
                 min_size=None, max_size=None, start_date=None, end_date=None,
                 use_regex=False, recursive=True, case_sensitive=False):
        super().__init__()
        self.search_path = search_path
        self.search_pattern = search_pattern
        self.extensions = extensions or []
        self.min_size = min_size
        self.max_size = max_size
        self.start_date = start_date
        self.end_date = end_date
        self.use_regex = use_regex
        self.recursive = recursive
        self.case_sensitive = case_sensitive
        self._results = []

    def run(self):
        try:
            self.log_signal.emit(f"开始搜索: {self.search_path}")
            
            files = []
            if self.recursive:
                for root, dirs, filenames in os.walk(self.search_path):
                    for filename in filenames:
                        if not self._is_running:
                            self.finished_signal.emit(False, "搜索已取消")
                            return
                        files.append(os.path.join(root, filename))
            else:
                files = [os.path.join(self.search_path, f) 
                        for f in os.listdir(self.search_path) 
                        if os.path.isfile(os.path.join(self.search_path, f))]

            total_files = len(files)
            self.log_signal.emit(f"共发现 {total_files} 个文件待检查")

            matches = []
            for index, file_path in enumerate(files):
                if not self._is_running:
                    self.finished_signal.emit(False, "搜索已取消")
                    return
                
                while self._is_paused and self._is_running:
                    self.msleep(100)

                if self._matches_criteria(file_path):
                    file_info = self.get_file_info(file_path)
                    if file_info:
                        matches.append(file_info)

                progress = int((index + 1) / total_files * 100)
                self.progress_signal.emit(index + 1, total_files, 
                                         f"搜索中: {Path(file_path).name[:40]}...")

            self._results = matches
            self.result_signal.emit(matches)
            self.log_signal.emit(f"搜索完成，共找到 {len(matches)} 个匹配文件")
            self.finished_signal.emit(True, f"文件搜索完成")
        except Exception as e:
            self.error_signal.emit("Search Error", str(e))
            self.finished_signal.emit(False, f"文件搜索失败: {str(e)}")

    def _matches_criteria(self, file_path):
        try:
            filename = Path(file_path).name
            
            if self.search_pattern:
                if self.use_regex:
                    flags = 0 if self.case_sensitive else re.IGNORECASE
                    try:
                        if not re.search(self.search_pattern, filename, flags):
                            return False
                    except re.error:
                        return False
                else:
                    if self.case_sensitive:
                        if not fnmatch(filename, self.search_pattern):
                            return False
                    else:
                        if not fnmatch(filename.lower(), self.search_pattern.lower()):
                            return False

            if self.extensions:
                file_ext = Path(file_path).suffix.lower().lstrip('.')
                ext_matched = False
                for ext in self.extensions:
                    ext = ext.lower().lstrip('.')
                    if file_ext == ext:
                        ext_matched = True
                        break
                if not ext_matched:
                    return False

            stat = os.stat(file_path)
            file_size = stat.st_size

            if self.min_size is not None and file_size < self.min_size:
                return False
            if self.max_size is not None and file_size > self.max_size:
                return False

            if self.start_date or self.end_date:
                modified_time = datetime.fromtimestamp(stat.st_mtime)
                
                if self.start_date and modified_time < self.start_date:
                    return False
                if self.end_date and modified_time > self.end_date:
                    return False

            return True
        except:
            return False


class FileRenamerWorker(BaseWorker):
    def __init__(self, files, rename_mode, prefix="", suffix="", 
                 find_text="", replace_text="", 
                 start_number=1, number_format="%03d", number_position="end"):
        super().__init__()
        self.files = files
        self.rename_mode = rename_mode
        self.prefix = prefix
        self.suffix = suffix
        self.find_text = find_text
        self.replace_text = replace_text
        self.start_number = start_number
        self.number_format = number_format
        self.number_position = number_position
        self._results = []

    def run(self):
        try:
            total_files = len(self.files)
            self.log_signal.emit(f"开始重命名 {total_files} 个文件")

            results = []
            current_number = self.start_number

            for index, file_path in enumerate(self.files):
                if not self._is_running:
                    self.finished_signal.emit(False, "重命名已取消")
                    return
                
                while self._is_paused and self._is_running:
                    self.msleep(100)

                try:
                    dir_path = os.path.dirname(file_path)
                    old_name = Path(file_path).name
                    base_name, ext = os.path.splitext(old_name)
                    
                    new_base = base_name
                    
                    if self.rename_mode == 'prefix':
                        new_base = self.prefix + base_name
                    elif self.rename_mode == 'suffix':
                        new_base = base_name + self.suffix
                    elif self.rename_mode == 'replace':
                        new_base = base_name.replace(self.find_text, self.replace_text)
                    elif self.rename_mode == 'number':
                        number_str = self.number_format % current_number
                        if self.number_position == 'start':
                            new_base = number_str + base_name
                        else:
                            new_base = base_name + number_str
                        current_number += 1
                    elif self.rename_mode == 'prefix_number':
                        number_str = self.number_format % current_number
                        new_base = self.prefix + number_str
                        current_number += 1
                    elif self.rename_mode == 'suffix_number':
                        number_str = self.number_format % current_number
                        new_base = base_name + self.suffix + number_str
                        current_number += 1
                    
                    new_name = new_base + ext
                    new_path = os.path.join(dir_path, new_name)
                    
                    status = "成功"
                    actual_new_path = new_path
                    
                    if os.path.exists(new_path) and new_path != file_path:
                        counter = 1
                        while os.path.exists(actual_new_path):
                            temp_base, temp_ext = os.path.splitext(new_name)
                            actual_new_path = os.path.join(dir_path, f"{temp_base}_{counter}{temp_ext}")
                            counter += 1
                        status = f"重名已重命名为: {Path(actual_new_path).name}"
                    
                    if file_path != actual_new_path:
                        os.rename(file_path, actual_new_path)
                        self.log_signal.emit(f"已重命名: {old_name} -> {Path(actual_new_path).name}")
                    else:
                        status = "无需修改"
                    
                    results.append({
                        'old_path': file_path,
                        'old_name': old_name,
                        'new_path': actual_new_path,
                        'new_name': Path(actual_new_path).name,
                        'status': status
                    })

                except PermissionError as pe:
                    status = f"权限被拒绝: {str(pe)}"
                    results.append({
                        'old_path': file_path,
                        'old_name': old_name,
                        'new_path': file_path,
                        'new_name': old_name,
                        'status': status
                    })
                    self.error_signal.emit("Rename Error", f"权限被拒绝: {file_path}")
                except OSError as oe:
                    status = f"系统错误: {str(oe)}"
                    results.append({
                        'old_path': file_path,
                        'old_name': old_name,
                        'new_path': file_path,
                        'new_name': old_name,
                        'status': status
                    })
                    self.error_signal.emit("Rename Error", f"系统错误: {file_path}, {str(oe)}")
                except Exception as e:
                    status = f"错误: {str(e)}"
                    results.append({
                        'old_path': file_path,
                        'old_name': old_name,
                        'new_path': file_path,
                        'new_name': old_name,
                        'status': status
                    })
                    self.error_signal.emit("Rename Error", f"重命名失败: {file_path}, 错误: {str(e)}")

                progress = int((index + 1) / total_files * 100)
                self.progress_signal.emit(index + 1, total_files, 
                                         f"重命名中: {old_name[:40]}...")

            self._results = results
            self.result_signal.emit(results)
            self.log_signal.emit(f"重命名完成，共处理 {len(results)} 个文件")
            self.finished_signal.emit(True, f"文件重命名完成")
        except Exception as e:
            self.error_signal.emit("Rename Error", str(e))
            self.finished_signal.emit(False, f"文件重命名失败: {str(e)}")


class DiskAnalyzerWorker(BaseWorker):
    def __init__(self, root_path, analyze_type='all'):
        super().__init__()
        self.root_path = root_path
        self.analyze_type = analyze_type
        self._results = {}

    def run(self):
        try:
            total_files = 0
            total_size = 0
            folder_sizes = {}
            file_types = {}
            large_files = []
            files_by_date = []

            self.log_signal.emit(f"开始分析磁盘空间: {self.root_path}")

            for root, dirs, filenames in os.walk(self.root_path):
                if not self._is_running:
                    self.finished_signal.emit(False, "分析已取消")
                    return
                
                while self._is_paused and self._is_running:
                    self.msleep(100)

                folder_size = 0
                for filename in filenames:
                    try:
                        file_path = os.path.join(root, filename)
                        stat = os.stat(file_path)
                        file_size = stat.st_size
                        modified_time = datetime.fromtimestamp(stat.st_mtime)
                        
                        folder_size += file_size
                        total_size += file_size
                        total_files += 1

                        ext = Path(filename).suffix.lower().lstrip('.')
                        if ext in file_types:
                            file_types[ext]['count'] += 1
                            file_types[ext]['size'] += file_size
                        else:
                            file_types[ext] = {'count': 1, 'size': file_size}

                        large_files.append({
                            'path': file_path,
                            'name': filename,
                            'size': file_size,
                            'modified': modified_time
                        })

                        files_by_date.append({
                            'path': file_path,
                            'name': filename,
                            'size': file_size,
                            'modified': modified_time
                        })

                    except (PermissionError, OSError):
                        continue

                folder_sizes[root] = {
                    'size': folder_size,
                    'file_count': len(filenames),
                    'subdir_count': len(dirs)
                }

                total_progress = int(total_files / 100) if total_files > 100 else 1
                self.progress_signal.emit(total_files, total_files, f"分析中: {root[:50]}...")

            large_files.sort(key=lambda x: x['size'], reverse=True)
            
            file_types_list = []
            for ext, data in file_types.items():
                file_types_list.append({
                    'extension': ext,
                    'count': data['count'],
                    'size': data['size']
                })
            file_types_list.sort(key=lambda x: x['size'], reverse=True)

            files_by_date.sort(key=lambda x: x['modified'], reverse=True)

            self._results = {
                'total_files': total_files,
                'total_size': total_size,
                'folder_sizes': folder_sizes,
                'file_types': file_types_list,
                'large_files': large_files[:100],
                'files_by_date': files_by_date[:100]
            }

            self.result_signal.emit(self._results)
            self.log_signal.emit(f"分析完成: 共 {total_files} 个文件，总大小 {self._format_size(total_size)}")
            self.finished_signal.emit(True, "磁盘空间分析完成")

        except Exception as e:
            self.error_signal.emit("Disk Analyze Error", str(e))
            self.finished_signal.emit(False, f"磁盘空间分析失败: {str(e)}")

    def _format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} PB"
