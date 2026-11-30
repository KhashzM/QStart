"""Dock 栏应用管理对话框"""

import os

from PyQt5.QtCore import Qt, pyqtSignal, QSize
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class DockAppItemWidget(QWidget):
    """单个应用条目"""

    delete_clicked = pyqtSignal(str)  # 传递应用路径

    def __init__(self, app_info: dict, parent=None):
        super().__init__(parent)
        self.app_info = app_info
        self._setup_ui()

    def _setup_ui(self):
        self.setFixedHeight(44)
        self.setObjectName("dock-app-item")
        self.setStyleSheet("""
            QWidget#dock-app-item {
                background: white;
                border: 1px solid #e8e8e8;
                border-radius: 8px;
            }
            QWidget#dock-app-item:hover {
                background: #f0f7ff;
                border-color: #4A90D9;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(8)

        # 图标
        icon_label = QLabel()
        icon_label.setFixedSize(24, 24)
        icon_label.setAlignment(Qt.AlignCenter)

        # 根据类型加载图标
        item_type = self.app_info.get('type', 'app')
        if item_type == 'plugin':
            icon_label.setText("🔌")
        else:
            # 加载应用图标
            app_path = self.app_info.get('path', '')
            if app_path and os.path.exists(app_path):
                try:
                    from PyQt5.QtWidgets import QFileIconProvider
                    from PyQt5.QtCore import QFileInfo
                    provider = QFileIconProvider()
                    file_info = QFileInfo(app_path)
                    icon = provider.icon(file_info)
                    if not icon.isNull():
                        pixmap = icon.pixmap(24, 24)
                        icon_label.setPixmap(pixmap)
                    else:
                        icon_label.setText("📦")
                except Exception:
                    icon_label.setText("📦")
            else:
                icon_label.setText("📦")

        icon_label.setStyleSheet("""
            QLabel {
                background: #f5f5f5;
                border-radius: 4px;
                font-size: 14px;
            }
        """)
        layout.addWidget(icon_label)

        # 应用信息
        info_layout = QVBoxLayout()
        info_layout.setSpacing(1)
        info_layout.setContentsMargins(0, 0, 0, 0)
        info_layout.setAlignment(Qt.AlignVCenter)

        name_label = QLabel(self.app_info.get('name', '未命名'))
        name_label.setStyleSheet("color: #333; font-size: 12px; font-weight: 500;")
        info_layout.addWidget(name_label)

        # 根据类型显示不同的描述
        item_type = self.app_info.get('type', 'app')
        if item_type == 'plugin':
            desc_text = "插件功能"
        else:
            path = self.app_info.get('path', '')
            desc_text = path
        
        desc_label = QLabel()
        desc_label.setStyleSheet("color: #888; font-size: 10px;")
        desc_label.setWordWrap(False)
        fm = desc_label.fontMetrics()
        elided = fm.elidedText(desc_text, Qt.ElideMiddle, 300)
        desc_label.setText(elided)
        desc_label.setToolTip(desc_text)
        info_layout.addWidget(desc_label)

        layout.addLayout(info_layout, 1)

        # 删除按钮
        delete_btn = QPushButton("移除")
        delete_btn.setFixedSize(50, 22)
        delete_btn.setStyleSheet("""
            QPushButton {
                background: #dc3545;
                color: white;
                border: none;
                border-radius: 3px;
                font-size: 11px;
            }
            QPushButton:hover { background: #c82333; }
            QPushButton:pressed { background: #bd2130; }
        """)
        delete_btn.setCursor(Qt.PointingHandCursor)
        delete_btn.clicked.connect(lambda: self.delete_clicked.emit(self.app_info.get('path', '')))
        layout.addWidget(delete_btn)


class DockManagerDialog(QDialog):
    """Dock 栏应用管理对话框"""

    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.setWindowTitle("Dock 栏 - 应用管理")
        self.setMinimumSize(500, 400)
        self._setup_ui()
        self._refresh_list()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(16, 16, 16, 16)

        # 标题
        title_label = QLabel("管理 Dock 栏中的应用")
        title_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #333;")
        layout.addWidget(title_label)

        desc_label = QLabel("添加或移除 Dock 栏中的固定应用")
        desc_label.setStyleSheet("color: #888; font-size: 12px;")
        layout.addWidget(desc_label)

        # 应用列表
        self.app_list = QListWidget()
        self.app_list.setStyleSheet("""
            QListWidget {
                background: #f8f9fa;
                border: 1px solid #e8e8e8;
                border-radius: 8px;
                padding: 4px;
            }
            QListWidget::item {
                padding: 0px;
                margin: 2px 0;
            }
        """)
        layout.addWidget(self.app_list)

        # 按钮区域
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        add_btn = QPushButton("➕ 添加应用")
        add_btn.setStyleSheet("""
            QPushButton {
                background: #28a745;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover { background: #218838; }
            QPushButton:pressed { background: #1e7e34; }
        """)
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._add_app)
        btn_layout.addWidget(add_btn)

        add_plugin_btn = QPushButton("🔌 添加插件")
        add_plugin_btn.setStyleSheet("""
            QPushButton {
                background: #007bff;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover { background: #0069d9; }
            QPushButton:pressed { background: #0062cc; }
        """)
        add_plugin_btn.setCursor(Qt.PointingHandCursor)
        add_plugin_btn.clicked.connect(self._add_plugin)
        btn_layout.addWidget(add_plugin_btn)

        btn_layout.addStretch()

        close_btn = QPushButton("关闭")
        close_btn.setStyleSheet("""
            QPushButton {
                background: #6c757d;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                font-size: 13px;
            }
            QPushButton:hover { background: #5a6268; }
            QPushButton:pressed { background: #545b62; }
        """)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.close)
        btn_layout.addWidget(close_btn)

        layout.addLayout(btn_layout)

    def _refresh_list(self):
        """刷新应用列表"""
        self.app_list.clear()
        pinned_apps = self.plugin.get_pinned_apps()

        for app_info in pinned_apps:
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 44))  # 直接设置高度为44
            widget = DockAppItemWidget(app_info)
            widget.delete_clicked.connect(self._remove_app)

            self.app_list.addItem(item)
            self.app_list.setItemWidget(item, widget)

    def _add_app(self):
        """添加应用"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择要添加到 Dock 的应用",
            "",
            "可执行文件 (*.exe);;所有文件 (*.*)"
        )

        if file_path:
            app_name = os.path.splitext(os.path.basename(file_path))[0]

            # 检查是否已存在
            for app in self.plugin.get_pinned_apps():
                if app.get('path') == file_path:
                    QMessageBox.information(self, "提示", f"{app_name} 已经在 Dock 中了")
                    return

            # 添加
            self.plugin.add_pinned_app(app_name, file_path)
            self._refresh_list()

    def _add_plugin(self):
        """添加插件"""
        # 获取所有可用插件
        plugins = []
        try:
            # 通过插件管理器获取所有插件
            if hasattr(self.plugin, '_plugin_manager') and self.plugin._plugin_manager:
                for plugin_info in self.plugin._plugin_manager._plugins:
                    plugin_name = plugin_info.get('name', '')
                    if plugin_name and plugin_name != 'Dock 栏':
                        # 获取插件的关键词
                        plugin_obj = plugin_info.get('instance')
                        if plugin_obj and hasattr(plugin_obj, 'get_keywords'):
                            keywords = plugin_obj.get_keywords()
                            if keywords:
                                plugins.append((plugin_name, keywords[0]))
                            else:
                                plugins.append((plugin_name, plugin_name.lower().replace(' ', '_')))
                        else:
                            plugins.append((plugin_name, plugin_name.lower().replace(' ', '_')))
        except Exception as e:
            print(f"获取插件列表失败: {e}")
            # 使用预定义列表作为备用
            plugins = [
                ("便签待办", "sticky_note"),
                ("计算器", "calculator"),
                ("剪贴板历史", "clipboard"),
                ("网页搜索", "search"),
                ("AI 问答", "ai"),
            ]
        
        if not plugins:
            QMessageBox.information(self, "提示", "没有找到可用的插件")
            return
        
        # 创建选择对话框
        from PyQt5.QtWidgets import QInputDialog
        plugin_names = [p[0] for p in plugins]
        choice, ok = QInputDialog.getItem(
            self,
            "选择插件",
            "请选择要添加到 Dock 的插件:",
            plugin_names,
            0,
            False
        )
        
        if ok and choice:
            # 找到对应的插件关键词
            for name, keyword in plugins:
                if name == choice:
                    # 检查是否已存在
                    for app in self.plugin.get_pinned_apps():
                        if app.get('path') == keyword and app.get('type') == 'plugin':
                            QMessageBox.information(self, "提示", f"{choice} 已经在 Dock 中了")
                            return
                    
                    # 添加插件
                    self.plugin.add_pinned_app(choice, keyword, "", "plugin")
                    self._refresh_list()
                    break

    def _remove_app(self, app_path: str):
        """移除应用"""
        app_name = os.path.splitext(os.path.basename(app_path))[0]
        reply = QMessageBox.question(
            self,
            "确认移除",
            f"确定要从 Dock 中移除 {app_name} 吗？",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self.plugin.remove_pinned_app(app_path)
            self._refresh_list()
