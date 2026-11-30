"""Sing-box 代理设置对话框 - 订阅管理"""

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QListWidget,
    QMessageBox,
)


class SingBoxSettingsDialog(QDialog):
    """Sing-box 代理设置对话框 - 专注于订阅管理和规则源管理"""

    _add_done_signal = pyqtSignal(str)
    _update_done_signal = pyqtSignal(str)
    _add_rule_done_signal = pyqtSignal(str)
    _update_rule_done_signal = pyqtSignal(str)

    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin

        self.setWindowTitle("订阅管理")
        self.setFixedSize(450, 600)

        self._add_done_signal.connect(self._on_add_done)
        self._update_done_signal.connect(self._on_update_done)
        self._add_rule_done_signal.connect(self._on_add_rule_done)
        self._update_rule_done_signal.connect(self._on_update_rule_done)

        self._init_ui()
        self._refresh_list()
        self._refresh_rule_list()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # 订阅列表
        list_label = QLabel("订阅列表:")
        list_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #333;")
        layout.addWidget(list_label)

        self.sub_list = QListWidget()
        self.sub_list.setStyleSheet("""
            QListWidget {
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 4px;
                background: white;
            }
            QListWidget::item {
                padding: 8px;
                border-bottom: 1px solid #eee;
            }
            QListWidget::item:selected {
                background: #e3f2fd;
                color: #1565c0;
            }
        """)
        self.sub_list.currentRowChanged.connect(self._on_list_selection_changed)
        layout.addWidget(self.sub_list)

        # 编辑区域
        edit_label = QLabel("编辑订阅:")
        edit_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #333;")
        layout.addWidget(edit_label)

        name_layout = QHBoxLayout()
        name_label = QLabel("名称:")
        name_label.setStyleSheet("font-size: 12px; color: #666;")
        name_label.setFixedWidth(40)
        name_layout.addWidget(name_label)
        self.sub_name_edit = QLineEdit()
        self.sub_name_edit.setPlaceholderText("可选，用于标识订阅")
        self.sub_name_edit.setStyleSheet("""
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
            }
            QLineEdit:focus { border-color: #4A90D9; }
        """)
        name_layout.addWidget(self.sub_name_edit)
        layout.addLayout(name_layout)

        url_layout = QHBoxLayout()
        url_label = QLabel("链接:")
        url_label.setStyleSheet("font-size: 12px; color: #666;")
        url_label.setFixedWidth(40)
        url_layout.addWidget(url_label)
        self.sub_url_edit = QLineEdit()
        self.sub_url_edit.setPlaceholderText("支持 Clash/V2Ray/SS/Trojan 订阅链接")
        self.sub_url_edit.setStyleSheet("""
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
            }
            QLineEdit:focus { border-color: #4A90D9; }
        """)
        url_layout.addWidget(self.sub_url_edit)
        layout.addLayout(url_layout)

        # 按钮区域
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        add_btn = QPushButton("添加")
        add_btn.setStyleSheet("""
            QPushButton {
                background: #4CAF50;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: #388E3C; }
        """)
        add_btn.clicked.connect(self._add_subscription)
        btn_layout.addWidget(add_btn)

        update_info_btn = QPushButton("修改")
        update_info_btn.setStyleSheet("""
            QPushButton {
                background: #2196F3;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: #1976D2; }
        """)
        update_info_btn.clicked.connect(self._update_subscription_info)
        btn_layout.addWidget(update_info_btn)

        refresh_btn = QPushButton("更新节点")
        refresh_btn.setStyleSheet("""
            QPushButton {
                background: #FF9800;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
        """)
        refresh_btn.clicked.connect(self._refresh_nodes)
        btn_layout.addWidget(refresh_btn)

        delete_btn = QPushButton("删除")
        delete_btn.setStyleSheet("""
            QPushButton {
                background: #F44336;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: #D32F2F; }
        """)
        delete_btn.clicked.connect(self._delete_subscription)
        btn_layout.addWidget(delete_btn)

        layout.addLayout(btn_layout)

        # 状态标签
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("font-size: 12px; color: #666;")
        layout.addWidget(self.status_label)

        # 规则源管理区域
        rule_group_label = QLabel("分流规则管理:")
        rule_group_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #333;")
        layout.addWidget(rule_group_label)
        
        # 规则源选择
        rule_select_layout = QHBoxLayout()
        rule_select_label = QLabel("当前规则源:")
        rule_select_label.setStyleSheet("font-size: 12px; color: #666;")
        rule_select_label.setFixedWidth(70)
        rule_select_layout.addWidget(rule_select_label)
        
        from PyQt5.QtWidgets import QComboBox
        self.rule_combo = QComboBox()
        self.rule_combo.setFixedHeight(30)
        self.rule_combo.setStyleSheet("""
            QComboBox {
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
                background: white;
            }
            QComboBox:focus { border-color: #4A90D9; }
        """)
        self.rule_combo.currentIndexChanged.connect(self._on_rule_source_changed)
        rule_select_layout.addWidget(self.rule_combo)
        
        rule_select_layout.addStretch()
        layout.addLayout(rule_select_layout)
        
        # 规则源列表
        self.rule_list = QListWidget()
        self.rule_list.setFixedHeight(120)
        self.rule_list.setStyleSheet("""
            QListWidget {
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 4px;
                background: white;
            }
            QListWidget::item {
                padding: 6px;
                border-bottom: 1px solid #eee;
            }
            QListWidget::item:selected {
                background: #e8f5e9;
                color: #2e7d32;
            }
        """)
        self.rule_list.currentRowChanged.connect(self._on_rule_list_selection_changed)
        layout.addWidget(self.rule_list)
        
        # 规则源编辑区域
        rule_edit_layout = QVBoxLayout()
        rule_edit_layout.setSpacing(8)
        
        rule_name_layout = QHBoxLayout()
        rule_name_label = QLabel("名称:")
        rule_name_label.setStyleSheet("font-size: 12px; color: #666;")
        rule_name_label.setFixedWidth(40)
        rule_name_layout.addWidget(rule_name_label)
        self.rule_name_edit = QLineEdit()
        self.rule_name_edit.setPlaceholderText("规则源名称")
        self.rule_name_edit.setStyleSheet("""
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
            }
            QLineEdit:focus { border-color: #4A90D9; }
        """)
        rule_name_layout.addWidget(self.rule_name_edit)
        rule_edit_layout.addLayout(rule_name_layout)
        
        rule_type_layout = QHBoxLayout()
        rule_type_label = QLabel("类型:")
        rule_type_label.setStyleSheet("font-size: 12px; color: #666;")
        rule_type_label.setFixedWidth(40)
        rule_type_layout.addWidget(rule_type_label)
        
        self.rule_type_combo = QComboBox()
        self.rule_type_combo.addItems(["builtin", "url", "file"])
        self.rule_type_combo.setCurrentText("builtin")
        self.rule_type_combo.setStyleSheet("""
            QComboBox {
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
                background: white;
            }
            QComboBox:focus { border-color: #4A90D9; }
        """)
        self.rule_type_combo.currentTextChanged.connect(self._on_rule_type_changed)
        rule_type_layout.addWidget(self.rule_type_combo)
        rule_edit_layout.addLayout(rule_type_layout)
        
        rule_source_layout = QHBoxLayout()
        rule_source_label = QLabel("来源:")
        rule_source_label.setStyleSheet("font-size: 12px; color: #666;")
        rule_source_label.setFixedWidth(40)
        rule_source_layout.addWidget(rule_source_label)
        self.rule_source_edit = QLineEdit()
        self.rule_source_edit.setPlaceholderText("URL 或文件路径（builtin 类型可留空）")
        self.rule_source_edit.setStyleSheet("""
            QLineEdit {
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 12px;
            }
            QLineEdit:focus { border-color: #4A90D9; }
        """)
        rule_source_layout.addWidget(self.rule_source_edit)
        rule_edit_layout.addLayout(rule_source_layout)
        
        layout.addLayout(rule_edit_layout)
        
        # 规则源按钮区域
        rule_btn_layout = QHBoxLayout()
        rule_btn_layout.setSpacing(10)
        
        add_rule_btn = QPushButton("添加")
        add_rule_btn.setStyleSheet("""
            QPushButton {
                background: #4CAF50;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: #388E3C; }
        """)
        add_rule_btn.clicked.connect(self._add_rule_source)
        rule_btn_layout.addWidget(add_rule_btn)
        
        update_rule_info_btn = QPushButton("修改")
        update_rule_info_btn.setStyleSheet("""
            QPushButton {
                background: #2196F3;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: #1976D2; }
        """)
        update_rule_info_btn.clicked.connect(self._update_rule_source_info)
        rule_btn_layout.addWidget(update_rule_info_btn)
        
        update_rule_btn = QPushButton("更新规则")
        update_rule_btn.setStyleSheet("""
            QPushButton {
                background: #FF9800;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: #F57C00; }
        """)
        update_rule_btn.clicked.connect(self._update_rule_source)
        rule_btn_layout.addWidget(update_rule_btn)
        
        delete_rule_btn = QPushButton("删除")
        delete_rule_btn.setStyleSheet("""
            QPushButton {
                background: #F44336;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover { background: #D32F2F; }
        """)
        delete_rule_btn.clicked.connect(self._delete_rule_source)
        rule_btn_layout.addWidget(delete_rule_btn)
        
        layout.addLayout(rule_btn_layout)

        # 底部按钮
        bottom_layout = QHBoxLayout()
        bottom_layout.addStretch()

        close_btn = QPushButton("关闭")
        close_btn.setFixedWidth(80)
        close_btn.setStyleSheet("""
            QPushButton {
                background: #f0f0f0;
                color: #333;
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 8px 16px;
            }
            QPushButton:hover { background: #e0e0e0; }
        """)
        close_btn.clicked.connect(self.close)
        bottom_layout.addWidget(close_btn)

        layout.addLayout(bottom_layout)

    def _refresh_list(self):
        """刷新订阅列表"""
        self.sub_list.clear()
        subs = self.plugin.get_subscriptions()
        active_index = self.plugin.get_active_subscription_index()

        for i, sub in enumerate(subs):
            name = sub.get("name", f"订阅 {i + 1}")
            node_count = len(sub.get("nodes", []))
            prefix = "✅ " if i == active_index else ""
            self.sub_list.addItem(f"{prefix}{name} ({node_count} 个节点)")

        if subs:
            self.sub_list.setCurrentRow(active_index)

        total_nodes = len(self.plugin.get_nodes())
        self.status_label.setText(f"当前激活订阅: {total_nodes} 个节点")
        self.plugin.notify_data_changed()

    def _on_list_selection_changed(self, row):
        """列表选择变化"""
        subs = self.plugin.get_subscriptions()
        if 0 <= row < len(subs):
            self.sub_name_edit.setText(subs[row].get("name", ""))
            self.sub_url_edit.setText(subs[row].get("url", ""))
        else:
            self.sub_name_edit.clear()
            self.sub_url_edit.clear()

    def _add_subscription(self):
        """添加订阅"""
        name = self.sub_name_edit.text().strip()
        url = self.sub_url_edit.text().strip()

        if not url:
            QMessageBox.warning(self, "提示", "请输入订阅链接")
            return

        self.status_label.setText("正在添加订阅并获取节点...")
        self.repaint()

        import threading
        def do_add():
            try:
                self.plugin.add_subscription(url, name)
                self._add_done_signal.emit("")
            except Exception as e:
                print(f"添加订阅失败: {e}")
                self._add_done_signal.emit(str(e))

        thread = threading.Thread(target=do_add, daemon=True)
        thread.start()

    def _on_add_done(self, error=""):
        """添加完成"""
        self._refresh_list()
        self.sub_name_edit.clear()
        self.sub_url_edit.clear()
        if error:
            self.status_label.setText(f"添加失败: {error}")
        else:
            node_count = len(self.plugin.get_nodes())
            self.status_label.setText(f"订阅添加成功，当前 {node_count} 个节点")

    def _update_subscription_info(self):
        """修改订阅信息"""
        row = self.sub_list.currentRow()
        if row < 0:
            QMessageBox.warning(self, "提示", "请先选择要修改的订阅")
            return

        name = self.sub_name_edit.text().strip()
        url = self.sub_url_edit.text().strip()

        if not url:
            QMessageBox.warning(self, "提示", "请输入订阅链接")
            return

        self.plugin.update_subscription_info(row, url, name)
        self._refresh_list()
        self.status_label.setText("订阅信息已更新")

    def _delete_subscription(self):
        """删除订阅"""
        row = self.sub_list.currentRow()
        if row < 0:
            QMessageBox.warning(self, "提示", "请先选择要删除的订阅")
            return

        reply = QMessageBox.question(
            self, "确认删除", "确定要删除选中的订阅吗？",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            self.plugin.remove_subscription(row)
            self._refresh_list()
            self.sub_name_edit.clear()
            self.sub_url_edit.clear()
            self.status_label.setText("订阅已删除")

    def _refresh_nodes(self):
        """更新节点"""
        row = self.sub_list.currentRow()
        if row < 0:
            QMessageBox.warning(self, "提示", "请先选择要更新的订阅")
            return

        self.status_label.setText("正在更新节点...")
        self.repaint()

        import threading
        def do_update():
            try:
                self.plugin.update_subscription(row)
                self._update_done_signal.emit("")
            except Exception as e:
                print(f"更新节点失败: {e}")
                self._update_done_signal.emit(str(e))

        thread = threading.Thread(target=do_update, daemon=True)
        thread.start()

    def _on_update_done(self, error=""):
        """更新完成"""
        self._refresh_list()
        if error:
            self.status_label.setText(f"更新失败: {error}")
        else:
            node_count = len(self.plugin.get_nodes())
            self.status_label.setText(f"更新完成，当前订阅: {node_count} 个节点")
    
    # ==================== 规则源管理方法 ====================
    
    def _refresh_rule_list(self):
        """刷新规则源列表"""
        self.rule_list.clear()
        rule_sources = self.plugin.get_rule_sources()
        active_index = self.plugin.get_active_rule_source_index()
        
        for i, rule_source in enumerate(rule_sources):
            name = rule_source.get("name", f"规则源 {i + 1}")
            rule_type = rule_source.get("type", "builtin")
            rule_count = len(rule_source.get("rules", []))
            prefix = "✅ " if i == active_index else ""
            self.rule_list.addItem(f"{prefix}{name} ({rule_type}, {rule_count} 条规则)")
        
        if rule_sources:
            self.rule_list.setCurrentRow(active_index)
        
        # 更新规则源下拉框
        self.rule_combo.blockSignals(True)
        self.rule_combo.clear()
        for i, rule_source in enumerate(rule_sources):
            name = rule_source.get("name", f"规则源 {i + 1}")
            self.rule_combo.addItem(name)
        if 0 <= active_index < len(rule_sources):
            self.rule_combo.setCurrentIndex(active_index)
        self.rule_combo.blockSignals(False)
        
        self.plugin.notify_data_changed()
    
    def _on_rule_source_changed(self, index):
        """规则源下拉框选择变化"""
        if self.rule_combo.isEnabled():
            self.plugin.set_active_rule_source(index)
            self._refresh_rule_list()
    
    def _on_rule_list_selection_changed(self, row):
        """规则源列表选择变化"""
        rule_sources = self.plugin.get_rule_sources()
        if 0 <= row < len(rule_sources):
            rule_source = rule_sources[row]
            self.rule_name_edit.setText(rule_source.get("name", ""))
            self.rule_type_combo.setCurrentText(rule_source.get("type", "builtin"))
            self.rule_source_edit.setText(rule_source.get("source", ""))
        else:
            self.rule_name_edit.clear()
            self.rule_type_combo.setCurrentText("builtin")
            self.rule_source_edit.clear()
    
    def _on_rule_type_changed(self, rule_type):
        """规则类型变化"""
        if rule_type == "builtin":
            self.rule_source_edit.setEnabled(False)
            self.rule_source_edit.setPlaceholderText("内置规则无需填写来源")
        else:
            self.rule_source_edit.setEnabled(True)
            if rule_type == "url":
                self.rule_source_edit.setPlaceholderText("输入规则 URL 地址")
            elif rule_type == "file":
                self.rule_source_edit.setPlaceholderText("输入本地规则文件路径")
    
    def _add_rule_source(self):
        """添加规则源"""
        name = self.rule_name_edit.text().strip()
        rule_type = self.rule_type_combo.currentText()
        source = self.rule_source_edit.text().strip()
        
        if rule_type == "url" and not source:
            QMessageBox.warning(self, "提示", "URL 类型的规则源需要输入来源地址")
            return
        
        self.status_label.setText("正在添加规则源...")
        self.repaint()
        
        import threading
        def do_add():
            try:
                self.plugin.add_rule_source(name, rule_type, source)
                self._add_rule_done_signal.emit("")
            except Exception as e:
                print(f"添加规则源失败: {e}")
                self._add_rule_done_signal.emit(str(e))
        
        thread = threading.Thread(target=do_add, daemon=True)
        thread.start()
    
    def _on_add_rule_done(self, error=""):
        """添加规则源完成"""
        self._refresh_rule_list()
        self.rule_name_edit.clear()
        self.rule_source_edit.clear()
        if error:
            self.status_label.setText(f"添加规则源失败: {error}")
        else:
            self.status_label.setText("规则源添加成功")
    
    def _update_rule_source_info(self):
        """修改规则源信息"""
        row = self.rule_list.currentRow()
        if row < 0:
            QMessageBox.warning(self, "提示", "请先选择要修改的规则源")
            return
        
        name = self.rule_name_edit.text().strip()
        rule_type = self.rule_type_combo.currentText()
        source = self.rule_source_edit.text().strip()
        
        if rule_type == "url" and not source:
            QMessageBox.warning(self, "提示", "URL 类型的规则源需要输入来源地址")
            return
        
        self.plugin.update_rule_source_info(row, name, rule_type, source)
        self._refresh_rule_list()
        self.status_label.setText("规则源信息已更新")
    
    def _delete_rule_source(self):
        """删除规则源"""
        row = self.rule_list.currentRow()
        if row < 0:
            QMessageBox.warning(self, "提示", "请先选择要删除的规则源")
            return
        
        reply = QMessageBox.question(
            self, "确认删除", "确定要删除选中的规则源吗？",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.plugin.remove_rule_source(row)
            self._refresh_rule_list()
            self.rule_name_edit.clear()
            self.rule_source_edit.clear()
            self.status_label.setText("规则源已删除")
    
    def _update_rule_source(self):
        """更新规则源（从URL获取规则）"""
        row = self.rule_list.currentRow()
        if row < 0:
            QMessageBox.warning(self, "提示", "请先选择要更新的规则源")
            return
        
        rule_sources = self.plugin.get_rule_sources()
        if row >= len(rule_sources):
            return
        
        rule_source = rule_sources[row]
        if rule_source.get("type") != "url":
            QMessageBox.warning(self, "提示", "只有 URL 类型的规则源才能更新")
            return
        
        if not rule_source.get("source"):
            QMessageBox.warning(self, "提示", "规则源没有设置 URL 地址")
            return
        
        self.status_label.setText("正在更新规则源...")
        self.repaint()
        
        import threading
        def do_update():
            try:
                self.plugin.update_rule_source(row)
                self._update_rule_done_signal.emit("")
            except Exception as e:
                print(f"更新规则源失败: {e}")
                self._update_rule_done_signal.emit(str(e))
        
        thread = threading.Thread(target=do_update, daemon=True)
        thread.start()
    
    def _on_update_rule_done(self, error=""):
        """更新规则源完成"""
        self._refresh_rule_list()
        if error:
            self.status_label.setText(f"更新规则源失败: {error}")
        else:
            rule_sources = self.plugin.get_rule_sources()
            active_index = self.plugin.get_active_rule_source_index()
            if 0 <= active_index < len(rule_sources):
                rule_count = len(rule_sources[active_index].get("rules", []))
                self.status_label.setText(f"规则源更新完成，当前规则源: {rule_count} 条规则")
            else:
                self.status_label.setText("规则源更新完成")