import sqlite3
import os
import hashlib
from datetime import datetime
from pathlib import Path


class DatabaseManager:
    def __init__(self, db_path="file_manager.db"):
        self.db_path = db_path
        self._init_database()

    def _init_database(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS monitored_folders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                folder_path TEXT UNIQUE NOT NULL,
                is_active BOOLEAN DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS file_info (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT UNIQUE NOT NULL,
                file_name TEXT NOT NULL,
                file_size INTEGER,
                file_extension TEXT,
                created_at TIMESTAMP,
                modified_at TIMESTAMP,
                hash_md5 TEXT,
                hash_sha256 TEXT,
                last_scanned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS file_operations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operation_type TEXT NOT NULL,
                source_path TEXT,
                target_path TEXT,
                status TEXT,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS error_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                error_type TEXT NOT NULL,
                error_message TEXT,
                file_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_file_info_hash_md5 
            ON file_info(hash_md5)
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_file_info_hash_sha256 
            ON file_info(hash_sha256)
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_file_info_file_size 
            ON file_info(file_size)
        ''')

        conn.commit()
        conn.close()

    def add_monitored_folder(self, folder_path):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR IGNORE INTO monitored_folders (folder_path) VALUES (?)",
                (folder_path,)
            )
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e), folder_path)
            return False

    def remove_monitored_folder(self, folder_path):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM monitored_folders WHERE folder_path = ?",
                (folder_path,)
            )
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e), folder_path)
            return False

    def get_monitored_folders(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT folder_path FROM monitored_folders WHERE is_active = 1"
        )
        folders = [row[0] for row in cursor.fetchall()]
        conn.close()
        return folders

    def add_file_info(self, file_path, file_name, file_size, file_extension, 
                      created_at, modified_at, hash_md5=None, hash_sha256=None):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO file_info 
                (file_path, file_name, file_size, file_extension, 
                 created_at, modified_at, hash_md5, hash_sha256, last_scanned_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (file_path, file_name, file_size, file_extension,
                  created_at, modified_at, hash_md5, hash_sha256))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e), file_path)
            return False

    def get_file_info(self, file_path):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM file_info WHERE file_path = ?",
            (file_path,)
        )
        result = cursor.fetchone()
        conn.close()
        return result

    def update_file_hash(self, file_path, hash_md5, hash_sha256):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE file_info 
                SET hash_md5 = ?, hash_sha256 = ?, last_scanned_at = CURRENT_TIMESTAMP
                WHERE file_path = ?
            ''', (hash_md5, hash_sha256, file_path))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e), file_path)
            return False

    def find_duplicate_files(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT hash_md5, file_size, COUNT(*) as count,
                   GROUP_CONCAT(file_path, '|') as file_paths
            FROM file_info
            WHERE hash_md5 IS NOT NULL
            GROUP BY hash_md5, file_size
            HAVING COUNT(*) > 1
            ORDER BY count DESC, file_size DESC
        ''')
        duplicates = cursor.fetchall()
        conn.close()
        
        result = []
        for dup in duplicates:
            hash_md5, file_size, count, file_paths = dup
            files = file_paths.split('|')
            result.append({
                'hash_md5': hash_md5,
                'file_size': file_size,
                'count': count,
                'files': files
            })
        return result

    def log_operation(self, operation_type, source_path, target_path=None, 
                      status="success", error_message=None):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO file_operations 
                (operation_type, source_path, target_path, status, error_message)
                VALUES (?, ?, ?, ?, ?)
            ''', (operation_type, source_path, target_path, status, error_message))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            return False

    def log_error(self, error_type, error_message, file_path=None):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO error_logs (error_type, error_message, file_path)
                VALUES (?, ?, ?)
            ''', (error_type, error_message, file_path))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            return False

    def get_error_logs(self, limit=100):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, error_type, error_message, file_path, created_at
            FROM error_logs
            ORDER BY created_at DESC
            LIMIT ?
        ''', (limit,))
        logs = cursor.fetchall()
        conn.close()
        return logs

    def delete_file_record(self, file_path):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM file_info WHERE file_path = ?",
                (file_path,)
            )
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e), file_path)
            return False

    def clear_all_data(self):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM file_info")
            cursor.execute("DELETE FROM file_operations")
            cursor.execute("DELETE FROM error_logs")
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e))
            return False
