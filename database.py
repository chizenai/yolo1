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

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                color TEXT DEFAULT '#3498db',
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS file_tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT NOT NULL,
                tag_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (tag_id) REFERENCES tags(id) ON DELETE CASCADE,
                UNIQUE(file_path, tag_id)
            )
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_file_tags_file_path 
            ON file_tags(file_path)
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_file_tags_tag_id 
            ON file_tags(tag_id)
        ''')

        cursor.execute('''
            INSERT OR IGNORE INTO tags (name, color, description) VALUES 
            ('重要', '#e74c3c', '标记为重要的文件'),
            ('待处理', '#f39c12', '需要处理的文件'),
            ('已备份', '#27ae60', '已经备份的文件'),
            ('常用', '#3498db', '经常使用的文件'),
            ('临时', '#95a5a6', '临时文件')
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS quick_access (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                access_count INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_accessed TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS access_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path TEXT NOT NULL,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                accessed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_quick_access_path 
            ON quick_access(path)
        ''')

        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_access_history_accessed_at 
            ON access_history(accessed_at)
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

    def add_tag(self, name, color='#3498db', description=''):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR IGNORE INTO tags (name, color, description)
                VALUES (?, ?, ?)
            ''', (name, color, description))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e))
            return False

    def get_all_tags(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, name, color, description, created_at
            FROM tags
            ORDER BY name
        ''')
        tags = cursor.fetchall()
        conn.close()
        return tags

    def get_tag_by_id(self, tag_id):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, name, color, description, created_at
            FROM tags
            WHERE id = ?
        ''', (tag_id,))
        tag = cursor.fetchone()
        conn.close()
        return tag

    def delete_tag(self, tag_id):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('DELETE FROM tags WHERE id = ?', (tag_id,))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e))
            return False

    def update_tag_name(self, tag_id, new_name):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE tags SET name = ? WHERE id = ?
            ''', (new_name, tag_id))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e))
            return False

    def add_tag_to_file(self, file_path, tag_id):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR IGNORE INTO file_tags (file_path, tag_id)
                VALUES (?, ?)
            ''', (file_path, tag_id))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e))
            return False

    def remove_tag_from_file(self, file_path, tag_id):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                DELETE FROM file_tags 
                WHERE file_path = ? AND tag_id = ?
            ''', (file_path, tag_id))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e))
            return False

    def get_file_tags(self, file_path):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT t.id, t.name, t.color, t.description
            FROM tags t
            JOIN file_tags ft ON t.id = ft.tag_id
            WHERE ft.file_path = ?
            ORDER BY t.name
        ''', (file_path,))
        tags = cursor.fetchall()
        conn.close()
        return tags

    def get_files_by_tag(self, tag_id):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT ft.file_path, ft.created_at
            FROM file_tags ft
            WHERE ft.tag_id = ?
            ORDER BY ft.created_at DESC
        ''', (tag_id,))
        files = cursor.fetchall()
        conn.close()
        return files

    def search_files_by_tags(self, tag_ids, match_all=False):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        if match_all:
            placeholders = ','.join(['?' for _ in tag_ids])
            cursor.execute(f'''
                SELECT ft.file_path, GROUP_CONCAT(t.name, ', ') as tags
                FROM file_tags ft
                JOIN tags t ON ft.tag_id = t.id
                WHERE ft.tag_id IN ({placeholders})
                GROUP BY ft.file_path
                HAVING COUNT(DISTINCT ft.tag_id) = ?
                ORDER BY ft.created_at DESC
            ''', tag_ids + [len(tag_ids)])
        else:
            placeholders = ','.join(['?' for _ in tag_ids])
            cursor.execute(f'''
                SELECT DISTINCT ft.file_path, GROUP_CONCAT(t.name, ', ') as tags
                FROM file_tags ft
                JOIN tags t ON ft.tag_id = t.id
                WHERE ft.tag_id IN ({placeholders})
                GROUP BY ft.file_path
                ORDER BY ft.created_at DESC
            ''', tag_ids)
        
        files = cursor.fetchall()
        conn.close()
        return files

    def get_file_count_by_tag(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT t.id, t.name, t.color, COUNT(ft.id) as file_count
            FROM tags t
            LEFT JOIN file_tags ft ON t.id = ft.tag_id
            GROUP BY t.id, t.name, t.color
            ORDER BY file_count DESC
        ''')
        stats = cursor.fetchall()
        conn.close()
        return stats

    def add_to_quick_access(self, path, name, item_type='folder'):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR IGNORE INTO quick_access (path, name, type, access_count)
                VALUES (?, ?, ?, 1)
            ''', (path, name, item_type))
            cursor.execute('''
                UPDATE quick_access 
                SET access_count = access_count + 1, last_accessed = CURRENT_TIMESTAMP
                WHERE path = ?
            ''', (path,))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e))
            return False

    def get_quick_access(self, limit=20):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, path, name, type, access_count, last_accessed
            FROM quick_access
            ORDER BY access_count DESC, last_accessed DESC
            LIMIT ?
        ''', (limit,))
        items = cursor.fetchall()
        conn.close()
        return items

    def remove_from_quick_access(self, path):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('DELETE FROM quick_access WHERE path = ?', (path,))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e))
            return False

    def add_to_history(self, path, name, item_type='folder'):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO access_history (path, name, type)
                VALUES (?, ?, ?)
            ''', (path, name, item_type))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e))
            return False

    def get_access_history(self, limit=50):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            SELECT DISTINCT path, name, type, MAX(accessed_at) as last_accessed
            FROM access_history
            GROUP BY path, name, type
            ORDER BY last_accessed DESC
            LIMIT ?
        ''', (limit,))
        items = cursor.fetchall()
        conn.close()
        return items

    def clear_access_history(self):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute('DELETE FROM access_history')
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            self.log_error("Database", str(e))
            return False
