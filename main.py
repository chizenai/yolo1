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
    QMenuBar, QMenu, QToolBar, QDateEdit, QDoubleSpinBox, QScrollArea,
    QSizePolicy, QStackedWidget, QInputDialog
)
from PyQt6.QtCore import Qt, QTimer, pyqtSlot, QDate, QSize
from PyQt6.QtGui import QAction, QIcon, QFont, QColor, QBrush, QPixmap, QImage, QImageReader

from database import DatabaseManager
from workers import (
    BaseWorker, FileScannerWorker, HashCalculatorWorker,
    FileOrganizerWorker, DuplicateFinderWorker, FileDeleterWorker,
    FileSearchWorker, FileRenamerWorker, DiskAnalyzerWorker
)
from file_monitor import FolderMonitor


class DragDropListWidget(QListWidget):
    file_dropped = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QListWidget.DragDropMode.DropOnly)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                file_path = url.toLocalFile()
                if os.path.exists(file_path):
                    if self.file_dropped:
                        self.file_dropped(file_path)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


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
        self._refresh_quick_access_list()

        self.status_bar.showMessage("就绪")

    def _init_ui(self):
        self._create_menu_bar()
        self._create_tool_bar()
        self._create_status_bar()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)

        left_panel = QWidget()
        left_panel.setMaximumWidth(280)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(5, 5, 5, 5)

        quick_access_group = QGroupBox("快速访问")
        quick_access_layout = QVBoxLayout(quick_access_group)

        self.quick_access_list = DragDropListWidget()
        self.quick_access_list.setAcceptDrops(True)
        self.quick_access_list.setDragEnabled(True)
        self.quick_access_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.quick_access_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        quick_access_layout.addWidget(self.quick_access_list)

        quick_access_buttons = QHBoxLayout()
        self.add_to_quick_access_button = QPushButton("添加")
        self.refresh_quick_access_button = QPushButton("刷新")
        quick_access_buttons.addWidget(self.add_to_quick_access_button)
        quick_access_buttons.addWidget(self.refresh_quick_access_button)
        quick_access_layout.addLayout(quick_access_buttons)

        left_layout.addWidget(quick_access_group)

        history_group = QGroupBox("历史记录")
        history_layout = QVBoxLayout(history_group)

        self.history_list = QListWidget()
        self.history_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.history_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        history_layout.addWidget(self.history_list)

        history_buttons = QHBoxLayout()
        self.clear_history_button = QPushButton("清空历史")
        history_buttons.addWidget(self.clear_history_button)
        history_layout.addLayout(history_buttons)

        left_layout.addWidget(history_group)

        main_layout.addWidget(left_panel)

        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Orientation.Vertical)

        top_widget = QWidget()
        top_layout = QVBoxLayout(top_widget)

        self.tab_widget = QTabWidget()
        self._create_search_tab()
        self._create_rename_tab()
        self._create_preview_tab()
        self._create_analyze_tab()
        self._create_tags_tab()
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
        right_layout.addWidget(splitter)
        main_layout.addWidget(right_widget)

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

    def _create_search_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        search_group = QGroupBox("搜索条件")
        search_layout = QVBoxLayout(search_group)

        path_layout = QHBoxLayout()
        path_label = QLabel("搜索路径:")
        self.search_path_edit = QLineEdit()
        self.search_path_edit.setPlaceholderText("选择要搜索的文件夹")
        self.search_browse_button = QPushButton("浏览...")
        path_layout.addWidget(path_label)
        path_layout.addWidget(self.search_path_edit)
        path_layout.addWidget(self.search_browse_button)
        search_layout.addLayout(path_layout)

        pattern_layout = QHBoxLayout()
        pattern_label = QLabel("文件名称:")
        self.search_pattern_edit = QLineEdit()
        self.search_pattern_edit.setPlaceholderText("输入搜索模式，如: *.txt 或 报告*.pdf")
        
        self.use_regex_check = QCheckBox("正则表达式")
        self.case_sensitive_check = QCheckBox("区分大小写")
        self.recursive_search_check = QCheckBox("包含子文件夹")
        self.recursive_search_check.setChecked(True)
        
        pattern_layout.addWidget(pattern_label)
        pattern_layout.addWidget(self.search_pattern_edit, 1)
        pattern_layout.addWidget(self.use_regex_check)
        pattern_layout.addWidget(self.case_sensitive_check)
        pattern_layout.addWidget(self.recursive_search_check)
        search_layout.addLayout(pattern_layout)

        extension_layout = QHBoxLayout()
        ext_label = QLabel("文件类型:")
        self.search_extension_combo = QComboBox()
        self.search_extension_combo.setEditable(True)
        self.search_extension_combo.addItems([
            "所有文件", "图片文件 (*.jpg;*.png;*.gif;*.bmp)",
            "文档文件 (*.doc;*.docx;*.pdf;*.txt)",
            "视频文件 (*.mp4;*.avi;*.mkv)",
            "音频文件 (*.mp3;*.wav;*.flac)",
            "压缩文件 (*.zip;*.rar;*.7z)",
            "代码文件 (*.py;*.js;*.java;*.cpp)",
            "自定义..."
        ])
        self.search_extension_edit = QLineEdit()
        self.search_extension_edit.setPlaceholderText("多个扩展名用逗号分隔，如: txt,pdf,doc")
        extension_layout.addWidget(ext_label)
        extension_layout.addWidget(self.search_extension_combo)
        extension_layout.addWidget(QLabel("或自定义:"))
        extension_layout.addWidget(self.search_extension_edit)
        extension_layout.addStretch()
        search_layout.addLayout(extension_layout)

        size_date_layout = QHBoxLayout()
        
        size_group = QGroupBox("文件大小范围")
        size_layout = QHBoxLayout(size_group)
        
        size_layout.addWidget(QLabel("最小:"))
        self.min_size_spin = QDoubleSpinBox()
        self.min_size_spin.setRange(0, 1024 * 1024)
        self.min_size_spin.setValue(0)
        self.min_size_spin.setDecimals(1)
        self.min_size_spin.setSuffix(" MB")
        size_layout.addWidget(self.min_size_spin)
        
        size_layout.addWidget(QLabel("最大:"))
        self.max_size_spin = QDoubleSpinBox()
        self.max_size_spin.setRange(0, 1024 * 1024)
        self.max_size_spin.setValue(0)
        self.max_size_spin.setDecimals(1)
        self.max_size_spin.setSuffix(" MB")
        size_layout.addWidget(self.max_size_spin)
        
        self.enable_size_check = QCheckBox("启用大小筛选")
        self.enable_size_check.setChecked(False)
        size_layout.addWidget(self.enable_size_check)
        
        size_date_layout.addWidget(size_group)

        date_group = QGroupBox("修改日期范围")
        date_layout = QHBoxLayout(date_group)
        
        date_layout.addWidget(QLabel("开始:"))
        self.start_date_edit = QDateEdit()
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDate(QDate.currentDate().addDays(-30))
        date_layout.addWidget(self.start_date_edit)
        
        date_layout.addWidget(QLabel("结束:"))
        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDate(QDate.currentDate())
        date_layout.addWidget(self.end_date_edit)
        
        self.enable_date_check = QCheckBox("启用日期筛选")
        self.enable_date_check.setChecked(False)
        date_layout.addWidget(self.enable_date_check)
        
        size_date_layout.addWidget(date_group)
        
        search_layout.addLayout(size_date_layout)

        action_layout = QHBoxLayout()
        self.search_button = QPushButton("开始搜索")
        self.search_button.setMinimumWidth(120)
        self.stop_search_button = QPushButton("停止搜索")
        self.stop_search_button.setMinimumWidth(120)
        self.stop_search_button.setEnabled(False)
        self.clear_search_button = QPushButton("清除结果")
        action_layout.addWidget(self.search_button)
        action_layout.addWidget(self.stop_search_button)
        action_layout.addWidget(self.clear_search_button)
        action_layout.addStretch()
        search_layout.addLayout(action_layout)

        layout.addWidget(search_group)

        result_group = QGroupBox("搜索结果")
        result_layout = QVBoxLayout(result_group)

        stats_layout = QHBoxLayout()
        self.search_stats_label = QLabel("找到 0 个文件")
        stats_layout.addWidget(self.search_stats_label)
        stats_layout.addStretch()
        result_layout.addLayout(stats_layout)

        self.search_result_table = QTableWidget()
        self.search_result_table.setColumnCount(5)
        self.search_result_table.setHorizontalHeaderLabels(["文件名", "大小", "扩展名", "修改日期", "路径"])
        self.search_result_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.search_result_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.search_result_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.search_result_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.search_result_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.search_result_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.search_result_table.setSortingEnabled(True)
        
        result_layout.addWidget(self.search_result_table)

        result_action_layout = QHBoxLayout()
        self.open_selected_button = QPushButton("打开选中文件")
        self.open_location_button = QPushButton("打开所在位置")
        self.export_search_button = QPushButton("导出结果")
        result_action_layout.addWidget(self.open_selected_button)
        result_action_layout.addWidget(self.open_location_button)
        result_action_layout.addWidget(self.export_search_button)
        result_action_layout.addStretch()
        result_layout.addLayout(result_action_layout)

        layout.addWidget(result_group)

        self.tab_widget.addTab(widget, "文件搜索")

    def _create_rename_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        source_group = QGroupBox("选择文件")
        source_layout = QVBoxLayout(source_group)

        select_layout = QHBoxLayout()
        select_label = QLabel("选择方式:")
        self.rename_select_mode = QComboBox()
        self.rename_select_mode.addItems(["选择文件", "选择文件夹"])
        self.rename_path_edit = QLineEdit()
        self.rename_path_edit.setPlaceholderText("点击浏览选择文件或文件夹")
        self.rename_browse_button = QPushButton("浏览...")
        
        select_layout.addWidget(select_label)
        select_layout.addWidget(self.rename_select_mode)
        select_layout.addWidget(self.rename_path_edit, 1)
        select_layout.addWidget(self.rename_browse_button)
        source_layout.addLayout(select_layout)

        file_list_group = QGroupBox("待重命名文件列表")
        file_list_layout = QVBoxLayout(file_list_group)
        
        self.rename_file_list = QListWidget()
        self.rename_file_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        file_list_layout.addWidget(self.rename_file_list)

        file_list_buttons = QHBoxLayout()
        self.rename_add_files_button = QPushButton("添加文件")
        self.rename_remove_selected_button = QPushButton("移除选中")
        self.rename_clear_button = QPushButton("清空列表")
        file_list_buttons.addWidget(self.rename_add_files_button)
        file_list_buttons.addWidget(self.rename_remove_selected_button)
        file_list_buttons.addWidget(self.rename_clear_button)
        file_list_buttons.addStretch()
        file_list_layout.addLayout(file_list_buttons)

        source_layout.addWidget(file_list_group)
        layout.addWidget(source_group)

        rename_mode_group = QGroupBox("重命名模式")
        rename_mode_layout = QVBoxLayout(rename_mode_group)

        mode_radio_layout = QHBoxLayout()
        self.rename_mode_group = QButtonGroup(self)
        
        self.rename_mode_prefix = QRadioButton("添加前缀")
        self.rename_mode_suffix = QRadioButton("添加后缀")
        self.rename_mode_replace = QRadioButton("查找替换")
        self.rename_mode_number = QRadioButton("序号递增")
        self.rename_mode_prefix_number = QRadioButton("前缀+序号")
        self.rename_mode_suffix_number = QRadioButton("后缀+序号")
        
        self.rename_mode_group.addButton(self.rename_mode_prefix, 1)
        self.rename_mode_group.addButton(self.rename_mode_suffix, 2)
        self.rename_mode_group.addButton(self.rename_mode_replace, 3)
        self.rename_mode_group.addButton(self.rename_mode_number, 4)
        self.rename_mode_group.addButton(self.rename_mode_prefix_number, 5)
        self.rename_mode_group.addButton(self.rename_mode_suffix_number, 6)
        
        mode_radio_layout.addWidget(self.rename_mode_prefix)
        mode_radio_layout.addWidget(self.rename_mode_suffix)
        mode_radio_layout.addWidget(self.rename_mode_replace)
        mode_radio_layout.addWidget(self.rename_mode_number)
        mode_radio_layout.addWidget(self.rename_mode_prefix_number)
        mode_radio_layout.addWidget(self.rename_mode_suffix_number)
        mode_radio_layout.addStretch()
        rename_mode_layout.addLayout(mode_radio_layout)

        self.rename_mode_prefix.setChecked(True)

        prefix_suffix_layout = QHBoxLayout()
        prefix_suffix_layout.addWidget(QLabel("前缀:"))
        self.rename_prefix_edit = QLineEdit()
        self.rename_prefix_edit.setPlaceholderText("输入前缀")
        prefix_suffix_layout.addWidget(self.rename_prefix_edit)
        
        prefix_suffix_layout.addWidget(QLabel("后缀:"))
        self.rename_suffix_edit = QLineEdit()
        self.rename_suffix_edit.setPlaceholderText("输入后缀")
        prefix_suffix_layout.addWidget(self.rename_suffix_edit)
        rename_mode_layout.addLayout(prefix_suffix_layout)

        replace_layout = QHBoxLayout()
        replace_layout.addWidget(QLabel("查找:"))
        self.rename_find_edit = QLineEdit()
        self.rename_find_edit.setPlaceholderText("输入要查找的文本")
        replace_layout.addWidget(self.rename_find_edit)
        
        replace_layout.addWidget(QLabel("替换为:"))
        self.rename_replace_edit = QLineEdit()
        self.rename_replace_edit.setPlaceholderText("输入替换后的文本")
        replace_layout.addWidget(self.rename_replace_edit)
        rename_mode_layout.addLayout(replace_layout)

        number_layout = QHBoxLayout()
        number_layout.addWidget(QLabel("起始序号:"))
        self.rename_start_number_spin = QSpinBox()
        self.rename_start_number_spin.setRange(1, 999999)
        self.rename_start_number_spin.setValue(1)
        number_layout.addWidget(self.rename_start_number_spin)
        
        number_layout.addWidget(QLabel("序号格式:"))
        self.rename_number_format_combo = QComboBox()
        self.rename_number_format_combo.addItems(["1位数 (1)", "2位数 (01)", "3位数 (001)", "4位数 (0001)"])
        self.rename_number_format_combo.setCurrentIndex(2)
        number_layout.addWidget(self.rename_number_format_combo)
        
        number_layout.addWidget(QLabel("序号位置:"))
        self.rename_number_position_combo = QComboBox()
        self.rename_number_position_combo.addItems(["开头", "结尾"])
        self.rename_number_position_combo.setCurrentIndex(1)
        number_layout.addWidget(self.rename_number_position_combo)
        number_layout.addStretch()
        rename_mode_layout.addLayout(number_layout)

        layout.addWidget(rename_mode_group)

        preview_group = QGroupBox("重命名预览")
        preview_layout = QVBoxLayout(preview_group)

        self.rename_preview_table = QTableWidget()
        self.rename_preview_table.setColumnCount(3)
        self.rename_preview_table.setHorizontalHeaderLabels(["原文件名", "新文件名", "状态"])
        self.rename_preview_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.rename_preview_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.rename_preview_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        
        preview_layout.addWidget(self.rename_preview_table)

        action_layout = QHBoxLayout()
        self.rename_preview_button = QPushButton("预览重命名")
        self.rename_preview_button.setMinimumWidth(120)
        self.rename_start_button = QPushButton("开始重命名")
        self.rename_start_button.setMinimumWidth(120)
        self.rename_stop_button = QPushButton("停止")
        self.rename_stop_button.setMinimumWidth(100)
        self.rename_stop_button.setEnabled(False)
        
        action_layout.addWidget(self.rename_preview_button)
        action_layout.addWidget(self.rename_start_button)
        action_layout.addWidget(self.rename_stop_button)
        action_layout.addStretch()
        preview_layout.addLayout(action_layout)

        layout.addWidget(preview_group)

        self.tab_widget.addTab(widget, "批量重命名")

    def _create_preview_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        control_group = QGroupBox("文件选择")
        control_layout = QHBoxLayout(control_group)

        select_label = QLabel("选择方式:")
        self.preview_select_mode = QComboBox()
        self.preview_select_mode.addItems(["选择文件", "选择文件夹"])
        self.preview_path_edit = QLineEdit()
        self.preview_path_edit.setPlaceholderText("点击浏览选择文件或文件夹")
        self.preview_browse_button = QPushButton("浏览...")
        
        control_layout.addWidget(select_label)
        control_layout.addWidget(self.preview_select_mode)
        control_layout.addWidget(self.preview_path_edit, 1)
        control_layout.addWidget(self.preview_browse_button)
        layout.addWidget(control_group)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        file_list_group = QGroupBox("文件列表")
        file_list_layout = QVBoxLayout(file_list_group)
        
        self.preview_file_list = QListWidget()
        self.preview_file_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        file_list_layout.addWidget(self.preview_file_list)

        file_list_buttons = QHBoxLayout()
        self.preview_add_files_button = QPushButton("添加文件")
        self.preview_clear_button = QPushButton("清空列表")
        file_list_buttons.addWidget(self.preview_add_files_button)
        file_list_buttons.addWidget(self.preview_clear_button)
        file_list_buttons.addStretch()
        file_list_layout.addLayout(file_list_buttons)

        left_layout.addWidget(file_list_group)
        splitter.addWidget(left_widget)

        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        info_group = QGroupBox("文件信息")
        info_layout = QVBoxLayout(info_group)
        
        info_row_layout = QHBoxLayout()
        self.preview_name_label = QLabel("文件名: -")
        self.preview_size_label = QLabel("大小: -")
        self.preview_type_label = QLabel("类型: -")
        info_row_layout.addWidget(self.preview_name_label)
        info_row_layout.addWidget(self.preview_size_label)
        info_row_layout.addWidget(self.preview_type_label)
        info_row_layout.addStretch()
        info_layout.addLayout(info_row_layout)
        
        right_layout.addWidget(info_group)

        preview_group = QGroupBox("预览")
        preview_layout = QVBoxLayout(preview_group)

        self.preview_stack = QStackedWidget()

        self.preview_image_label = QLabel()
        self.preview_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_image_label.setMinimumSize(400, 300)
        self.preview_image_label.setStyleSheet("background-color: #f0f0f0; border: 1px solid #ccc;")
        self.preview_stack.addWidget(self.preview_image_label)

        self.preview_text_edit = QTextEdit()
        self.preview_text_edit.setReadOnly(True)
        self.preview_text_edit.setFont(QFont("Consolas", 10))
        self.preview_stack.addWidget(self.preview_text_edit)

        self.preview_unsupported_label = QLabel()
        self.preview_unsupported_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_unsupported_label.setText("此文件类型暂不支持预览\n\n支持的类型:\n- 图片: JPG, PNG, GIF, BMP, WEBP, SVG\n- 文本: TXT, PY, JS, HTML, CSS, JSON, XML 等")
        self.preview_stack.addWidget(self.preview_unsupported_label)

        preview_layout.addWidget(self.preview_stack)

        preview_buttons = QHBoxLayout()
        self.preview_open_button = QPushButton("打开文件")
        self.preview_open_location_button = QPushButton("打开所在位置")
        self.preview_zoom_in_button = QPushButton("放大")
        self.preview_zoom_out_button = QPushButton("缩小")
        self.preview_zoom_reset_button = QPushButton("重置")
        preview_buttons.addWidget(self.preview_open_button)
        preview_buttons.addWidget(self.preview_open_location_button)
        preview_buttons.addStretch()
        preview_buttons.addWidget(self.preview_zoom_in_button)
        preview_buttons.addWidget(self.preview_zoom_out_button)
        preview_buttons.addWidget(self.preview_zoom_reset_button)
        preview_layout.addLayout(preview_buttons)

        right_layout.addWidget(preview_group)
        splitter.addWidget(right_widget)

        splitter.setSizes([300, 500])
        layout.addWidget(splitter)

        self.tab_widget.addTab(widget, "文件预览")

        self.preview_zoom_factor = 1.0
        self.preview_current_pixmap = None

    def _create_analyze_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        control_group = QGroupBox("分析设置")
        control_layout = QHBoxLayout(control_group)

        path_label = QLabel("分析路径:")
        self.analyze_path_edit = QLineEdit()
        self.analyze_path_edit.setPlaceholderText("选择要分析的文件夹")
        self.analyze_browse_button = QPushButton("浏览...")
        self.analyze_start_button = QPushButton("开始分析")
        self.analyze_start_button.setMinimumWidth(100)
        self.analyze_stop_button = QPushButton("停止")
        self.analyze_stop_button.setMinimumWidth(80)
        self.analyze_stop_button.setEnabled(False)

        control_layout.addWidget(path_label)
        control_layout.addWidget(self.analyze_path_edit, 1)
        control_layout.addWidget(self.analyze_browse_button)
        control_layout.addWidget(self.analyze_start_button)
        control_layout.addWidget(self.analyze_stop_button)
        layout.addWidget(control_group)

        main_splitter = QSplitter(Qt.Orientation.Vertical)

        summary_widget = QWidget()
        summary_layout = QVBoxLayout(summary_widget)
        summary_layout.setContentsMargins(0, 0, 0, 0)

        summary_group = QGroupBox("分析摘要")
        summary_info_layout = QHBoxLayout(summary_group)

        self.analyze_total_files_label = QLabel("文件总数: -")
        self.analyze_total_size_label = QLabel("总大小: -")
        self.analyze_folders_label = QLabel("文件夹数: -")
        self.analyze_types_label = QLabel("文件类型数: -")
        
        summary_info_layout.addWidget(self.analyze_total_files_label)
        summary_info_layout.addWidget(self.analyze_total_size_label)
        summary_info_layout.addWidget(self.analyze_folders_label)
        summary_info_layout.addWidget(self.analyze_types_label)
        summary_info_layout.addStretch()

        summary_layout.addWidget(summary_group)
        main_splitter.addWidget(summary_widget)

        bottom_splitter = QSplitter(Qt.Orientation.Horizontal)

        left_tab = QTabWidget()

        folder_widget = QWidget()
        folder_layout = QVBoxLayout(folder_widget)
        folder_layout.setContentsMargins(5, 5, 5, 5)

        folder_control = QHBoxLayout()
        folder_control.addWidget(QLabel("排序方式:"))
        self.analyze_folder_sort_combo = QComboBox()
        self.analyze_folder_sort_combo.addItems(["按大小", "按文件数"])
        folder_control.addWidget(self.analyze_folder_sort_combo)
        folder_control.addStretch()
        folder_layout.addLayout(folder_control)

        self.analyze_folder_table = QTableWidget()
        self.analyze_folder_table.setColumnCount(3)
        self.analyze_folder_table.setHorizontalHeaderLabels(["文件夹", "大小", "文件数"])
        self.analyze_folder_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.analyze_folder_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.analyze_folder_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        folder_layout.addWidget(self.analyze_folder_table)

        left_tab.addTab(folder_widget, "文件夹大小")

        large_widget = QWidget()
        large_layout = QVBoxLayout(large_widget)
        large_layout.setContentsMargins(5, 5, 5, 5)

        large_control = QHBoxLayout()
        large_control.addWidget(QLabel("排序方式:"))
        self.analyze_large_sort_combo = QComboBox()
        self.analyze_large_sort_combo.addItems(["按大小", "按名称", "按修改时间"])
        large_control.addWidget(self.analyze_large_sort_combo)
        large_control.addStretch()
        large_layout.addLayout(large_control)

        self.analyze_large_table = QTableWidget()
        self.analyze_large_table.setColumnCount(4)
        self.analyze_large_table.setHorizontalHeaderLabels(["文件名", "大小", "修改时间", "路径"])
        self.analyze_large_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.analyze_large_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.analyze_large_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.analyze_large_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        large_layout.addWidget(self.analyze_large_table)

        left_tab.addTab(large_widget, "大文件")

        bottom_splitter.addWidget(left_tab)

        right_tab = QTabWidget()

        type_widget = QWidget()
        type_layout = QVBoxLayout(type_widget)
        type_layout.setContentsMargins(5, 5, 5, 5)

        type_control = QHBoxLayout()
        type_control.addWidget(QLabel("排序方式:"))
        self.analyze_type_sort_combo = QComboBox()
        self.analyze_type_sort_combo.addItems(["按大小", "按文件数", "按扩展名"])
        type_control.addWidget(self.analyze_type_sort_combo)
        type_control.addStretch()
        type_layout.addLayout(type_control)

        self.analyze_type_table = QTableWidget()
        self.analyze_type_table.setColumnCount(4)
        self.analyze_type_table.setHorizontalHeaderLabels(["文件类型", "文件数", "总大小", "占比"])
        self.analyze_type_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.analyze_type_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.analyze_type_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.analyze_type_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        type_layout.addWidget(self.analyze_type_table)

        right_tab.addTab(type_widget, "文件类型统计")

        date_widget = QWidget()
        date_layout = QVBoxLayout(date_widget)
        date_layout.setContentsMargins(5, 5, 5, 5)

        date_control = QHBoxLayout()
        date_control.addWidget(QLabel("排序方式:"))
        self.analyze_date_sort_combo = QComboBox()
        self.analyze_date_sort_combo.addItems(["按修改时间", "按大小", "按名称"])
        date_control.addWidget(self.analyze_date_sort_combo)
        date_control.addStretch()
        date_layout.addLayout(date_control)

        self.analyze_date_table = QTableWidget()
        self.analyze_date_table.setColumnCount(4)
        self.analyze_date_table.setHorizontalHeaderLabels(["文件名", "大小", "修改时间", "路径"])
        self.analyze_date_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.analyze_date_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.analyze_date_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.analyze_date_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        date_layout.addWidget(self.analyze_date_table)

        right_tab.addTab(date_widget, "按时间排序")

        bottom_splitter.addWidget(right_tab)

        bottom_splitter.setSizes([400, 400])
        main_splitter.addWidget(bottom_splitter)

        main_splitter.setSizes([100, 500])
        layout.addWidget(main_splitter)

        action_layout = QHBoxLayout()
        self.analyze_export_button = QPushButton("导出分析报告")
        self.analyze_open_button = QPushButton("打开选中文件/文件夹")
        action_layout.addWidget(self.analyze_open_button)
        action_layout.addWidget(self.analyze_export_button)
        action_layout.addStretch()
        layout.addLayout(action_layout)

        self.tab_widget.addTab(widget, "磁盘空间分析")

        self.analyze_results = None

    def _create_tags_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        main_splitter = QSplitter(Qt.Orientation.Horizontal)

        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(5, 5, 5, 5)

        tags_group = QGroupBox("标签管理")
        tags_layout = QVBoxLayout(tags_group)

        tags_control = QHBoxLayout()
        self.tag_name_edit = QLineEdit()
        self.tag_name_edit.setPlaceholderText("输入新标签名称")
        self.tag_color_button = QPushButton("选择颜色")
        self.tag_color_button.setStyleSheet("background-color: #3498db; color: white;")
        self.add_tag_button = QPushButton("添加标签")
        tags_control.addWidget(self.tag_name_edit)
        tags_control.addWidget(self.tag_color_button)
        tags_control.addWidget(self.add_tag_button)
        tags_layout.addLayout(tags_control)

        self.tags_list = QListWidget()
        tags_layout.addWidget(self.tags_list)

        tags_buttons = QHBoxLayout()
        self.edit_tag_button = QPushButton("编辑标签")
        self.delete_tag_button = QPushButton("删除标签")
        self.refresh_tags_button = QPushButton("刷新")
        tags_buttons.addWidget(self.edit_tag_button)
        tags_buttons.addWidget(self.delete_tag_button)
        tags_buttons.addWidget(self.refresh_tags_button)
        tags_layout.addLayout(tags_buttons)

        left_layout.addWidget(tags_group)
        main_splitter.addWidget(left_widget)

        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(5, 5, 5, 5)

        file_select_group = QGroupBox("文件选择")
        file_select_layout = QHBoxLayout(file_select_group)
        self.tag_file_path_edit = QLineEdit()
        self.tag_file_path_edit.setPlaceholderText("选择文件或文件夹来管理标签")
        self.tag_file_browse_button = QPushButton("浏览文件")
        self.tag_folder_browse_button = QPushButton("浏览文件夹")
        file_select_layout.addWidget(self.tag_file_path_edit, 1)
        file_select_layout.addWidget(self.tag_file_browse_button)
        file_select_layout.addWidget(self.tag_folder_browse_button)
        right_layout.addWidget(file_select_group)

        file_list_group = QGroupBox("文件列表（可多选）")
        file_list_layout = QVBoxLayout(file_list_group)
        
        self.tag_file_list = QListWidget()
        self.tag_file_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        file_list_layout.addWidget(self.tag_file_list)

        file_list_buttons = QHBoxLayout()
        self.tag_add_files_button = QPushButton("添加文件")
        self.tag_clear_files_button = QPushButton("清空列表")
        file_list_buttons.addWidget(self.tag_add_files_button)
        file_list_buttons.addWidget(self.tag_clear_files_button)
        file_list_buttons.addStretch()
        file_list_layout.addLayout(file_list_buttons)

        right_layout.addWidget(file_list_group)

        tag_assign_group = QGroupBox("标签分配")
        tag_assign_layout = QVBoxLayout(tag_assign_group)

        assign_controls = QHBoxLayout()
        assign_controls.addWidget(QLabel("选择标签:"))
        self.tag_assign_combo = QComboBox()
        assign_controls.addWidget(self.tag_assign_combo)
        self.assign_tag_button = QPushButton("添加标签")
        self.remove_tag_from_file_button = QPushButton("移除标签")
        assign_controls.addWidget(self.assign_tag_button)
        assign_controls.addWidget(self.remove_tag_from_file_button)
        assign_controls.addStretch()
        tag_assign_layout.addLayout(assign_controls)

        right_layout.addWidget(tag_assign_group)

        file_tags_group = QGroupBox("选中文件的标签")
        file_tags_layout = QVBoxLayout(file_tags_group)
        
        self.file_tags_label = QLabel("选择文件查看其标签")
        self.file_tags_label.setWordWrap(True)
        file_tags_layout.addWidget(self.file_tags_label)

        right_layout.addWidget(file_tags_group)

        search_group = QGroupBox("按标签搜索文件")
        search_layout = QVBoxLayout(search_group)

        search_controls = QHBoxLayout()
        search_controls.addWidget(QLabel("选择标签:"))
        self.tag_search_combo = QComboBox()
        search_controls.addWidget(self.tag_search_combo)
        self.match_all_check = QCheckBox("匹配所有选中标签")
        search_controls.addWidget(self.match_all_check)
        self.search_by_tag_button = QPushButton("搜索")
        search_controls.addWidget(self.search_by_tag_button)
        search_controls.addStretch()
        search_layout.addLayout(search_controls)

        self.tag_search_result_table = QTableWidget()
        self.tag_search_result_table.setColumnCount(3)
        self.tag_search_result_table.setHorizontalHeaderLabels(["文件名", "标签", "路径"])
        self.tag_search_result_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tag_search_result_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tag_search_result_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        search_layout.addWidget(self.tag_search_result_table)

        right_layout.addWidget(search_group)

        main_splitter.addWidget(right_widget)

        main_splitter.setSizes([300, 500])
        layout.addWidget(main_splitter)

        self.tab_widget.addTab(widget, "文件标签")

        self.current_tag_color = '#3498db'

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
        self.search_browse_button.clicked.connect(self._browse_search_folder)
        self.search_button.clicked.connect(self._start_search)
        self.stop_search_button.clicked.connect(self._stop_search)
        self.clear_search_button.clicked.connect(self._clear_search_results)
        self.open_selected_button.clicked.connect(self._open_selected_search_file)
        self.open_location_button.clicked.connect(self._open_search_file_location)
        self.export_search_button.clicked.connect(self._export_search_results)
        self.search_extension_combo.currentIndexChanged.connect(self._on_extension_combo_changed)

        self.rename_select_mode.currentIndexChanged.connect(self._on_rename_select_mode_changed)
        self.rename_browse_button.clicked.connect(self._browse_rename_files)
        self.rename_add_files_button.clicked.connect(self._add_rename_files)
        self.rename_remove_selected_button.clicked.connect(self._remove_selected_rename_files)
        self.rename_clear_button.clicked.connect(self._clear_rename_files)
        self.rename_preview_button.clicked.connect(self._preview_rename)
        self.rename_start_button.clicked.connect(self._start_rename)
        self.rename_stop_button.clicked.connect(self._stop_rename)

        self.preview_select_mode.currentIndexChanged.connect(self._on_preview_select_mode_changed)
        self.preview_browse_button.clicked.connect(self._browse_preview_files)
        self.preview_add_files_button.clicked.connect(self._add_preview_files)
        self.preview_clear_button.clicked.connect(self._clear_preview_files)
        self.preview_file_list.currentRowChanged.connect(self._on_preview_file_selected)
        self.preview_file_list.itemClicked.connect(self._on_preview_item_clicked)
        self.preview_open_button.clicked.connect(self._open_preview_file)
        self.preview_open_location_button.clicked.connect(self._open_preview_file_location)
        self.preview_zoom_in_button.clicked.connect(self._preview_zoom_in)
        self.preview_zoom_out_button.clicked.connect(self._preview_zoom_out)
        self.preview_zoom_reset_button.clicked.connect(self._preview_zoom_reset)

        self.analyze_browse_button.clicked.connect(self._browse_analyze_folder)
        self.analyze_start_button.clicked.connect(self._start_analyze)
        self.analyze_stop_button.clicked.connect(self._stop_analyze)
        self.analyze_export_button.clicked.connect(self._export_analyze_report)
        self.analyze_open_button.clicked.connect(self._open_analyze_selected)
        self.analyze_folder_sort_combo.currentIndexChanged.connect(self._sort_analyze_folders)
        self.analyze_large_sort_combo.currentIndexChanged.connect(self._sort_analyze_large_files)
        self.analyze_type_sort_combo.currentIndexChanged.connect(self._sort_analyze_types)
        self.analyze_date_sort_combo.currentIndexChanged.connect(self._sort_analyze_by_date)

        self.refresh_tags_button.clicked.connect(self._refresh_tags_list)
        self.add_tag_button.clicked.connect(self._add_new_tag)
        self.tag_color_button.clicked.connect(self._choose_tag_color)
        self.edit_tag_button.clicked.connect(self._edit_selected_tag)
        self.delete_tag_button.clicked.connect(self._delete_selected_tag)
        self.tags_list.currentRowChanged.connect(self._on_tag_selected)
        self.tag_assign_combo.currentIndexChanged.connect(self._on_assign_tag_changed)
        
        self.tag_file_browse_button.clicked.connect(self._browse_tag_files)
        self.tag_folder_browse_button.clicked.connect(self._browse_tag_folder)
        self.tag_add_files_button.clicked.connect(self._add_files_to_tag_list)
        self.tag_clear_files_button.clicked.connect(self._clear_tag_file_list)
        self.tag_file_list.currentRowChanged.connect(self._on_tag_file_selected)
        
        self.assign_tag_button.clicked.connect(self._assign_tag_to_files)
        self.remove_tag_from_file_button.clicked.connect(self._remove_tag_from_files)
        
        self.search_by_tag_button.clicked.connect(self._search_files_by_tags)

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

        self.quick_access_list.file_dropped = self._on_file_dropped_to_quick_access
        self.quick_access_list.itemDoubleClicked.connect(self._on_quick_access_item_double_clicked)
        self.quick_access_list.customContextMenuRequested.connect(self._on_quick_access_context_menu)
        
        self.add_to_quick_access_button.clicked.connect(self._add_current_to_quick_access)
        self.refresh_quick_access_button.clicked.connect(self._refresh_quick_access_list)
        
        self.history_list.itemDoubleClicked.connect(self._on_history_item_double_clicked)
        self.history_list.customContextMenuRequested.connect(self._on_history_context_menu)
        self.clear_history_button.clicked.connect(self._clear_access_history)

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
            self._append_log(f"已连接 result_signal 到 {result_handler.__name__}")

        self.progress_bar.setValue(0)
        self.progress_details_label.setText("")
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

    def _browse_search_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择要搜索的文件夹")
        if folder:
            self.search_path_edit.setText(folder)

    def _on_extension_combo_changed(self, index):
        current_text = self.search_extension_combo.currentText()
        
        extension_map = {
            "所有文件": "",
            "图片文件 (*.jpg;*.png;*.gif;*.bmp)": "jpg,png,gif,bmp",
            "文档文件 (*.doc;*.docx;*.pdf;*.txt)": "doc,docx,pdf,txt",
            "视频文件 (*.mp4;*.avi;*.mkv)": "mp4,avi,mkv",
            "音频文件 (*.mp3;*.wav;*.flac)": "mp3,wav,flac",
            "压缩文件 (*.zip;*.rar;*.7z)": "zip,rar,7z",
            "代码文件 (*.py;*.js;*.java;*.cpp)": "py,js,java,cpp,h",
            "自定义...": ""
        }
        
        if current_text in extension_map:
            self.search_extension_edit.setText(extension_map[current_text])

    def _get_extensions_from_input(self):
        ext_text = self.search_extension_edit.text().strip()
        if not ext_text:
            return []
        
        exts = []
        for ext in ext_text.split(','):
            ext = ext.strip().lower().lstrip('.')
            if ext:
                exts.append(ext)
        return exts

    def _start_search(self):
        search_path = self.search_path_edit.text().strip()
        if not search_path or not os.path.exists(search_path):
            QMessageBox.warning(self, "警告", "请选择有效的搜索文件夹")
            return

        search_pattern = self.search_pattern_edit.text().strip()
        
        extensions = self._get_extensions_from_input()
        
        min_size = None
        max_size = None
        if self.enable_size_check.isChecked():
            min_size_val = self.min_size_spin.value()
            max_size_val = self.max_size_spin.value()
            
            if min_size_val > 0:
                min_size = int(min_size_val * 1024 * 1024)
            if max_size_val > 0:
                max_size = int(max_size_val * 1024 * 1024)
            
            if min_size and max_size and min_size > max_size:
                QMessageBox.warning(self, "警告", "最小文件大小不能大于最大文件大小")
                return

        start_date = None
        end_date = None
        if self.enable_date_check.isChecked():
            qt_start = self.start_date_edit.date()
            qt_end = self.end_date_edit.date()
            
            start_date = datetime(qt_start.year(), qt_start.month(), qt_start.day(), 0, 0, 0)
            end_date = datetime(qt_end.year(), qt_end.month(), qt_end.day(), 23, 59, 59)
            
            if start_date > end_date:
                QMessageBox.warning(self, "警告", "开始日期不能晚于结束日期")
                return

        worker = FileSearchWorker(
            search_path=search_path,
            search_pattern=search_pattern,
            extensions=extensions,
            min_size=min_size,
            max_size=max_size,
            start_date=start_date,
            end_date=end_date,
            use_regex=self.use_regex_check.isChecked(),
            recursive=self.recursive_search_check.isChecked(),
            case_sensitive=self.case_sensitive_check.isChecked()
        )
        
        self.search_button.setEnabled(False)
        self.stop_search_button.setEnabled(True)
        
        self._start_worker(worker, "文件搜索", self._on_search_result)

    def _stop_search(self):
        if self.current_worker and self.current_worker.isRunning():
            self.current_worker.stop()
            self.search_button.setEnabled(True)
            self.stop_search_button.setEnabled(False)

    @pyqtSlot(object)
    def _on_search_result(self, results):
        self._append_log(f"_on_search_result 被调用，结果数量: {len(results) if results else 0}")
        try:
            if not results:
                self.search_stats_label.setText("找到 0 个文件")
                self.search_result_table.setRowCount(0)
                self.search_button.setEnabled(True)
                self.stop_search_button.setEnabled(False)
                return
            
            self._append_log(f"准备填充表格，行数: {len(results)}")
            self.search_result_table.setRowCount(0)
            self.search_result_table.setRowCount(len(results))
            
            search_pattern = self.search_pattern_edit.text().strip()
            
            for row, result in enumerate(results):
                try:
                    file_name = result.get('file_name', '')
                    file_size = result.get('file_size', 0)
                    file_extension = result.get('file_extension', '')
                    file_path = result.get('file_path', '')
                    modified_at = result.get('modified_at', '')
                    
                    name_item = QTableWidgetItem(file_name)
                    self._highlight_item(name_item, file_name, search_pattern)
                    self.search_result_table.setItem(row, 0, name_item)
                    
                    size_item = QTableWidgetItem(self._format_size(file_size))
                    size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    size_item.setData(Qt.ItemDataRole.UserRole, file_size)
                    self.search_result_table.setItem(row, 1, size_item)
                    
                    ext_item = QTableWidgetItem(file_extension.lstrip('.'))
                    self.search_result_table.setItem(row, 2, ext_item)
                    
                    try:
                        if modified_at:
                            if isinstance(modified_at, str):
                                dt = datetime.fromisoformat(modified_at)
                            else:
                                dt = modified_at
                            date_str = dt.strftime("%Y-%m-%d %H:%M")
                        else:
                            date_str = ""
                    except:
                        date_str = ""
                    date_item = QTableWidgetItem(date_str)
                    self.search_result_table.setItem(row, 3, date_item)
                    
                    path_item = QTableWidgetItem(file_path)
                    self._highlight_item(path_item, file_path, search_pattern)
                    self.search_result_table.setItem(row, 4, path_item)
                except Exception as e:
                    self._append_log(f"处理搜索结果行 {row} 时出错: {str(e)}")
            
            self.search_stats_label.setText(f"找到 {len(results)} 个文件")
            self._append_log(f"搜索完成，共找到 {len(results)} 个文件")
            
        except Exception as e:
            self._append_log(f"显示搜索结果时出错: {str(e)}")
            QMessageBox.warning(self, "错误", f"显示搜索结果时出错: {str(e)}")
        finally:
            self.search_button.setEnabled(True)
            self.stop_search_button.setEnabled(False)

    def _highlight_item(self, item, text, pattern):
        if not pattern or not text:
            return
        
        try:
            if self.use_regex_check and self.use_regex_check.isChecked():
                import re
                flags = 0 if (self.case_sensitive_check and self.case_sensitive_check.isChecked()) else re.IGNORECASE
                try:
                    matches = list(re.finditer(pattern, text, flags))
                except re.error:
                    return
            else:
                from fnmatch import translate
                import re
                try:
                    regex_pattern = translate(pattern).replace(r'\Z', '')
                    flags = 0 if (self.case_sensitive_check and self.case_sensitive_check.isChecked()) else re.IGNORECASE
                    matches = list(re.finditer(regex_pattern, text, flags))
                except:
                    return
            
            if matches:
                item.setForeground(QBrush(QColor(255, 0, 0)))
        except Exception as e:
            self._append_log(f"高亮显示错误: {str(e)}")

    def _clear_search_results(self):
        self.search_result_table.setRowCount(0)
        self.search_stats_label.setText("找到 0 个文件")
        self._append_log("搜索结果已清除")

    def _open_selected_search_file(self):
        selected = self.search_result_table.selectedItems()
        if not selected:
            QMessageBox.warning(self, "警告", "请先选择一个文件")
            return
        
        row = self.search_result_table.row(selected[0])
        path_item = self.search_result_table.item(row, 4)
        if path_item:
            file_path = path_item.text()
            if os.path.exists(file_path):
                try:
                    os.startfile(file_path)
                except Exception as e:
                    QMessageBox.critical(self, "错误", f"无法打开文件: {str(e)}")
            else:
                QMessageBox.warning(self, "警告", "文件不存在")

    def _open_search_file_location(self):
        selected = self.search_result_table.selectedItems()
        if not selected:
            QMessageBox.warning(self, "警告", "请先选择一个文件")
            return
        
        row = self.search_result_table.row(selected[0])
        path_item = self.search_result_table.item(row, 4)
        if path_item:
            file_path = path_item.text()
            folder_path = os.path.dirname(file_path)
            if os.path.exists(folder_path):
                try:
                    os.startfile(folder_path)
                except Exception as e:
                    QMessageBox.critical(self, "错误", f"无法打开文件夹: {str(e)}")
            else:
                QMessageBox.warning(self, "警告", "文件夹不存在")

    def _export_search_results(self):
        if self.search_result_table.rowCount() == 0:
            QMessageBox.warning(self, "警告", "没有数据可导出")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出搜索结果", "",
            "CSV文件 (*.csv);;JSON文件 (*.json)"
        )
        if file_path:
            try:
                data = []
                for row in range(self.search_result_table.rowCount()):
                    row_data = {
                        '文件名': self.search_result_table.item(row, 0).text(),
                        '大小': self.search_result_table.item(row, 1).text(),
                        '扩展名': self.search_result_table.item(row, 2).text(),
                        '修改日期': self.search_result_table.item(row, 3).text(),
                        '路径': self.search_result_table.item(row, 4).text()
                    }
                    data.append(row_data)

                if file_path.endswith('.csv'):
                    with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                        writer = csv.DictWriter(f, fieldnames=['文件名', '大小', '扩展名', '修改日期', '路径'])
                        writer.writeheader()
                        writer.writerows(data)
                else:
                    with open(file_path, 'w', encoding='utf-8') as f:
                        json.dump(data, f, ensure_ascii=False, indent=2)

                self._append_log(f"搜索结果已导出到: {file_path}")
                QMessageBox.information(self, "成功", f"数据已导出到: {file_path}")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败: {str(e)}")

    def _on_rename_select_mode_changed(self, index):
        if index == 0:
            self.rename_path_edit.setPlaceholderText("点击浏览选择文件")
        else:
            self.rename_path_edit.setPlaceholderText("点击浏览选择文件夹")

    def _browse_rename_files(self):
        mode = self.rename_select_mode.currentIndex()
        if mode == 0:
            files, _ = QFileDialog.getOpenFileNames(self, "选择要重命名的文件")
            if files:
                for file_path in files:
                    if os.path.isfile(file_path):
                        self.rename_file_list.addItem(file_path)
                self.rename_path_edit.setText(f"{len(files)} 个文件已添加")
        else:
            folder = QFileDialog.getExistingDirectory(self, "选择要重命名的文件夹")
            if folder:
                self.rename_path_edit.setText(folder)
                self._load_files_from_folder(folder)

    def _load_files_from_folder(self, folder):
        self.rename_file_list.clear()
        for filename in os.listdir(folder):
            file_path = os.path.join(folder, filename)
            if os.path.isfile(file_path):
                self.rename_file_list.addItem(file_path)
        self._append_log(f"已从文件夹加载 {self.rename_file_list.count()} 个文件")

    def _add_rename_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择要添加的文件")
        if files:
            for file_path in files:
                if os.path.isfile(file_path):
                    self.rename_file_list.addItem(file_path)
            self._append_log(f"已添加 {len(files)} 个文件")

    def _remove_selected_rename_files(self):
        selected = self.rename_file_list.selectedItems()
        for item in selected:
            self.rename_file_list.takeItem(self.rename_file_list.row(item))
        self._append_log(f"已移除 {len(selected)} 个文件")

    def _clear_rename_files(self):
        self.rename_file_list.clear()
        self.rename_preview_table.setRowCount(0)
        self._append_log("已清空文件列表")

    def _get_rename_files(self):
        files = []
        for i in range(self.rename_file_list.count()):
            item = self.rename_file_list.item(i)
            if item and os.path.exists(item.text()):
                files.append(item.text())
        return files

    def _get_rename_settings(self):
        mode_id = self.rename_mode_group.checkedId()
        rename_mode = ""
        
        if mode_id == 1:
            rename_mode = 'prefix'
        elif mode_id == 2:
            rename_mode = 'suffix'
        elif mode_id == 3:
            rename_mode = 'replace'
        elif mode_id == 4:
            rename_mode = 'number'
        elif mode_id == 5:
            rename_mode = 'prefix_number'
        elif mode_id == 6:
            rename_mode = 'suffix_number'

        prefix = self.rename_prefix_edit.text().strip()
        suffix = self.rename_suffix_edit.text().strip()
        find_text = self.rename_find_edit.text()
        replace_text = self.rename_replace_edit.text()
        start_number = self.rename_start_number_spin.value()
        
        format_index = self.rename_number_format_combo.currentIndex()
        number_format = "%01d"
        if format_index == 1:
            number_format = "%02d"
        elif format_index == 2:
            number_format = "%03d"
        elif format_index == 3:
            number_format = "%04d"
        
        number_position = "end" if self.rename_number_position_combo.currentIndex() == 1 else "start"

        return {
            'rename_mode': rename_mode,
            'prefix': prefix,
            'suffix': suffix,
            'find_text': find_text,
            'replace_text': replace_text,
            'start_number': start_number,
            'number_format': number_format,
            'number_position': number_position
        }

    def _generate_preview_name(self, old_name, settings, current_number):
        base_name, ext = os.path.splitext(old_name)
        new_base = base_name
        
        rename_mode = settings['rename_mode']
        prefix = settings['prefix']
        suffix = settings['suffix']
        find_text = settings['find_text']
        replace_text = settings['replace_text']
        number_format = settings['number_format']
        number_position = settings['number_position']

        if rename_mode == 'prefix':
            new_base = prefix + base_name
        elif rename_mode == 'suffix':
            new_base = base_name + suffix
        elif rename_mode == 'replace':
            new_base = base_name.replace(find_text, replace_text)
        elif rename_mode == 'number':
            number_str = number_format % current_number
            if number_position == 'start':
                new_base = number_str + base_name
            else:
                new_base = base_name + number_str
        elif rename_mode == 'prefix_number':
            number_str = number_format % current_number
            new_base = prefix + number_str
        elif rename_mode == 'suffix_number':
            number_str = number_format % current_number
            new_base = base_name + suffix + number_str

        return new_base + ext

    def _preview_rename(self):
        files = self._get_rename_files()
        if not files:
            QMessageBox.warning(self, "警告", "请先添加要重命名的文件")
            return

        settings = self._get_rename_settings()
        
        if settings['rename_mode'] in ['prefix', 'prefix_number'] and not settings['prefix']:
            QMessageBox.warning(self, "警告", "请输入前缀")
            return
        
        if settings['rename_mode'] in ['suffix', 'suffix_number'] and not settings['suffix']:
            QMessageBox.warning(self, "警告", "请输入后缀")
            return
        
        if settings['rename_mode'] == 'replace' and not settings['find_text']:
            QMessageBox.warning(self, "警告", "请输入要查找的文本")
            return

        self.rename_preview_table.setRowCount(0)
        self.rename_preview_table.setRowCount(len(files))
        
        current_number = settings['start_number']
        
        for row, file_path in enumerate(files):
            old_name = Path(file_path).name
            new_name = self._generate_preview_name(old_name, settings, current_number)
            
            if settings['rename_mode'] in ['number', 'prefix_number', 'suffix_number']:
                current_number += 1

            self.rename_preview_table.setItem(row, 0, QTableWidgetItem(old_name))
            
            new_name_item = QTableWidgetItem(new_name)
            if old_name != new_name:
                new_name_item.setForeground(QBrush(QColor(0, 128, 0)))
            self.rename_preview_table.setItem(row, 1, new_name_item)
            
            if old_name == new_name:
                status = "无需修改"
            else:
                dir_path = os.path.dirname(file_path)
                new_path = os.path.join(dir_path, new_name)
                if os.path.exists(new_path) and new_path != file_path:
                    status = "将重命名（冲突）"
                else:
                    status = "预览"
            
            self.rename_preview_table.setItem(row, 2, QTableWidgetItem(status))

        self._append_log(f"预览完成，共 {len(files)} 个文件")

    def _start_rename(self):
        files = self._get_rename_files()
        if not files:
            QMessageBox.warning(self, "警告", "请先添加要重命名的文件")
            return

        settings = self._get_rename_settings()
        
        self._append_log(f"重命名设置: mode={settings['rename_mode']}, 文件数={len(files)}")
        
        if not settings['rename_mode']:
            QMessageBox.warning(self, "警告", "请选择重命名模式")
            return

        reply = QMessageBox.question(
            self, "确认重命名",
            f"确定要重命名 {len(files)} 个文件吗？\n此操作不可撤销！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        worker = FileRenamerWorker(
            files=files,
            rename_mode=settings['rename_mode'],
            prefix=settings['prefix'],
            suffix=settings['suffix'],
            find_text=settings['find_text'],
            replace_text=settings['replace_text'],
            start_number=settings['start_number'],
            number_format=settings['number_format'],
            number_position=settings['number_position']
        )

        self.rename_start_button.setEnabled(False)
        self.rename_stop_button.setEnabled(True)

        self._start_worker(worker, "批量重命名", self._on_rename_result)

    def _stop_rename(self):
        if self.current_worker and self.current_worker.isRunning():
            self.current_worker.stop()
            self.rename_start_button.setEnabled(True)
            self.rename_stop_button.setEnabled(False)

    @pyqtSlot(object)
    def _on_rename_result(self, results):
        self._append_log(f"_on_rename_result 被调用，结果数量: {len(results) if results else 0}")
        
        if not results:
            self.rename_start_button.setEnabled(True)
            self.rename_stop_button.setEnabled(False)
            return
        
        self.rename_preview_table.setRowCount(0)
        self.rename_preview_table.setRowCount(len(results))
        
        success_count = 0
        for row, result in enumerate(results):
            old_name = result.get('old_name', '')
            new_name = result.get('new_name', '')
            status = result.get('status', '')
            
            if status == "成功" or status == "无需修改":
                success_count += 1

            self.rename_preview_table.setItem(row, 0, QTableWidgetItem(old_name))
            
            new_name_item = QTableWidgetItem(new_name)
            if status == "成功" or status == "无需修改":
                new_name_item.setForeground(QBrush(QColor(0, 128, 0)))
            else:
                new_name_item.setForeground(QBrush(QColor(255, 0, 0)))
            self.rename_preview_table.setItem(row, 1, new_name_item)
            
            self.rename_preview_table.setItem(row, 2, QTableWidgetItem(status))
        
        self._append_log(f"重命名完成: 成功 {success_count}/{len(results)} 个文件")

        self._append_log(f"重命名完成，共处理 {len(results)} 个文件")
        
        self.rename_start_button.setEnabled(True)
        self.rename_stop_button.setEnabled(False)

    def _get_file_type_category(self, ext):
        ext = ext.lower().lstrip('.')
        
        image_extensions = {'jpg', 'jpeg', 'png', 'gif', 'bmp', 'tiff', 'webp', 'svg', 'ico'}
        text_extensions = {'txt', 'py', 'pyw', 'js', 'ts', 'html', 'htm', 'css', 'json', 'xml', 
                           'yaml', 'yml', 'md', 'markdown', 'rst', 'log', 'ini', 'cfg', 
                           'conf', 'bat', 'sh', 'ps1', 'reg', 'csv'}
        document_extensions = {'pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'odt', 'ods'}
        
        if ext in image_extensions:
            return '图片'
        elif ext in text_extensions:
            return '文本'
        elif ext in document_extensions:
            return '文档'
        else:
            return '其他'

    def _is_image_file(self, ext):
        ext = ext.lower().lstrip('.')
        image_extensions = {'jpg', 'jpeg', 'png', 'gif', 'bmp', 'tiff', 'webp', 'ico'}
        return ext in image_extensions

    def _is_text_file(self, ext):
        ext = ext.lower().lstrip('.')
        text_extensions = {'txt', 'py', 'pyw', 'js', 'ts', 'html', 'htm', 'css', 'json', 'xml', 
                           'yaml', 'yml', 'md', 'markdown', 'rst', 'log', 'ini', 'cfg', 
                           'conf', 'bat', 'sh', 'ps1', 'reg', 'csv'}
        return ext in text_extensions

    def _is_pdf_file(self, ext):
        return ext.lower().lstrip('.') == 'pdf'

    def _on_preview_select_mode_changed(self, index):
        if index == 0:
            self.preview_path_edit.setPlaceholderText("点击浏览选择文件")
        else:
            self.preview_path_edit.setPlaceholderText("点击浏览选择文件夹")

    def _browse_preview_files(self):
        mode = self.preview_select_mode.currentIndex()
        if mode == 0:
            files, _ = QFileDialog.getOpenFileNames(self, "选择要预览的文件")
            if files:
                for file_path in files:
                    if os.path.isfile(file_path):
                        self.preview_file_list.addItem(file_path)
                self.preview_path_edit.setText(f"{len(files)} 个文件已添加")
        else:
            folder = QFileDialog.getExistingDirectory(self, "选择要预览的文件夹")
            if folder:
                self.preview_path_edit.setText(folder)
                self._load_preview_files_from_folder(folder)

    def _load_preview_files_from_folder(self, folder):
        self.preview_file_list.clear()
        for filename in os.listdir(folder):
            file_path = os.path.join(folder, filename)
            if os.path.isfile(file_path):
                self.preview_file_list.addItem(file_path)
        self._append_log(f"已从文件夹加载 {self.preview_file_list.count()} 个文件")

    def _add_preview_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择要添加的文件")
        if files:
            for file_path in files:
                if os.path.isfile(file_path):
                    self.preview_file_list.addItem(file_path)
            self._append_log(f"已添加 {len(files)} 个文件")

    def _clear_preview_files(self):
        self.preview_file_list.clear()
        self.preview_name_label.setText("文件名: -")
        self.preview_size_label.setText("大小: -")
        self.preview_type_label.setText("类型: -")
        self.preview_stack.setCurrentWidget(self.preview_unsupported_label)
        self.preview_current_pixmap = None
        self.preview_zoom_factor = 1.0
        self._append_log("已清空文件列表")

    def _on_preview_file_selected(self, row):
        if row < 0:
            return
        item = self.preview_file_list.item(row)
        if item:
            self._preview_file(item.text())

    def _on_preview_item_clicked(self, item):
        if item:
            self._preview_file(item.text())

    def _preview_file(self, file_path):
        if not os.path.exists(file_path):
            QMessageBox.warning(self, "警告", "文件不存在")
            return

        self.preview_current_pixmap = None
        self.preview_zoom_factor = 1.0

        filename = Path(file_path).name
        ext = Path(file_path).suffix.lower()
        file_size = os.path.getsize(file_path)
        file_type = self._get_file_type_category(ext)

        self.preview_name_label.setText(f"文件名: {filename}")
        self.preview_size_label.setText(f"大小: {self._format_size(file_size)}")
        self.preview_type_label.setText(f"类型: {file_type}")

        if self._is_image_file(ext):
            self._preview_image(file_path)
        elif self._is_text_file(ext):
            self._preview_text(file_path)
        elif self._is_pdf_file(ext):
            self._preview_pdf(file_path)
        else:
            self._preview_unsupported(file_path)

    def _preview_image(self, file_path):
        try:
            reader = QImageReader(file_path)
            reader.setAutoTransform(True)
            image = reader.read()
            
            if image.isNull():
                self._preview_unsupported(file_path)
                return

            self.preview_current_pixmap = QPixmap.fromImage(image)
            self._update_image_display()
            self.preview_stack.setCurrentWidget(self.preview_image_label)
        except Exception as e:
            self._append_log(f"图片预览失败: {str(e)}")
            self._preview_unsupported(file_path)

    def _update_image_display(self):
        if self.preview_current_pixmap is None:
            return

        label_size = self.preview_image_label.size()
        scaled_pixmap = self.preview_current_pixmap.scaled(
            label_size * self.preview_zoom_factor,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )
        self.preview_image_label.setPixmap(scaled_pixmap)

    def _preview_zoom_in(self):
        if self.preview_stack.currentWidget() != self.preview_image_label:
            return
        if self.preview_current_pixmap is None:
            return
        if self.preview_zoom_factor < 5.0:
            self.preview_zoom_factor *= 1.25
            self._update_image_display()

    def _preview_zoom_out(self):
        if self.preview_stack.currentWidget() != self.preview_image_label:
            return
        if self.preview_current_pixmap is None:
            return
        if self.preview_zoom_factor > 0.1:
            self.preview_zoom_factor /= 1.25
            self._update_image_display()

    def _preview_zoom_reset(self):
        if self.preview_stack.currentWidget() != self.preview_image_label:
            return
        if self.preview_current_pixmap is None:
            return
        self.preview_zoom_factor = 1.0
        self._update_image_display()

    def _preview_text(self, file_path):
        try:
            max_size = 10 * 1024 * 1024
            file_size = os.path.getsize(file_path)
            
            if file_size > max_size:
                self.preview_text_edit.setText(f"文件过大（超过 10MB），无法完整预览\n\n仅显示前 10MB 内容...")
                self.preview_stack.setCurrentWidget(self.preview_text_edit)
                return

            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            
            self.preview_text_edit.setText(content)
            self.preview_stack.setCurrentWidget(self.preview_text_edit)
        except Exception as e:
            self._append_log(f"文本预览失败: {str(e)}")
            self._preview_unsupported(file_path)

    def _preview_pdf(self, file_path):
        try:
            file_size = os.path.getsize(file_path)
            filename = Path(file_path).name
            
            pdf_info = f"PDF文件信息\n\n"
            pdf_info += f"文件名: {filename}\n"
            pdf_info += f"文件大小: {self._format_size(file_size)}\n\n"
            pdf_info += f"PDF文件预览需要额外的库支持。\n\n"
            pdf_info += f"您可以:\n"
            pdf_info += f"- 点击下方\"打开文件\"按钮用默认PDF阅读器打开\n"
            pdf_info += f"- 或者安装 PyMuPDF (pip install pymupdf) 库来支持预览\n"
            
            self.preview_unsupported_label.setText(pdf_info)
            self.preview_stack.setCurrentWidget(self.preview_unsupported_label)
            self._append_log(f"PDF文件: {filename}")
        except Exception as e:
            self._append_log(f"PDF预览失败: {str(e)}")
            self._preview_unsupported(file_path)

    def _preview_unsupported(self, file_path):
        ext = Path(file_path).suffix.lower()
        self.preview_unsupported_label.setText(
            f"此文件类型暂不支持直接预览\n\n"
            f"文件类型: {ext or '无扩展名'}\n\n"
            f"支持的类型:\n"
            f"- 图片: JPG, PNG, GIF, BMP, WEBP, ICO\n"
            f"- 文本: TXT, PY, JS, HTML, CSS, JSON, XML, MD 等\n"
            f"- PDF: 需要安装 PyMuPDF 库\n\n"
            f"您可以点击下方按钮直接打开文件"
        )
        self.preview_stack.setCurrentWidget(self.preview_unsupported_label)

    def _open_preview_file(self):
        current_row = self.preview_file_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "警告", "请先选择一个文件")
            return
        
        item = self.preview_file_list.item(current_row)
        if item:
            file_path = item.text()
            if os.path.exists(file_path):
                try:
                    os.startfile(file_path)
                except Exception as e:
                    QMessageBox.critical(self, "错误", f"无法打开文件: {str(e)}")
            else:
                QMessageBox.warning(self, "警告", "文件不存在")

    def _open_preview_file_location(self):
        current_row = self.preview_file_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "警告", "请先选择一个文件")
            return
        
        item = self.preview_file_list.item(current_row)
        if item:
            file_path = item.text()
            folder_path = os.path.dirname(file_path)
            if os.path.exists(folder_path):
                try:
                    os.startfile(folder_path)
                except Exception as e:
                    QMessageBox.critical(self, "错误", f"无法打开文件夹: {str(e)}")
            else:
                QMessageBox.warning(self, "警告", "文件夹不存在")

    def _browse_analyze_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择要分析的文件夹")
        if folder:
            self.analyze_path_edit.setText(folder)

    def _start_analyze(self):
        path = self.analyze_path_edit.text().strip()
        if not path or not os.path.exists(path):
            QMessageBox.warning(self, "警告", "请选择有效的文件夹")
            return

        worker = DiskAnalyzerWorker(path)
        
        self.analyze_start_button.setEnabled(False)
        self.analyze_stop_button.setEnabled(True)

        self._start_worker(worker, "磁盘空间分析", self._on_analyze_result)

    def _stop_analyze(self):
        if self.current_worker and self.current_worker.isRunning():
            self.current_worker.stop()
            self.analyze_start_button.setEnabled(True)
            self.analyze_stop_button.setEnabled(False)

    @pyqtSlot(object)
    def _on_analyze_result(self, results):
        if not results:
            return

        self.analyze_results = results

        total_files = results.get('total_files', 0)
        total_size = results.get('total_size', 0)
        folder_sizes = results.get('folder_sizes', {})
        file_types = results.get('file_types', [])
        large_files = results.get('large_files', [])
        files_by_date = results.get('files_by_date', [])

        self.analyze_total_files_label.setText(f"文件总数: {total_files}")
        self.analyze_total_size_label.setText(f"总大小: {self._format_size(total_size)}")
        self.analyze_folders_label.setText(f"文件夹数: {len(folder_sizes)}")
        self.analyze_types_label.setText(f"文件类型数: {len(file_types)}")

        self._display_folder_sizes(folder_sizes)
        self._display_large_files(large_files)
        self._display_file_types(file_types, total_size)
        self._display_files_by_date(files_by_date)

        self.analyze_start_button.setEnabled(True)
        self.analyze_stop_button.setEnabled(False)

        self._append_log(f"分析完成: {total_files} 个文件，总大小 {self._format_size(total_size)}")

    def _display_folder_sizes(self, folder_sizes):
        self.analyze_folder_table.setRowCount(0)
        
        folder_list = []
        for folder, data in folder_sizes.items():
            folder_list.append({
                'path': folder,
                'size': data.get('size', 0),
                'file_count': data.get('file_count', 0)
            })
        
        folder_list.sort(key=lambda x: x['size'], reverse=True)
        
        self.analyze_folder_table.setRowCount(len(folder_list))
        
        for row, folder_data in enumerate(folder_list):
            self.analyze_folder_table.setItem(row, 0, QTableWidgetItem(folder_data['path']))
            size_item = QTableWidgetItem(self._format_size(folder_data['size']))
            size_item.setData(Qt.ItemDataRole.UserRole, folder_data['size'])
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.analyze_folder_table.setItem(row, 1, size_item)
            self.analyze_folder_table.setItem(row, 2, QTableWidgetItem(str(folder_data['file_count'])))

    def _display_large_files(self, large_files):
        self.analyze_large_table.setRowCount(0)
        self.analyze_large_table.setRowCount(len(large_files))
        
        for row, file_data in enumerate(large_files):
            self.analyze_large_table.setItem(row, 0, QTableWidgetItem(file_data['name']))
            size_item = QTableWidgetItem(self._format_size(file_data['size']))
            size_item.setData(Qt.ItemDataRole.UserRole, file_data['size'])
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.analyze_large_table.setItem(row, 1, size_item)
            
            try:
                modified = file_data['modified']
                if isinstance(modified, datetime):
                    date_str = modified.strftime("%Y-%m-%d %H:%M")
                else:
                    date_str = str(modified)
            except:
                date_str = ""
            self.analyze_large_table.setItem(row, 2, QTableWidgetItem(date_str))
            self.analyze_large_table.setItem(row, 3, QTableWidgetItem(file_data['path']))

    def _display_file_types(self, file_types, total_size):
        self.analyze_type_table.setRowCount(0)
        self.analyze_type_table.setRowCount(len(file_types))
        
        for row, type_data in enumerate(file_types):
            ext = type_data['extension'] or '无扩展名'
            self.analyze_type_table.setItem(row, 0, QTableWidgetItem(ext))
            self.analyze_type_table.setItem(row, 1, QTableWidgetItem(str(type_data['count'])))
            
            size_item = QTableWidgetItem(self._format_size(type_data['size']))
            size_item.setData(Qt.ItemDataRole.UserRole, type_data['size'])
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.analyze_type_table.setItem(row, 2, size_item)
            
            if total_size > 0:
                percentage = (type_data['size'] / total_size) * 100
                self.analyze_type_table.setItem(row, 3, QTableWidgetItem(f"{percentage:.1f}%"))
            else:
                self.analyze_type_table.setItem(row, 3, QTableWidgetItem("0%"))

    def _display_files_by_date(self, files_by_date):
        self.analyze_date_table.setRowCount(0)
        self.analyze_date_table.setRowCount(len(files_by_date))
        
        for row, file_data in enumerate(files_by_date):
            self.analyze_date_table.setItem(row, 0, QTableWidgetItem(file_data['name']))
            size_item = QTableWidgetItem(self._format_size(file_data['size']))
            size_item.setData(Qt.ItemDataRole.UserRole, file_data['size'])
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.analyze_date_table.setItem(row, 1, size_item)
            
            try:
                modified = file_data['modified']
                if isinstance(modified, datetime):
                    date_str = modified.strftime("%Y-%m-%d %H:%M")
                else:
                    date_str = str(modified)
            except:
                date_str = ""
            self.analyze_date_table.setItem(row, 2, QTableWidgetItem(date_str))
            self.analyze_date_table.setItem(row, 3, QTableWidgetItem(file_data['path']))

    def _sort_analyze_folders(self, index):
        if not self.analyze_results:
            return
        
        folder_sizes = self.analyze_results.get('folder_sizes', {})
        folder_list = []
        for folder, data in folder_sizes.items():
            folder_list.append({
                'path': folder,
                'size': data.get('size', 0),
                'file_count': data.get('file_count', 0)
            })
        
        if index == 0:
            folder_list.sort(key=lambda x: x['size'], reverse=True)
        else:
            folder_list.sort(key=lambda x: x['file_count'], reverse=True)
        
        self.analyze_folder_table.setRowCount(len(folder_list))
        
        for row, folder_data in enumerate(folder_list):
            self.analyze_folder_table.setItem(row, 0, QTableWidgetItem(folder_data['path']))
            size_item = QTableWidgetItem(self._format_size(folder_data['size']))
            size_item.setData(Qt.ItemDataRole.UserRole, folder_data['size'])
            size_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.analyze_folder_table.setItem(row, 1, size_item)
            self.analyze_folder_table.setItem(row, 2, QTableWidgetItem(str(folder_data['file_count'])))

    def _sort_analyze_large_files(self, index):
        if not self.analyze_results:
            return
        
        large_files = self.analyze_results.get('large_files', [])
        
        if index == 0:
            large_files.sort(key=lambda x: x['size'], reverse=True)
        elif index == 1:
            large_files.sort(key=lambda x: x['name'])
        else:
            large_files.sort(key=lambda x: x['modified'], reverse=True)
        
        self._display_large_files(large_files)

    def _sort_analyze_types(self, index):
        if not self.analyze_results:
            return
        
        file_types = self.analyze_results.get('file_types', [])
        total_size = self.analyze_results.get('total_size', 0)
        
        if index == 0:
            file_types.sort(key=lambda x: x['size'], reverse=True)
        elif index == 1:
            file_types.sort(key=lambda x: x['count'], reverse=True)
        else:
            file_types.sort(key=lambda x: x['extension'] or '')
        
        self._display_file_types(file_types, total_size)

    def _sort_analyze_by_date(self, index):
        if not self.analyze_results:
            return
        
        files_by_date = self.analyze_results.get('files_by_date', [])
        
        if index == 0:
            files_by_date.sort(key=lambda x: x['modified'], reverse=True)
        elif index == 1:
            files_by_date.sort(key=lambda x: x['size'], reverse=True)
        else:
            files_by_date.sort(key=lambda x: x['name'])
        
        self._display_files_by_date(files_by_date)

    def _open_analyze_selected(self):
        tables = [
            self.analyze_folder_table,
            self.analyze_large_table,
            self.analyze_type_table,
            self.analyze_date_table
        ]
        
        for table in tables:
            selected = table.selectedItems()
            if selected:
                row = table.row(selected[0])
                if table == self.analyze_folder_table:
                    path_item = table.item(row, 0)
                    if path_item:
                        path = path_item.text()
                        if os.path.exists(path):
                            try:
                                os.startfile(path)
                            except Exception as e:
                                QMessageBox.critical(self, "错误", f"无法打开文件夹: {str(e)}")
                        else:
                            QMessageBox.warning(self, "警告", "文件夹不存在")
                    return
                elif table == self.analyze_large_table or table == self.analyze_date_table:
                    path_item = table.item(row, 3)
                    if path_item:
                        path = path_item.text()
                        if os.path.exists(path):
                            try:
                                os.startfile(path)
                            except Exception as e:
                                QMessageBox.critical(self, "错误", f"无法打开文件: {str(e)}")
                        else:
                            QMessageBox.warning(self, "警告", "文件不存在")
                    return
                elif table == self.analyze_type_table:
                    QMessageBox.information(self, "提示", "请在其他表格中选择文件或文件夹")
                    return

        QMessageBox.warning(self, "警告", "请先选择一个文件或文件夹")

    def _export_analyze_report(self):
        if not self.analyze_results:
            QMessageBox.warning(self, "警告", "没有分析数据可导出")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出分析报告", "",
            "HTML文件 (*.html);;文本文件 (*.txt);;JSON文件 (*.json)"
        )
        if file_path:
            try:
                if file_path.endswith('.json'):
                    with open(file_path, 'w', encoding='utf-8') as f:
                        json.dump(self.analyze_results, f, ensure_ascii=False, indent=2, default=str)
                elif file_path.endswith('.html'):
                    self._export_html_report(file_path)
                else:
                    self._export_text_report(file_path)

                self._append_log(f"分析报告已导出到: {file_path}")
                QMessageBox.information(self, "成功", f"报告已导出到: {file_path}")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出失败: {str(e)}")

    def _export_text_report(self, file_path):
        results = self.analyze_results
        lines = []
        lines.append("=" * 60)
        lines.append("磁盘空间分析报告")
        lines.append("=" * 60)
        lines.append("")
        
        lines.append(f"文件总数: {results.get('total_files', 0)}")
        lines.append(f"总大小: {self._format_size(results.get('total_size', 0))}")
        lines.append(f"文件夹数: {len(results.get('folder_sizes', {}))}")
        lines.append(f"文件类型数: {len(results.get('file_types', []))}")
        lines.append("")
        
        lines.append("-" * 60)
        lines.append("前 20 个最大文件")
        lines.append("-" * 60)
        for i, file_data in enumerate(results.get('large_files', [])[:20], 1):
            lines.append(f"{i}. {file_data['name']} - {self._format_size(file_data['size'])}")
        lines.append("")
        
        lines.append("-" * 60)
        lines.append("文件类型统计")
        lines.append("-" * 60)
        total_size = results.get('total_size', 1)
        for type_data in results.get('file_types', [])[:20]:
            ext = type_data['extension'] or '无扩展名'
            size_str = self._format_size(type_data['size'])
            count = type_data['count']
            percent = (type_data['size'] / total_size) * 100 if total_size > 0 else 0
            lines.append(f"{ext}: {count} 个文件, {size_str} ({percent:.1f}%)")
        lines.append("")
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))

    def _export_html_report(self, file_path):
        results = self.analyze_results
        
        html = f'''<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>磁盘空间分析报告</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        h1 {{ color: #2c3e50; }}
        .summary {{ background: #ecf0f1; padding: 20px; border-radius: 5px; margin-bottom: 20px; }}
        table {{ width: 100%; border-collapse: collapse; margin-bottom: 20px; }}
        th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
        th {{ background-color: #3498db; color: white; }}
        tr:nth-child(even) {{ background-color: #f9f9f9; }}
        .section-title {{ margin-top: 30px; color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }}
    </style>
</head>
<body>
    <h1>磁盘空间分析报告</h1>
    
    <div class="summary">
        <h2>摘要</h2>
        <p><strong>文件总数:</strong> {results.get('total_files', 0)}</p>
        <p><strong>总大小:</strong> {self._format_size(results.get('total_size', 0))}</p>
        <p><strong>文件夹数:</strong> {len(results.get('folder_sizes', {{}}))}</p>
        <p><strong>文件类型数:</strong> {len(results.get('file_types', []))}</p>
    </div>
    
    <h2 class="section-title">前 20 个最大文件</h2>
    <table>
        <tr>
            <th>序号</th>
            <th>文件名</th>
            <th>大小</th>
            <th>修改时间</th>
            <th>路径</th>
        </tr>'''
        
        for i, file_data in enumerate(results.get('large_files', [])[:20], 1):
            try:
                modified = file_data['modified']
                if isinstance(modified, datetime):
                    date_str = modified.strftime("%Y-%m-%d %H:%M")
                else:
                    date_str = str(modified)
            except:
                date_str = ""
            
            html += f'''
        <tr>
            <td>{i}</td>
            <td>{file_data['name']}</td>
            <td>{self._format_size(file_data['size'])}</td>
            <td>{date_str}</td>
            <td>{file_data['path']}</td>
        </tr>'''
        
        html += '''
    </table>
    
    <h2 class="section-title">文件类型统计</h2>
    <table>
        <tr>
            <th>文件类型</th>
            <th>文件数</th>
            <th>总大小</th>
            <th>占比</th>
        </tr>'''
        
        total_size = results.get('total_size', 1)
        for type_data in results.get('file_types', [])[:20]:
            ext = type_data['extension'] or '无扩展名'
            percent = (type_data['size'] / total_size) * 100 if total_size > 0 else 0
            
            html += f'''
        <tr>
            <td>{ext}</td>
            <td>{type_data['count']}</td>
            <td>{self._format_size(type_data['size'])}</td>
            <td>{percent:.1f}%</td>
        </tr>'''
        
        html += '''
    </table>
</body>
</html>'''
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(html)

    def _refresh_tags_list(self):
        self.tags_list.clear()
        self.tag_assign_combo.clear()
        self.tag_search_combo.clear()
        
        tags = self.db.get_all_tags()
        stats = self.db.get_file_count_by_tag()
        
        tag_count_map = {}
        for stat in stats:
            tag_count_map[stat[0]] = stat[3]
        
        for tag in tags:
            tag_id, name, color, description, created_at = tag
            count = tag_count_map.get(tag_id, 0)
            
            item = QListWidgetItem(f"{name} ({count}个文件)")
            item.setData(Qt.ItemDataRole.UserRole, tag_id)
            item.setData(Qt.ItemDataRole.UserRole + 1, name)
            item.setData(Qt.ItemDataRole.UserRole + 2, color)
            item.setData(Qt.ItemDataRole.UserRole + 3, description)
            
            item.setBackground(QColor(color))
            if self._is_color_light(color):
                item.setForeground(QColor(0, 0, 0))
            else:
                item.setForeground(QColor(255, 255, 255))
            
            self.tags_list.addItem(item)
            
            self.tag_assign_combo.addItem(name, tag_id)
            self.tag_search_combo.addItem(name, tag_id)

    def _is_color_light(self, color_hex):
        color_hex = color_hex.lstrip('#')
        if len(color_hex) == 6:
            r = int(color_hex[0:2], 16)
            g = int(color_hex[2:4], 16)
            b = int(color_hex[4:6], 16)
            brightness = (r * 299 + g * 587 + b * 114) / 1000
            return brightness > 128
        return True

    def _add_new_tag(self):
        name = self.tag_name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "警告", "请输入标签名称")
            return
        
        if self.db.add_tag(name, self.current_tag_color):
            self.tag_name_edit.clear()
            self._refresh_tags_list()
            self._append_log(f"已添加标签: {name}")
            QMessageBox.information(self, "成功", f"标签 '{name}' 已添加")
        else:
            QMessageBox.warning(self, "警告", f"标签 '{name}' 已存在或添加失败")

    def _choose_tag_color(self):
        from PyQt6.QtWidgets import QColorDialog
        color = QColorDialog.getColor(QColor(self.current_tag_color), self, "选择标签颜色")
        if color.isValid():
            self.current_tag_color = color.name()
            self.tag_color_button.setStyleSheet(f"background-color: {self.current_tag_color}; color: white;")

    def _edit_selected_tag(self):
        current_row = self.tags_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "警告", "请先选择一个标签")
            return
        
        item = self.tags_list.currentItem()
        if not item:
            return
        
        tag_id = item.data(Qt.ItemDataRole.UserRole)
        old_name = item.data(Qt.ItemDataRole.UserRole + 1)
        
        new_name, ok = QInputDialog.getText(self, "编辑标签", "输入新的标签名称:", text=old_name)
        if ok and new_name.strip():
            if self.db.update_tag_name(tag_id, new_name.strip()):
                self._refresh_tags_list()
                self._append_log(f"已更新标签: {old_name} -> {new_name.strip()}")
                QMessageBox.information(self, "成功", "标签已更新")
            else:
                QMessageBox.warning(self, "警告", "更新标签失败")

    def _delete_selected_tag(self):
        current_row = self.tags_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "警告", "请先选择一个标签")
            return
        
        item = self.tags_list.currentItem()
        if not item:
            return
        
        tag_id = item.data(Qt.ItemDataRole.UserRole)
        name = item.data(Qt.ItemDataRole.UserRole + 1)
        
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除标签 '{name}' 吗？\n此操作不会删除文件。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            if self.db.delete_tag(tag_id):
                self._refresh_tags_list()
                self._append_log(f"已删除标签: {name}")
                QMessageBox.information(self, "成功", "标签已删除")
            else:
                QMessageBox.warning(self, "警告", "删除标签失败")

    def _on_tag_selected(self, row):
        if row < 0:
            return
        
        item = self.tags_list.item(row)
        if not item:
            return
        
        tag_id = item.data(Qt.ItemDataRole.UserRole)
        name = item.data(Qt.ItemDataRole.UserRole + 1)
        
        files = self.db.get_files_by_tag(tag_id)
        
        self.tag_search_result_table.setRowCount(0)
        self.tag_search_result_table.setRowCount(len(files))
        
        for row, file_data in enumerate(files):
            file_path = file_data[0]
            filename = Path(file_path).name
            
            tags = self.db.get_file_tags(file_path)
            tag_names = ', '.join([t[1] for t in tags])
            
            self.tag_search_result_table.setItem(row, 0, QTableWidgetItem(filename))
            self.tag_search_result_table.setItem(row, 1, QTableWidgetItem(tag_names))
            self.tag_search_result_table.setItem(row, 2, QTableWidgetItem(file_path))

    def _on_assign_tag_changed(self, index):
        pass

    def _browse_tag_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择文件")
        if files:
            for file_path in files:
                if os.path.isfile(file_path):
                    self.tag_file_list.addItem(file_path)
            self.tag_file_path_edit.setText(f"{len(files)} 个文件已添加")

    def _browse_tag_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if folder:
            self.tag_file_path_edit.setText(folder)
            self._load_files_to_tag_list(folder)

    def _load_files_to_tag_list(self, folder):
        self.tag_file_list.clear()
        for filename in os.listdir(folder):
            file_path = os.path.join(folder, filename)
            if os.path.isfile(file_path):
                self.tag_file_list.addItem(file_path)

    def _add_files_to_tag_list(self):
        files, _ = QFileDialog.getOpenFileNames(self, "选择文件")
        if files:
            for file_path in files:
                if os.path.isfile(file_path):
                    self.tag_file_list.addItem(file_path)

    def _clear_tag_file_list(self):
        self.tag_file_list.clear()
        self.file_tags_label.setText("选择文件查看其标签")

    def _on_tag_file_selected(self, row):
        if row < 0:
            return
        
        item = self.tag_file_list.item(row)
        if not item:
            return
        
        file_path = item.text()
        tags = self.db.get_file_tags(file_path)
        
        if tags:
            tag_info = []
            for tag in tags:
                tag_id, name, color, description = tag
                tag_info.append(f"【{name}】 (ID: {tag_id})")
            self.file_tags_label.setText(f"文件: {Path(file_path).name}\n\n标签:\n" + '\n'.join(tag_info))
        else:
            self.file_tags_label.setText(f"文件: {Path(file_path).name}\n\n暂无标签")

    def _get_selected_tag_files(self):
        selected_items = self.tag_file_list.selectedItems()
        if not selected_items:
            for i in range(self.tag_file_list.count()):
                item = self.tag_file_list.item(i)
                if item:
                    selected_items.append(item)
        return selected_items

    def _assign_tag_to_files(self):
        tag_index = self.tag_assign_combo.currentIndex()
        if tag_index < 0:
            QMessageBox.warning(self, "警告", "请先选择标签")
            return
        
        tag_id = self.tag_assign_combo.itemData(tag_index)
        tag_name = self.tag_assign_combo.currentText()
        
        selected_items = self._get_selected_tag_files()
        if not selected_items:
            QMessageBox.warning(self, "警告", "请先选择文件或添加文件到列表")
            return
        
        count = 0
        for item in selected_items:
            file_path = item.text()
            if self.db.add_tag_to_file(file_path, tag_id):
                count += 1
        
        self._append_log(f"已为 {count} 个文件添加标签: {tag_name}")
        QMessageBox.information(self, "成功", f"已为 {count} 个文件添加标签 '{tag_name}'")
        
        self._refresh_tags_list()

    def _remove_tag_from_files(self):
        tag_index = self.tag_assign_combo.currentIndex()
        if tag_index < 0:
            QMessageBox.warning(self, "警告", "请先选择标签")
            return
        
        tag_id = self.tag_assign_combo.itemData(tag_index)
        tag_name = self.tag_assign_combo.currentText()
        
        selected_items = self._get_selected_tag_files()
        if not selected_items:
            QMessageBox.warning(self, "警告", "请先选择文件或添加文件到列表")
            return
        
        count = 0
        for item in selected_items:
            file_path = item.text()
            if self.db.remove_tag_from_file(file_path, tag_id):
                count += 1
        
        self._append_log(f"已从 {count} 个文件移除标签: {tag_name}")
        QMessageBox.information(self, "成功", f"已从 {count} 个文件移除标签 '{tag_name}'")
        
        self._refresh_tags_list()

    def _search_files_by_tags(self):
        tag_index = self.tag_search_combo.currentIndex()
        if tag_index < 0:
            QMessageBox.warning(self, "警告", "请先选择标签")
            return
        
        tag_id = self.tag_search_combo.itemData(tag_index)
        
        files = self.db.get_files_by_tag(tag_id)
        
        self.tag_search_result_table.setRowCount(0)
        self.tag_search_result_table.setRowCount(len(files))
        
        for row, file_data in enumerate(files):
            file_path = file_data[0]
            filename = Path(file_path).name
            
            tags = self.db.get_file_tags(file_path)
            tag_names = ', '.join([t[1] for t in tags])
            
            self.tag_search_result_table.setItem(row, 0, QTableWidgetItem(filename))
            self.tag_search_result_table.setItem(row, 1, QTableWidgetItem(tag_names))
            self.tag_search_result_table.setItem(row, 2, QTableWidgetItem(file_path))
        
        self._append_log(f"搜索完成，找到 {len(files)} 个带标签的文件")

    def _refresh_quick_access_list(self):
        self.quick_access_list.clear()
        items = self.db.get_quick_access(20)
        
        for item_data in items:
            item_id, path, name, item_type, access_count, last_accessed = item_data
            display_text = f"{name} (访问: {access_count}次)"
            
            item = QListWidgetItem(display_text)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setData(Qt.ItemDataRole.UserRole + 1, name)
            item.setData(Qt.ItemDataRole.UserRole + 2, item_type)
            item.setData(Qt.ItemDataRole.UserRole + 3, access_count)
            
            if item_type == 'folder':
                item.setIcon(self.style().standardIcon(QApplication.style().StandardPixmap.SP_DirIcon))
            else:
                item.setIcon(self.style().standardIcon(QApplication.style().StandardPixmap.SP_FileIcon))
            
            self.quick_access_list.addItem(item)
        
        self._refresh_history_list()

    def _refresh_history_list(self):
        self.history_list.clear()
        items = self.db.get_access_history(50)
        
        for item_data in items:
            path, name, item_type, last_accessed = item_data
            display_text = f"{name}"
            
            item = QListWidgetItem(display_text)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setData(Qt.ItemDataRole.UserRole + 1, name)
            item.setData(Qt.ItemDataRole.UserRole + 2, item_type)
            item.setToolTip(f"{path}\n最后访问: {last_accessed}")
            
            if item_type == 'folder':
                item.setIcon(self.style().standardIcon(QApplication.style().StandardPixmap.SP_DirIcon))
            else:
                item.setIcon(self.style().standardIcon(QApplication.style().StandardPixmap.SP_FileIcon))
            
            self.history_list.addItem(item)

    def _on_file_dropped_to_quick_access(self, file_path):
        if not os.path.exists(file_path):
            return
        
        name = Path(file_path).name
        item_type = 'folder' if os.path.isdir(file_path) else 'file'
        
        if self.db.add_to_quick_access(file_path, name, item_type):
            self._append_log(f"已添加到快速访问: {file_path}")
            self._refresh_quick_access_list()
            self.status_bar.showMessage(f"已添加到快速访问: {name}")

    def _on_quick_access_item_double_clicked(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        name = item.data(Qt.ItemDataRole.UserRole + 1)
        item_type = item.data(Qt.ItemDataRole.UserRole + 2)
        
        if not path or not os.path.exists(path):
            QMessageBox.warning(self, "警告", f"路径不存在: {path}")
            return
        
        self.db.add_to_quick_access(path, name, item_type)
        self.db.add_to_history(path, name, item_type)
        
        self._refresh_quick_access_list()
        self._refresh_history_list()
        
        self._append_log(f"打开快速访问项: {path}")
        
        try:
            if os.path.isdir(path):
                os.startfile(path)
            else:
                os.startfile(os.path.dirname(path))
        except Exception as e:
            QMessageBox.warning(self, "错误", f"无法打开: {e}")

    def _on_quick_access_context_menu(self, pos):
        item = self.quick_access_list.itemAt(pos)
        if not item:
            return
        
        menu = QMenu(self)
        open_action = menu.addAction("打开")
        open_location_action = menu.addAction("打开所在位置")
        remove_action = menu.addAction("从快速访问移除")
        
        action = menu.exec(self.quick_access_list.mapToGlobal(pos))
        
        if action == open_action:
            self._on_quick_access_item_double_clicked(item)
        elif action == open_location_action:
            path = item.data(Qt.ItemDataRole.UserRole)
            if path and os.path.exists(path):
                try:
                    if os.path.isdir(path):
                        os.startfile(path)
                    else:
                        os.startfile(os.path.dirname(path))
                except Exception as e:
                    QMessageBox.warning(self, "错误", f"无法打开: {e}")
        elif action == remove_action:
            path = item.data(Qt.ItemDataRole.UserRole)
            name = item.data(Qt.ItemDataRole.UserRole + 1)
            if self.db.remove_from_quick_access(path):
                self._append_log(f"已从快速访问移除: {path}")
                self._refresh_quick_access_list()
                self.status_bar.showMessage(f"已从快速访问移除: {name}")

    def _add_current_to_quick_access(self):
        folder_path = QFileDialog.getExistingDirectory(self, "选择文件夹添加到快速访问")
        if folder_path:
            name = Path(folder_path).name
            if self.db.add_to_quick_access(folder_path, name, 'folder'):
                self._append_log(f"已添加到快速访问: {folder_path}")
                self._refresh_quick_access_list()
                self.status_bar.showMessage(f"已添加到快速访问: {name}")

    def _on_history_item_double_clicked(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        name = item.data(Qt.ItemDataRole.UserRole + 1)
        item_type = item.data(Qt.ItemDataRole.UserRole + 2)
        
        if not path or not os.path.exists(path):
            QMessageBox.warning(self, "警告", f"路径不存在: {path}")
            return
        
        self.db.add_to_history(path, name, item_type)
        self._refresh_history_list()
        
        self._append_log(f"打开历史记录项: {path}")
        
        try:
            if os.path.isdir(path):
                os.startfile(path)
            else:
                os.startfile(os.path.dirname(path))
        except Exception as e:
            QMessageBox.warning(self, "错误", f"无法打开: {e}")

    def _on_history_context_menu(self, pos):
        item = self.history_list.itemAt(pos)
        if not item:
            return
        
        menu = QMenu(self)
        open_action = menu.addAction("打开")
        add_to_quick_access_action = menu.addAction("添加到快速访问")
        
        action = menu.exec(self.history_list.mapToGlobal(pos))
        
        if action == open_action:
            self._on_history_item_double_clicked(item)
        elif action == add_to_quick_access_action:
            path = item.data(Qt.ItemDataRole.UserRole)
            name = item.data(Qt.ItemDataRole.UserRole + 1)
            item_type = item.data(Qt.ItemDataRole.UserRole + 2)
            if self.db.add_to_quick_access(path, name, item_type):
                self._append_log(f"已添加到快速访问: {path}")
                self._refresh_quick_access_list()
                self.status_bar.showMessage(f"已添加到快速访问: {name}")

    def _clear_access_history(self):
        reply = QMessageBox.question(
            self, "确认清空",
            "确定要清空所有访问历史记录吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            if self.db.clear_access_history():
                self._refresh_history_list()
                self._append_log("已清空所有访问历史记录")
                self.status_bar.showMessage("已清空访问历史记录")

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
