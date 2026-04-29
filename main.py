import sys
import os
import csv
import json
from pathlib import Path
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QListWidget, QListWidgetItem, QPushButton, QLabel,
    QProgressBar, QTextEdit, QFileDialog, QMessageBox, QSplitter,
    QComboBox, QCheckBox, QGroupBox, QSpinBox, QTableWidget,
    QTableWidgetItem, QHeaderView, QDialog, QDialogButtonBox,
    QLineEdit, QRadioButton, QButtonGroup, QFrame, QStatusBar,
    QMenuBar, QMenu, QToolBar
)
from PyQt6.QtCore import Qt, QTimer, pyqtSlot
from PyQt6.QtGui import QAction, QIcon, QFont, QColor

from database import DatabaseManager
from workers import (
    BaseWorker, FileScannerWorker, HashCalculatorWorker,
    FileOrganizerWorker, DuplicateFinderWorker, FileDeleterWorker
)
from file_monitor import FolderMonitor


class FileManagerApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("文件管理工具")
        self.setGeometry(100, 100, 1400, 900)

        self.db = DatabaseManager()
        self.monitor = FolderMonitor()
        self.current_worker = None

        self._init_ui()
        self._init_connections()
        self._load_monitored_folders()

        self.status_bar.showMessage("就绪")

    def _init_ui(self):
        self._create_menu_bar()
        self._create_tool_bar()
        self._create_status_bar()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        splitter = QSplitter(Qt.Orientation.Vertical)

        top_widget = QWidget()
        top_layout = QVBoxLayout(top_widget)

        self.tab_widget = QTabWidget()
        self._create_monitor_tab()
        self._create_organize_tab()
        self._create_hash_tab()
        self._create_duplicate_tab()
        self._create_logs_tab()

        top_layout.addWidget(self.tab_widget)
        splitter.addWidget(top_widget)

        bottom_widget = QWidget()
        bottom_layout = QVBoxLayout(bottom_widget)

        progress_group = QGroupBox("任务进度")
        progress_layout = QVBoxLayout(progress_group)

        progress_info_layout = QHBoxLayout()
        self.progress_label = QLabel("当前任务: 无")
        self.progress_details_label = QLabel("")
        progress_info_layout.addWidget(self.progress_label)
        progress_info_layout.addStretch()
        progress_info_layout.addWidget(self.progress_details_label)
        progress_layout.addLayout(progress_info_layout)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        progress_layout.addWidget(self.progress_bar)

        control_layout = QHBoxLayout()
        self.start_button = QPushButton("开始")
        self.start_button.setMinimumWidth(100)
        self.pause_button = QPushButton("暂停")
        self.pause_button.setMinimumWidth(100)
        self.pause_button.setEnabled(False)
        self.stop_button = QPushButton("停止")
        self.stop_button.setMinimumWidth(100)
        self.stop_button.setEnabled(False)

        control_layout.addWidget(self.start_button)
        control_layout.addWidget(self.pause_button)
        control_layout.addWidget(self.stop_button)
        control_layout.addStretch()

        progress_layout.addLayout(control_layout)
        bottom_layout.addWidget(progress_group)

        log_group = QGroupBox("实时日志")
        log_layout = QVBoxLayout(log_group)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setFont(QFont("Consolas", 9))
        self.log_text.setMaximumHeight(150)
        log_layout.addWidget(self.log_text)

        log_control_layout = QHBoxLayout()
        self.clear_log_button = QPushButton("清空日志")
        self.export_log_button = QPushButton("导出日志")
        log_control_layout.addWidget(self.clear_log_button)
        log_control_layout.addWidget(self.export_log_button)
        log_control_layout.addStretch()
        log_layout.addLayout(log_control_layout)

        bottom_layout.addWidget(log_group)
        splitter.addWidget(bottom_widget)

        splitter.setSizes([600, 300])
        main_layout.addWidget(splitter)

    def _create_menu_bar(self):
        menubar = self.menuBar()

        file_menu = menubar.addMenu("文件(&F)")

        export_action = QAction("导出数据", self)
        export_action.setShortcut("Ctrl+E")
        export_action.triggered.connect(self._export_data)
        file_menu.addAction(export_action)

        file_menu.addSeparator()

        exit_action = QAction("退出", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        tool_menu = menubar.addMenu("工具(&T)")

        scan_action = QAction("扫描文件夹", self)
        scan_action.triggered.connect(self._quick_scan)
        tool_menu.addAction(scan_action)

        tool_menu.addSeparator()

        clear_db_action = QAction("清除数据库", self)
        clear_db_action.triggered.connect(self._clear_database)
        tool_menu.addAction(clear_db_action)

        help_menu = menubar.addMenu("帮助(&H)")

        about_action = QAction("关于", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _create_tool_bar(self):
        toolbar = self.addToolBar("主工具栏")
        toolbar.setMovable(False)

        scan_action = QAction("扫描", self)
        scan_action.triggered.connect(self._quick_scan)
        toolbar.addAction(scan_action)

        toolbar.addSeparator()

        export_action = QAction("导出", self)
        export_action.triggered.connect(self._export_data)
        toolbar.addAction(export_action)

    def _create_status_bar(self):
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        self.status_monitor_label = QLabel("监控状态: 未启动")
        self.status_bar.addWidget(self.status_monitor_label)

        self.status_bar.addPermanentWidget(QLabel(f"版本: 1.0.0"))

    def _create_monitor_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        control_group = QGroupBox("监控文件夹")
        control_layout = QVBoxLayout(control_group)

        add_remove_layout = QHBoxLayout()
        self.add_folder_button = QPushButton("添加文件夹")
        self.remove_folder_button = QPushButton("移除选中")
        self.start_monitor_button = QPushButton("开始监控")
        self.stop_monitor_button = QPushButton("停止监控")
        self.stop_monitor_button.setEnabled(False)

        add_remove_layout.addWidget(self.add_folder_button)
        add_remove_layout.addWidget(self.remove_folder_button)
        add_remove_layout.addStretch()
        add_remove_layout.addWidget(self.start_monitor_button)
        add_remove_layout.addWidget(self.stop_monitor_button)
        control_layout.addLayout(add_remove_layout)

        self.monitor_list = QListWidget()
        self.monitor_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        control_layout.addWidget(self.monitor_list)

        layout.addWidget(control_group)

        events_group = QGroupBox("监控事件")
        events_layout = QVBoxLayout(events_group)

        self.events_table = QTableWidget()
        self.events_table.setColumnCount(4)
        self.events_table.setHorizontalHeaderLabels(["时间", "事件类型", "文件路径", "详情"])
        self.events_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.events_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.events_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.events_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)

        events_layout.addWidget(self.events_table)

        events_control_layout = QHBoxLayout()
        self.clear_events_button = QPushButton("清空事件")
        events_control_layout.addWidget(self.clear_events_button)
        events_control_layout.addStretch()
        events_layout.addLayout(events_control_layout)

        layout.addWidget(events_group)

        self.tab_widget.addTab(widget, "文件夹监控")

    def _create_organize_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        source_group = QGroupBox("源文件夹")
        source_layout = QHBoxLayout(source_group)

        self.source_path_edit = QLineEdit()
        self.source_path_edit.setPlaceholderText("选择要整理的源文件夹")
        self.browse_source_button = QPushButton("浏览...")
        source_layout.addWidget(self.source_path_edit)
        source_layout.addWidget(self.browse_source_button)
        layout.addWidget(source_group)

        target_group = QGroupBox("目标文件夹")
        target_layout = QHBoxLayout(target_group)

        self.target_path_edit = QLineEdit()
        self.target_path_edit.setPlaceholderText("选择整理后的目标文件夹")
        self.browse_target_button = QPushButton("浏览...")
        target_layout.addWidget(self.target_path_edit)
        target_layout.addWidget(self.browse_target_button)
        layout.addWidget(target_group)

        options_group = QGroupBox("整理选项")
        options_layout = QVBoxLayout(options_group)

        organize_by_layout = QHBoxLayout()
        organize_by_label = QLabel("整理方式:")
        self.organize_by_combo = QComboBox()
        self.organize_by_combo.addItems(["按文件扩展名", "按文件类型", "按修改日期"])
        self.organize_by_combo.setMinimumWidth(150)
        self.organize_by_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        organize_by_layout.addWidget(organize_by_label)
        organize_by_layout.addWidget(self.organize_by_combo)
        organize_by_layout.addStretch()
        options_layout.addLayout(organize_by_layout)

        check_layout = QHBoxLayout()
        self.recursive_check = QCheckBox("包含子文件夹")
        self.recursive_check.setChecked(True)
        self.dry_run_check = QCheckBox("预览模式（不实际移动文件）")
        self.dry_run_check.setChecked(False)
        check_layout.addWidget(self.recursive_check)
        check_layout.addWidget(self.dry_run_check)
        check_layout.addStretch()
        options_layout.addLayout(check_layout)

        layout.addWidget(options_group)

        action_group = QGroupBox("操作")
        action_layout = QHBoxLayout(action_group)

        self.preview_organize_button = QPushButton("预览整理结果")
        self.start_organize_button = QPushButton("开始整理")
        action_layout.addWidget(self.preview_organize_button)
        action_layout.addWidget(self.start_organize_button)
        action_layout.addStretch()

        layout.addWidget(action_group)

        result_group = QGroupBox("整理结果预览")
        result_layout = QVBoxLayout(result_group)

        self.organize_result_table = QTableWidget()
        self.organize_result_table.setColumnCount(3)
        self.organize_result_table.setHorizontalHeaderLabels(["源文件", "目标位置", "状态"])
        self.organize_result_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.organize_result_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.organize_result_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)

        result_layout.addWidget(self.organize_result_table)
        layout.addWidget(result_group)

        self.tab_widget.addTab(widget, "批量文件整理")

    def _create_hash_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        source_group = QGroupBox("选择文件/文件夹")
        source_layout = QVBoxLayout(source_group)

        file_select_layout = QHBoxLayout()
        self.hash_path_edit = QLineEdit()
        self.hash_path_edit.setPlaceholderText("选择文件或文件夹来计算哈希值")
        self.browse_hash_file_button = QPushButton("选择文件")
        self.browse_hash_folder_button = QPushButton("选择文件夹")
        file_select_layout.addWidget(self.hash_path_edit)
        file_select_layout.addWidget(self.browse_hash_file_button)
        file_select_layout.addWidget(self.browse_hash_folder_button)
        source_layout.addLayout(file_select_layout)

        hash_options_layout = QHBoxLayout()
        self.md5_check = QCheckBox("计算 MD5")
        self.md5_check.setChecked(True)
        self.sha256_check = QCheckBox("计算 SHA-256")
        self.sha256_check.setChecked(True)
        self.recursive_hash_check = QCheckBox("递归扫描子文件夹")
        self.recursive_hash_check.setChecked(True)
        hash_options_layout.addWidget(self.md5_check)
        hash_options_layout.addWidget(self.sha256_check)
        hash_options_layout.addWidget(self.recursive_hash_check)
        hash_options_layout.addStretch()
        source_layout.addLayout(hash_options_layout)

        layout.addWidget(source_group)

        action_group = QGroupBox("操作")
        action_layout = QHBoxLayout(action_group)

        self.start_hash_button = QPushButton("开始计算哈希")
        self.verify_hash_button = QPushButton("校验哈希")
        action_layout.addWidget(self.start_hash_button)
        action_layout.addWidget(self.verify_hash_button)
        action_layout.addStretch()

        layout.addWidget(action_group)

        result_group = QGroupBox("哈希结果")
        result_layout = QVBoxLayout(result_group)

        self.hash_result_table = QTableWidget()
        self.hash_result_table.setColumnCount(4)
        self.hash_result_table.setHorizontalHeaderLabels(["文件名", "大小", "MD5", "SHA-256"])
        self.hash_result_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.hash_result_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.hash_result_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.hash_result_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        result_layout.addWidget(self.hash_result_table)

        result_control_layout = QHBoxLayout()
        self.copy_hash_button = QPushButton("复制选中的哈希")
        self.export_hash_button = QPushButton("导出哈希结果")
        result_control_layout.addWidget(self.copy_hash_button)
        result_control_layout.addWidget(self.export_hash_button)
        result_control_layout.addStretch()
        result_layout.addLayout(result_control_layout)

        layout.addWidget(result_group)

        self.tab_widget.addTab(widget, "文件哈希校验")

    def _create_duplicate_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        source_group = QGroupBox("搜索范围")
        source_layout = QVBoxLayout(source_group)

        folder_select_layout = QHBoxLayout()
        self.duplicate_path_edit = QLineEdit()
        self.duplicate_path_edit.setPlaceholderText("选择要搜索重复文件的文件夹")
        self.browse_duplicate_button = QPushButton("浏览...")
        folder_select_layout.addWidget(self.duplicate_path_edit)
        folder_select_layout.addWidget(self.browse_duplicate_button)
        source_layout.addLayout(folder_select_layout)

        options_layout = QHBoxLayout()
        self.recursive_dup_check = QCheckBox("包含子文件夹")
        self.recursive_dup_check.setChecked(True)
        self.ignore_small_check = QCheckBox("忽略小于")
        self.min_size_spin = QSpinBox()
        self.min_size_spin.setRange(0, 1024 * 1024)
        self.min_size_spin.setValue(0)
        self.min_size_spin.setSuffix(" KB")
        options_layout.addWidget(self.recursive_dup_check)
        options_layout.addWidget(self.ignore_small_check)
        options_layout.addWidget(self.min_size_spin)
        options_layout.addStretch()
        source_layout.addLayout(options_layout)

        layout.addWidget(source_group)

        action_group = QGroupBox("操作")
        action_layout = QHBoxLayout(action_group)

        self.find_duplicates_button = QPushButton("查找重复文件")
        action_layout.addWidget(self.find_duplicates_button)
        action_layout.addStretch()

        layout.addWidget(action_group)

        result_group = QGroupBox("重复文件结果")
        result_layout = QVBoxLayout(result_group)

        stats_layout = QHBoxLayout()
        self.dup_stats_label = QLabel("找到 0 组重复文件，共 0 个文件")
        stats_layout.addWidget(self.dup_stats_label)
        stats_layout.addStretch()
        result_layout.addLayout(stats_layout)

        self.duplicate_result_table = QTableWidget()
        self.duplicate_result_table.setColumnCount(5)
        self.duplicate_result_table.setHorizontalHeaderLabels(
            ["选择", "组号", "文件名", "大小", "路径"]
        )
        self.duplicate_result_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.duplicate_result_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.duplicate_result_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.duplicate_result_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.duplicate_result_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)

        result_layout.addWidget(self.duplicate_result_table)

        action_bottom_layout = QHBoxLayout()
        self.select_all_dup_button = QPushButton("全选（每组保留一个）")
        self.delete_selected_button = QPushButton("删除选中文件")
        self.delete_selected_button.setStyleSheet("background-color: #ff6b6b; color: white;")
        action_bottom_layout.addWidget(self.select_all_dup_button)
        action_bottom_layout.addWidget(self.delete_selected_button)
        action_bottom_layout.addStretch()
        result_layout.addLayout(action_bottom_layout)

        layout.addWidget(result_group)

        self.tab_widget.addTab(widget, "重复文件清理")

    def _create_logs_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        filter_group = QGroupBox("筛选条件")
        filter_layout = QHBoxLayout(filter_group)

        type_label = QLabel("错误类型:")
        self.log_type_combo = QComboBox()
        self.log_type_combo.addItems(["全部", "扫描错误", "哈希错误", "整理错误", "删除错误", "监控错误"])
        filter_layout.addWidget(type_label)
        filter_layout.addWidget(self.log_type_combo)

        self.refresh_logs_button = QPushButton("刷新")
        filter_layout.addWidget(self.refresh_logs_button)
        filter_layout.addStretch()

        layout.addWidget(filter_group)

        self.logs_table = QTableWidget()
        self.logs_table.setColumnCount(5)
        self.logs_table.setHorizontalHeaderLabels(["ID", "时间", "类型", "错误信息", "文件路径"])
        self.logs_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.logs_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.logs_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.logs_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.logs_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)

        layout.addWidget(self.logs_table)

        action_layout = QHBoxLayout()
        self.clear_logs_button = QPushButton("清空所有日志")
        self.export_logs_button = QPushButton("导出日志")
        action_layout.addWidget(self.clear_logs_button)
        action_layout.addWidget(self.export_logs_button)
        action_layout.addStretch()

        layout.addLayout(action_layout)

        self.tab_widget.addTab(widget, "错误日志")

    def _init_connections(self):
        self.add_folder_button.clicked.connect(self._add_monitored_folder)
        self.remove_folder_button.clicked.connect(self._remove_monitored_folder)
        self.start_monitor_button.clicked.connect(self._start_monitoring)
        self.stop_monitor_button.clicked.connect(self._stop_monitoring)
        self.clear_events_button.clicked.connect(self._clear_monitor_events)

        self.browse_source_button.clicked.connect(self._browse_source_folder)
        self.browse_target_button.clicked.connect(self._browse_target_folder)
        self.preview_organize_button.clicked.connect(self._preview_organize)
        self.start_organize_button.clicked.connect(self._start_organize)

        self.browse_hash_file_button.clicked.connect(self._browse_hash_file)
        self.browse_hash_folder_button.clicked.connect(self._browse_hash_folder)
        self.start_hash_button.clicked.connect(self._start_hash_calculation)
        self.verify_hash_button.clicked.connect(self._verify_hash)
        self.copy_hash_button.clicked.connect(self._copy_selected_hash)
        self.export_hash_button.clicked.connect(self._export_hash_results)

        self.browse_duplicate_button.clicked.connect(self._browse_duplicate_folder)
        self.find_duplicates_button.clicked.connect(self._find_duplicates)
        self.select_all_dup_button.clicked.connect(self._select_duplicates_smart)
        self.delete_selected_button.clicked.connect(self._delete_selected_duplicates)

        self.refresh_logs_button.clicked.connect(self._refresh_logs)
        self.clear_logs_button.clicked.connect(self._clear_all_logs)
        self.export_logs_button.clicked.connect(self._export_error_logs)

        self.start_button.clicked.connect(self._start_current_task)
        self.pause_button.clicked.connect(self._pause_current_task)
        self.stop_button.clicked.connect(self._stop_current_task)

        self.clear_log_button.clicked.connect(self._clear_real_time_log)
        self.export_log_button.clicked.connect(self._export_real_time_log)

        self.monitor.log_signal.connect(self._append_log)
        self.monitor.error_signal.connect(self._handle_error)
        self.monitor.file_changed_signal.connect(self._on_monitor_event)

    def _load_monitored_folders(self):
        folders = self.db.get_monitored_folders()
        for folder in folders:
            if os.path.exists(folder):
                self.monitor_list.addItem(folder)

    @pyqtSlot(str)
    def _append_log(self, message):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_message = f"[{timestamp}] {message}"
        self.log_text.append(log_message)
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    @pyqtSlot(str, str)
    def _handle_error(self, error_type, error_message):
        self.db.log_error(error_type, error_message)
        self._append_log(f"[错误] {error_type}: {error_message}")
        self.status_bar.showMessage(f"错误: {error_type}", 5000)

    @pyqtSlot(int, int, str)
    def _on_progress(self, current, total, message):
        if total > 0:
            percentage = int(current / total * 100)
            self.progress_bar.setValue(percentage)
            self.progress_details_label.setText(f"{current}/{total}")
        if message:
            self.progress_label.setText(f"当前任务: {message}")

    @pyqtSlot(bool, str)
    def _on_task_finished(self, success, message):
        if success:
            self._append_log(f"[完成] {message}")
            self.status_bar.showMessage(f"完成: {message}", 5000)
        else:
            self._append_log(f"[失败] {message}")
            self.status_bar.showMessage(f"失败: {message}", 5000)

        self.progress_bar.setValue(0)
        self.progress_label.setText("当前任务: 无")
        self.progress_details_label.setText("")
        self.start_button.setEnabled(True)
        self.pause_button.setEnabled(False)
        self.stop_button.setEnabled(False)
        self.current_worker = None

    def _start_worker(self, worker, task_name, result_handler=None):
        if self.current_worker and self.current_worker.isRunning():
            reply = QMessageBox.question(
                self, "任务运行中",
                "当前有任务正在运行，是否停止当前任务并开始新任务？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.No:
                return
            self._stop_current_task()

        self.current_worker = worker
        self.current_worker.progress_signal.connect(self._on_progress)
        self.current_worker.finished_signal.connect(self._on_task_finished)
        self.current_worker.error_signal.connect(self._handle_error)
        self.current_worker.log_signal.connect(self._append_log)
        
        if result_handler:
            self.current_worker.result_signal.connect(result_handler)

        self.current_worker.start()
        self.progress_label.setText(f"当前任务: {task_name}")
        self.start_button.setEnabled(False)
        self.pause_button.setEnabled(True)
        self.stop_button.setEnabled(True)
        self.status_bar.showMessage(f"正在执行: {task_name}")

    def _start_current_task(self):
        pass

    def _pause_current_task(self):
        if self.current_worker and self.current_worker.isRunning():
            if self.pause_button.text() == "暂停":
                self.current_worker.pause()
                self.pause_button.setText("继续")
                self.status_bar.showMessage("任务已暂停")
            else:
                self.current_worker.resume()
                self.pause_button.setText("暂停")
                self.status_bar.showMessage("任务继续执行")

    def _stop_current_task(self):
        if self.current_worker and self.current_worker.isRunning():
            reply = QMessageBox.question(
                self, "确认停止",
                "确定要停止当前任务吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.current_worker.stop()
                self.status_bar.showMessage("正在停止任务...")

    def _add_monitored_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择要监控的文件夹")
        if folder:
            if self.monitor.add_folder(folder):
                self.db.add_monitored_folder(folder)
                self.monitor_list.addItem(folder)
                self._append_log(f"已添加监控文件夹: {folder}")

    def _remove_monitored_folder(self):
        selected_items = self.monitor_list.selectedItems()
        for item in selected_items:
            folder = item.text()
            self.monitor.remove_folder(folder)
            self.db.remove_monitored_folder(folder)
            self.monitor_list.takeItem(self.monitor_list.row(item))
            self._append_log(f"已移除监控文件夹: {folder}")

    def _start_monitoring(self):
        folders = [self.monitor_list.item(i).text() for i in range(self.monitor_list.count())]
        for folder in folders:
            if not self.monitor.is_monitoring(folder):
                self.monitor.add_folder(folder)

        self.monitor.start()
        self.start_monitor_button.setEnabled(False)
        self.stop_monitor_button.setEnabled(True)
        self.status_monitor_label.setText("监控状态: 运行中")
        self._append_log("文件夹监控已启动")

    def _stop_monitoring(self):
        self.monitor.stop_all()
        self.start_monitor_button.setEnabled(True)
        self.stop_monitor_button.setEnabled(False)
        self.status_monitor_label.setText("监控状态: 已停止")
        self._append_log("文件夹监控已停止")

    def _clear_monitor_events(self):
        self.events_table.setRowCount(0)
        self._append_log("监控事件已清空")

    @pyqtSlot(str, str, str)
    def _on_monitor_event(self, event_type, file_path, source_path):
        row = self.events_table.rowCount()
        self.events_table.insertRow(row)

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.events_table.setItem(row, 0, QTableWidgetItem(timestamp))

        event_names = {
            'created': '文件创建',
            'deleted': '文件删除',
            'modified': '文件修改',
            'moved': '文件重命名'
        }
        self.events_table.setItem(row, 1, QTableWidgetItem(event_names.get(event_type, event_type)))
        self.events_table.setItem(row, 2, QTableWidgetItem(file_path))

        if event_type == 'moved':
            self.events_table.setItem(row, 3, QTableWidgetItem(f"从: {source_path}"))
        else:
            self.events_table.setItem(row, 3, QTableWidgetItem(""))

    def _browse_source_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择源文件夹")
        if folder:
            self.source_path_edit.setText(folder)

    def _browse_target_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择目标文件夹")
        if folder:
            self.target_path_edit.setText(folder)

    def _preview_organize(self):
        source = self.source_path_edit.text().strip()
        target = self.target_path_edit.text().strip()

        if not source or not os.path.exists(source):
            QMessageBox.warning(self, "警告", "请选择有效的源文件夹")
            return

        if not target:
            QMessageBox.warning(self, "警告", "请选择目标文件夹")
            return

        organize_by_map = {
            0: 'extension',
            1: 'type',
            2: 'date'
        }
        organize_by = organize_by_map.get(self.organize_by_combo.currentIndex(), 'extension')

        worker = FileOrganizerWorker(source, target, organize_by, dry_run=True)
        self._start_worker(worker, "预览文件整理", self._on_organize_result)

    def _start_organize(self):
        source = self.source_path_edit.text().strip()
        target = self.target_path_edit.text().strip()

        if not source or not os.path.exists(source):
            QMessageBox.warning(self, "警告", "请选择有效的源文件夹")
            return

        if not target:
            QMessageBox.warning(self, "警告", "请选择目标文件夹")
            return

        if source == target:
            QMessageBox.warning(self, "警告", "源文件夹和目标文件夹不能相同")
            return

        reply = QMessageBox.question(
            self, "确认整理",
            f"确定要整理文件吗？\n源: {source}\n目标: {target}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        organize_by_map = {
            0: 'extension',
            1: 'type',
            2: 'date'
        }
        organize_by = organize_by_map.get(self.organize_by_combo.currentIndex(), 'extension')

        worker = FileOrganizerWorker(source, target, organize_by, dry_run=False)
        self._start_worker(worker, "文件整理", self._on_organize_result)

    @pyqtSlot(object)
    def _on_organize_result(self, results):
        if not results:
            return
        
        self.organize_result_table.setRowCount(0)
        self.organize_result_table.setRowCount(len(results))
        
        for row, result in enumerate(results):
            source = result.get('source', '')
            target = result.get('target', '')
            status = result.get('status', '')
            
            self.organize_result_table.setItem(row, 0, QTableWidgetItem(source))
            self.organize_result_table.setItem(row, 1, QTableWidgetItem(target))
            self.organize_result_table.setItem(row, 2, QTableWidgetItem(status))
        
        self._append_log(f"整理结果已显示，共 {len(results)} 个文件")

    def _browse_hash_file(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择文件")
        if files:
            self.hash_path_edit.setText("; ".join(files))

    def _browse_hash_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if folder:
            self.hash_path_edit.setText(folder)

    def _start_hash_calculation(self):
        path = self.hash_path_edit.text().strip()
        if not path:
            QMessageBox.warning(self, "警告", "请选择文件或文件夹")
            return

        files = []
        paths = path.split("; ")
        for p in paths:
            p = p.strip()
            if os.path.isfile(p):
                files.append(p)
            elif os.path.isdir(p):
                if self.recursive_hash_check.isChecked():
                    for root, dirs, filenames in os.walk(p):
                        for filename in filenames:
                            files.append(os.path.join(root, filename))
                else:
                    for filename in os.listdir(p):
                        full_path = os.path.join(p, filename)
                        if os.path.isfile(full_path):
                            files.append(full_path)

        if not files:
            QMessageBox.warning(self, "警告", "没有找到任何文件")
            return

        reply = QMessageBox.question(
            self, "确认计算",
            f"确定要计算 {len(files)} 个文件的哈希值吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        worker = HashCalculatorWorker(
            files,
            calculate_md5=self.md5_check.isChecked(),
            calculate_sha256=self.sha256_check.isChecked()
        )
        self._start_worker(worker, "哈希值计算", self._on_hash_result)

    def _verify_hash(self):
        QMessageBox.information(self, "功能", "哈希校验功能开发中")

    @pyqtSlot(object)
    def _on_hash_result(self, results):
        if not results:
            return
        
        self.hash_result_table.setRowCount(0)
        self.hash_result_table.setRowCount(len(results))
        
        for row, result in enumerate(results):
            file_name = result.get('file_name', '')
            file_size = result.get('file_size', 0)
            hash_md5 = result.get('hash_md5', '') or ''
            hash_sha256 = result.get('hash_sha256', '') or ''
            
            self.hash_result_table.setItem(row, 0, QTableWidgetItem(file_name))
            self.hash_result_table.setItem(row, 1, QTableWidgetItem(self._format_size(file_size)))
            self.hash_result_table.setItem(row, 2, QTableWidgetItem(hash_md5))
            self.hash_result_table.setItem(row, 3, QTableWidgetItem(hash_sha256))
        
        self._append_log(f"哈希结果已显示，共 {len(results)} 个文件")

    def _format_size(self, size):
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024.0:
                return f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{size:.1f} PB"

    def _copy_selected_hash(self):
        selected = self.hash_result_table.selectedItems()
        if selected:
            text = selected[0].text()
            clipboard = QApplication.clipboard()
            clipboard.setText(text)
            self._append_log(f"已复制到剪贴板: {text[:50]}...")

    def _export_hash_results(self):
        if self.hash_result_table.rowCount() == 0:
            QMessageBox.warning(self, "警告", "没有数据可导出")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出哈希结果", "",
            "CSV文件 (*.csv);;JSON文件 (*.json)"
        )
        if file_path:
            try:
                data = []
                for row in range(self.hash_result_table.rowCount()):
                    row_data = {
                        '文件名': self.hash_result_table.item(row, 0).text(),
                        '大小': self.hash_result_table.item(row, 1).text(),
                        'MD5': self.hash_result_table.item(row, 2).text(),
                        'SHA-256': self.hash_result_table.item(row, 3).text()
                    }
                    data.append(row_data)

                if file_path.endswith('.csv'):
                    with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                        writer = csv.DictWriter(f, fieldnames=['文件名', '大小', 'MD5', 'SHA-256'])
                        writer.writeheader()
                        writer.writerows(data)
                else:
                    with open(file_path, 'w', encoding='utf-8') as f:
                        json.dump(data, f, ensure_ascii=False, indent=2)

                self._append_log(f"哈希结果已导出到: {file_path}")
                QMessageBox.information(self, "成功", f"数据已导出到: {file_path}")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败: {str(e)}")

    def _browse_duplicate_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择要搜索的文件夹")
        if folder:
            self.duplicate_path_edit.setText(folder)

    def _find_duplicates(self):
        path = self.duplicate_path_edit.text().strip()
        if not path or not os.path.exists(path):
            QMessageBox.warning(self, "警告", "请选择有效的文件夹")
            return

        files = []
        if self.recursive_dup_check.isChecked():
            for root, dirs, filenames in os.walk(path):
                for filename in filenames:
                    full_path = os.path.join(root, filename)
                    try:
                        size = os.path.getsize(full_path)
                        min_size = self.min_size_spin.value() * 1024 if self.ignore_small_check.isChecked() else 0
                        if size >= min_size:
                            files.append(full_path)
                    except:
                        pass
        else:
            for filename in os.listdir(path):
                full_path = os.path.join(path, filename)
                if os.path.isfile(full_path):
                    try:
                        size = os.path.getsize(full_path)
                        min_size = self.min_size_spin.value() * 1024 if self.ignore_small_check.isChecked() else 0
                        if size >= min_size:
                            files.append(full_path)
                    except:
                        pass

        if len(files) < 2:
            QMessageBox.warning(self, "警告", "文件数量太少，无法查找重复文件")
            return

        reply = QMessageBox.question(
            self, "确认查找",
            f"确定要在 {len(files)} 个文件中查找重复文件吗？\n这可能需要一些时间。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        worker = DuplicateFinderWorker(files)
        self._start_worker(worker, "查找重复文件", self._on_duplicate_result)

    @pyqtSlot(object)
    def _on_duplicate_result(self, results):
        if not results:
            self.dup_stats_label.setText("找到 0 组重复文件，共 0 个文件")
            return
        
        self.duplicate_result_table.setRowCount(0)
        
        total_files = 0
        row = 0
        for group_num, dup_group in enumerate(results, 1):
            files = dup_group.get('files', [])
            file_size = dup_group.get('file_size', 0)
            
            for file_path in files:
                self.duplicate_result_table.insertRow(row)
                
                check_item = QTableWidgetItem()
                check_item.setCheckState(Qt.CheckState.Unchecked)
                self.duplicate_result_table.setItem(row, 0, check_item)
                
                self.duplicate_result_table.setItem(row, 1, QTableWidgetItem(str(group_num)))
                self.duplicate_result_table.setItem(row, 2, QTableWidgetItem(Path(file_path).name))
                self.duplicate_result_table.setItem(row, 3, QTableWidgetItem(self._format_size(file_size)))
                self.duplicate_result_table.setItem(row, 4, QTableWidgetItem(file_path))
                
                row += 1
                total_files += 1
        
        self.dup_stats_label.setText(f"找到 {len(results)} 组重复文件，共 {total_files} 个文件")
        self._append_log(f"重复文件结果已显示，共 {len(results)} 组，{total_files} 个文件")

    def _select_duplicates_smart(self):
        if self.duplicate_result_table.rowCount() == 0:
            return

        current_group = None
        group_selected = False

        for row in range(self.duplicate_result_table.rowCount()):
            group_item = self.duplicate_result_table.item(row, 1)
            if group_item:
                group = group_item.text()
                if group != current_group:
                    current_group = group
                    group_selected = False

                check_item = self.duplicate_result_table.item(row, 0)
                if check_item:
                    if not group_selected:
                        check_item.setCheckState(Qt.CheckState.Unchecked)
                        group_selected = True
                    else:
                        check_item.setCheckState(Qt.CheckState.Checked)

    def _delete_selected_duplicates(self):
        files_to_delete = []
        for row in range(self.duplicate_result_table.rowCount()):
            check_item = self.duplicate_result_table.item(row, 0)
            if check_item and check_item.checkState() == Qt.CheckState.Checked:
                path_item = self.duplicate_result_table.item(row, 4)
                if path_item:
                    files_to_delete.append(path_item.text())

        if not files_to_delete:
            QMessageBox.warning(self, "警告", "请先选择要删除的文件")
            return

        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除 {len(files_to_delete)} 个文件吗？\n此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        worker = FileDeleterWorker(files_to_delete, delete_permanently=True)
        self._start_worker(worker, "删除重复文件")

    def _refresh_logs(self):
        logs = self.db.get_error_logs(limit=500)
        self.logs_table.setRowCount(0)

        for log in logs:
            row = self.logs_table.rowCount()
            self.logs_table.insertRow(row)
            self.logs_table.setItem(row, 0, QTableWidgetItem(str(log[0])))
            self.logs_table.setItem(row, 1, QTableWidgetItem(log[4] or ""))
            self.logs_table.setItem(row, 2, QTableWidgetItem(log[1] or ""))
            self.logs_table.setItem(row, 3, QTableWidgetItem(log[2] or ""))
            self.logs_table.setItem(row, 4, QTableWidgetItem(log[3] or ""))

        self._append_log(f"已刷新错误日志，共 {len(logs)} 条记录")

    def _clear_all_logs(self):
        reply = QMessageBox.question(
            self, "确认清空",
            "确定要清空所有错误日志吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.clear_all_data()
            self.logs_table.setRowCount(0)
            self._append_log("错误日志已清空")

    def _export_error_logs(self):
        logs = self.db.get_error_logs(limit=10000)
        if not logs:
            QMessageBox.warning(self, "警告", "没有日志可导出")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出错误日志", "",
            "CSV文件 (*.csv);;JSON文件 (*.json)"
        )
        if file_path:
            try:
                data = []
                for log in logs:
                    row_data = {
                        'ID': log[0],
                        '时间': log[4] or "",
                        '类型': log[1] or "",
                        '错误信息': log[2] or "",
                        '文件路径': log[3] or ""
                    }
                    data.append(row_data)

                if file_path.endswith('.csv'):
                    with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                        writer = csv.DictWriter(f, fieldnames=['ID', '时间', '类型', '错误信息', '文件路径'])
                        writer.writeheader()
                        writer.writerows(data)
                else:
                    with open(file_path, 'w', encoding='utf-8') as f:
                        json.dump(data, f, ensure_ascii=False, indent=2)

                self._append_log(f"错误日志已导出到: {file_path}")
                QMessageBox.information(self, "成功", f"数据已导出到: {file_path}")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败: {str(e)}")

    def _quick_scan(self):
        folder = QFileDialog.getExistingDirectory(self, "选择要扫描的文件夹")
        if folder:
            worker = FileScannerWorker(folder, recursive=True)
            self._start_worker(worker, f"扫描文件夹: {folder}")

    def _clear_database(self):
        reply = QMessageBox.question(
            self, "确认清除",
            "确定要清除数据库中的所有数据吗？\n此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.clear_all_data()
            self._append_log("数据库已清空")
            QMessageBox.information(self, "成功", "数据库已清空")

    def _export_data(self):
        current_tab = self.tab_widget.currentIndex()
        if current_tab == 2:
            self._export_hash_results()
        elif current_tab == 4:
            self._export_error_logs()
        else:
            QMessageBox.information(self, "提示", "请选择要导出的数据标签页")

    def _show_about(self):
        QMessageBox.about(
            self, "关于文件管理工具",
            "文件管理工具 v1.0.0\n\n"
            "功能:\n"
            "- 文件夹实时监控\n"
            "- 批量文件整理\n"
            "- 文件哈希校验\n"
            "- 重复文件识别清理\n\n"
            "使用 PyQt6 构建"
        )

    def _clear_real_time_log(self):
        self.log_text.clear()

    def _export_real_time_log(self):
        content = self.log_text.toPlainText()
        if not content:
            QMessageBox.warning(self, "警告", "没有日志可导出")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出实时日志", "",
            "文本文件 (*.txt)"
        )
        if file_path:
            try:
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                self._append_log(f"实时日志已导出到: {file_path}")
                QMessageBox.information(self, "成功", f"日志已导出到: {file_path}")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败: {str(e)}")

    def closeEvent(self, event):
        if self.current_worker and self.current_worker.isRunning():
            reply = QMessageBox.question(
                self, "确认退出",
                "有任务正在运行，确定要退出吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.No:
                event.ignore()
                return
            self.current_worker.stop()

        self.monitor.stop_all()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')

    window = FileManagerApp()
    window.show()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()
