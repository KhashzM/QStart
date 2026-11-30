"""Sing-box 代理悬浮窗主界面"""

import os
from PyQt5.QtCore import Qt, QPoint, QEvent, QTimer, pyqtSignal
from PyQt5.QtGui import QCursor, QPainter, QColor, QPen, QPolygon
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
)


COLLAPSED_SIZE = 36
EXPANDED_WIDTH = 260
EXPANDED_HEIGHT = 380

_SVG_PATH = os.path.join(os.path.dirname(__file__), "logo.svg")


class WindmillWidget(QWidget):
    """SVG 风车图标控件 - 始终彩色，运行时旋转"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._angle = 0
        self._is_spinning = False
        self.setFixedSize(COLLAPSED_SIZE, COLLAPSED_SIZE)

        self._renderer = QSvgRenderer(_SVG_PATH)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._rotate)

    def start_spin(self):
        self._is_spinning = True
        self._timer.start(30)

    def stop_spin(self):
        self._is_spinning = False
        self._timer.stop()
        self._angle = 0
        self.update()

    def _rotate(self):
        self._angle = (self._angle + 6) % 360
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        cx = self.width() / 2
        cy = self.height() / 2
        painter.translate(cx, cy)
        painter.rotate(self._angle)
        painter.translate(-cx, -cy)

        self._renderer.render(painter)


class SingBoxFloatWindow(QWidget):
    """Sing-box 代理悬浮窗主界面 - 支持收缩/展开和拖动"""
    
    speedtest_done = pyqtSignal()
    refresh_done = pyqtSignal()

    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self._is_collapsed = False
        self._is_dragging = False
        self._drag_start_pos = QPoint()
        self._window_start_pos = QPoint()

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self._init_ui()
        
        # 连接信号
        self.speedtest_done.connect(self._on_speedtest_done)
        self.refresh_done.connect(self._on_refresh_done)
        
        # 注册数据变化回调
        self.plugin._data_changed_callback = self.update_status
        
        self._expand()
        self.update_status()
        self.move(100, 100)
        self.show()
        self.raise_()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._is_collapsed:
            painter.setBrush(QColor(240, 240, 240, 200))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(self.rect())
        else:
            painter.setBrush(QColor(255, 255, 255, 230))
            painter.setPen(QPen(QColor(200, 200, 200), 1))
            painter.drawRoundedRect(self.rect(), 12, 12)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(0)

        icon_layout = QHBoxLayout()
        icon_layout.setContentsMargins(0, 0, 0, 0)

        self.settings_btn = QPushButton("⚙")
        self.settings_btn.setFixedSize(28, 28)
        self.settings_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.settings_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 14px;
                font-size: 16px;
                color: #888;
            }
            QPushButton:hover { background: #e0e0e0; color: #555; }
        """)
        self.settings_btn.setToolTip("订阅管理")
        self.settings_btn.clicked.connect(self._open_settings)
        icon_layout.addWidget(self.settings_btn)

        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.close_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 14px;
                font-size: 14px;
                color: #888;
            }
            QPushButton:hover { background: #ffcdd2; color: #c62828; }
        """)
        self.close_btn.setToolTip("关闭插件")
        self.close_btn.clicked.connect(self._close_plugin)
        icon_layout.addWidget(self.close_btn)

        icon_layout.addStretch()

        self.windmill = WindmillWidget()
        self.windmill.setCursor(QCursor(Qt.OpenHandCursor))
        self.windmill.installEventFilter(self)
        icon_layout.addWidget(self.windmill)

        main_layout.addLayout(icon_layout)

        self.content_widget = QWidget()
        self.content_widget.setStyleSheet("background: transparent; border: none;")
        content_layout = QVBoxLayout(self.content_widget)
        content_layout.setContentsMargins(6, 2, 6, 6)
        content_layout.setSpacing(8)

        header_layout = QHBoxLayout()
        header_layout.setSpacing(8)

        self.status_text = QLabel("代理已停止")
        self.status_text.setStyleSheet("font-size: 14px; font-weight: bold; color: #333;")
        header_layout.addWidget(self.status_text)
        header_layout.addStretch()

        collapse_btn = QPushButton("收起")
        collapse_btn.setCursor(QCursor(Qt.PointingHandCursor))
        collapse_btn.setFixedWidth(40)
        collapse_btn.setStyleSheet("""
            QPushButton {
                background: #e0e0e0;
                color: #666;
                border: none;
                border-radius: 8px;
                font-size: 11px;
                padding: 2px;
            }
            QPushButton:hover { background: #d0d0d0; }
        """)
        collapse_btn.clicked.connect(self._collapse)
        header_layout.addWidget(collapse_btn)
        content_layout.addLayout(header_layout)

        # 订阅选择
        sub_layout = QVBoxLayout()
        sub_layout.setSpacing(4)
        sub_label = QLabel("订阅")
        sub_label.setStyleSheet("font-size: 11px; color: #888; font-weight: bold;")
        sub_layout.addWidget(sub_label)

        self.sub_combo = QComboBox()
        self.sub_combo.setFixedHeight(30)
        self.sub_combo.setStyleSheet("""
            QComboBox {
                font-size: 12px;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
                padding: 4px 28px 4px 10px;
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fafafa, stop:1 #f5f5f5);
                color: #333;
            }
            QComboBox:hover { border-color: #90caf9; background: #f5f9ff; }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: center right;
                width: 24px;
                border: none;
                border-left: 1px solid #e0e0e0;
                border-top-right-radius: 8px;
                border-bottom-right-radius: 8px;
                background: transparent;
            }
            QComboBox::down-arrow {
                width: 10px; height: 10px;
            }
            QComboBox QAbstractItemView {
                border: 1px solid #e0e0e0;
                border-radius: 6px;
                background: white;
                selection-background-color: #e3f2fd;
                selection-color: #1565c0;
                outline: none;
                padding: 4px;
            }
            QComboBox QAbstractItemView::item {
                height: 28px;
                padding: 4px 10px;
                border-radius: 4px;
            }
            QComboBox QAbstractItemView::item:hover {
                background: #f0f7ff;
            }
            QComboBox QAbstractItemView QScrollBar:vertical {
                width: 6px;
                background: transparent;
                margin: 2px;
            }
            QComboBox QAbstractItemView QScrollBar::handle:vertical {
                background: #ccc;
                border-radius: 3px;
                min-height: 20px;
            }
            QComboBox QAbstractItemView QScrollBar::handle:vertical:hover {
                background: #aaa;
            }
            QComboBox QAbstractItemView QScrollBar::add-line:vertical,
            QComboBox QAbstractItemView QScrollBar::sub-line:vertical {
                height: 0;
            }
            QComboBox QAbstractItemView QScrollBar::add-page:vertical,
            QComboBox QAbstractItemView QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        self.sub_combo.currentIndexChanged.connect(self._on_sub_changed)
        sub_layout.addWidget(self.sub_combo)
        content_layout.addLayout(sub_layout)

        node_layout = QVBoxLayout()
        node_layout.setSpacing(4)
        node_label = QLabel("节点")
        node_label.setStyleSheet("font-size: 11px; color: #888; font-weight: bold;")
        node_layout.addWidget(node_label)

        self.node_combo = QComboBox()
        self.node_combo.setFixedHeight(30)
        self.node_combo.setStyleSheet("""
            QComboBox {
                font-size: 12px;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
                padding: 4px 28px 4px 10px;
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fafafa, stop:1 #f5f5f5);
                color: #333;
            }
            QComboBox:hover { border-color: #90caf9; background: #f5f9ff; }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: center right;
                width: 24px;
                border: none;
                border-left: 1px solid #e0e0e0;
                border-top-right-radius: 8px;
                border-bottom-right-radius: 8px;
                background: transparent;
            }
            QComboBox::down-arrow {
                width: 10px; height: 10px;
            }
            QComboBox QAbstractItemView {
                border: 1px solid #e0e0e0;
                border-radius: 6px;
                background: white;
                selection-background-color: #e3f2fd;
                selection-color: #1565c0;
                outline: none;
                padding: 4px;
            }
            QComboBox QAbstractItemView::item {
                height: 28px;
                padding: 4px 10px;
                border-radius: 4px;
            }
            QComboBox QAbstractItemView::item:hover {
                background: #f0f7ff;
            }
            QComboBox QAbstractItemView QScrollBar:vertical {
                width: 6px;
                background: transparent;
                margin: 2px;
            }
            QComboBox QAbstractItemView QScrollBar::handle:vertical {
                background: #ccc;
                border-radius: 3px;
                min-height: 20px;
            }
            QComboBox QAbstractItemView QScrollBar::handle:vertical:hover {
                background: #aaa;
            }
            QComboBox QAbstractItemView QScrollBar::add-line:vertical,
            QComboBox QAbstractItemView QScrollBar::sub-line:vertical {
                height: 0;
            }
            QComboBox QAbstractItemView QScrollBar::add-page:vertical,
            QComboBox QAbstractItemView QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        self.node_combo.currentIndexChanged.connect(self._on_node_changed)
        node_layout.addWidget(self.node_combo)
        content_layout.addLayout(node_layout)

        mode_layout = QVBoxLayout()
        mode_layout.setSpacing(4)
        mode_label = QLabel("模式")
        mode_label.setStyleSheet("font-size: 11px; color: #888; font-weight: bold;")
        mode_layout.addWidget(mode_label)

        mode_btn_layout = QHBoxLayout()
        mode_btn_layout.setSpacing(0)
        self._mode_buttons = []
        modes = [("直连", "direct"), ("分流", "proxy"), ("全局", "global")]
        last_idx = len(modes) - 1
        for i, (text, mode) in enumerate(modes):
            btn = QPushButton(text)
            btn.setFixedHeight(28)
            btn.setCursor(QCursor(Qt.PointingHandCursor))
            btn.setStyleSheet(self._mode_btn_style("normal", i, last_idx))
            btn.clicked.connect(lambda checked, m=mode, idx=i: self._on_mode_btn_clicked(m, idx))
            mode_btn_layout.addWidget(btn)
            self._mode_buttons.append(btn)
        mode_layout.addLayout(mode_btn_layout)
        content_layout.addLayout(mode_layout)

        # 规则源选择
        rule_layout = QVBoxLayout()
        rule_layout.setSpacing(4)
        rule_label = QLabel("规则源")
        rule_label.setStyleSheet("font-size: 11px; color: #888; font-weight: bold;")
        rule_layout.addWidget(rule_label)

        self.rule_combo = QComboBox()
        self.rule_combo.setFixedHeight(30)
        self.rule_combo.setStyleSheet("""
            QComboBox {
                font-size: 12px;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
                padding: 4px 28px 4px 10px;
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fafafa, stop:1 #f5f5f5);
                color: #333;
            }
            QComboBox:hover { border-color: #90caf9; background: #f5f9ff; }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: center right;
                width: 24px;
                border: none;
                border-left: 1px solid #e0e0e0;
                border-top-right-radius: 8px;
                border-bottom-right-radius: 8px;
                background: transparent;
            }
            QComboBox::down-arrow {
                width: 10px; height: 10px;
            }
            QComboBox QAbstractItemView {
                border: 1px solid #e0e0e0;
                border-radius: 6px;
                background: white;
                selection-background-color: #e8f5e9;
                selection-color: #2e7d32;
                outline: none;
                padding: 4px;
            }
            QComboBox QAbstractItemView::item {
                height: 28px;
                padding: 4px 10px;
                border-radius: 4px;
            }
            QComboBox QAbstractItemView::item:hover {
                background: #f0f7ff;
            }
            QComboBox QAbstractItemView QScrollBar:vertical {
                width: 6px;
                background: transparent;
                margin: 2px;
            }
            QComboBox QAbstractItemView QScrollBar::handle:vertical {
                background: #ccc;
                border-radius: 3px;
                min-height: 20px;
            }
            QComboBox QAbstractItemView QScrollBar::handle:vertical:hover {
                background: #aaa;
            }
            QComboBox QAbstractItemView QScrollBar::add-line:vertical,
            QComboBox QAbstractItemView QScrollBar::sub-line:vertical {
                height: 0;
            }
            QComboBox QAbstractItemView QScrollBar::add-page:vertical,
            QComboBox QAbstractItemView QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        self.rule_combo.currentIndexChanged.connect(self._on_rule_changed)
        rule_layout.addWidget(self.rule_combo)
        content_layout.addLayout(rule_layout)

        # 工具按钮区域
        tool_layout = QHBoxLayout()
        tool_layout.setSpacing(8)

        self.refresh_sub_btn = QPushButton("刷新订阅")
        self.refresh_sub_btn.setFixedHeight(28)
        self.refresh_sub_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.refresh_sub_btn.setStyleSheet("""
            QPushButton {
                background: #2196F3;
                color: white;
                border: none;
                border-radius: 8px;
                font-size: 11px;
            }
            QPushButton:hover { background: #1976D2; }
        """)
        self.refresh_sub_btn.clicked.connect(self._refresh_subscription)
        tool_layout.addWidget(self.refresh_sub_btn)

        self.speedtest_btn = QPushButton("测速")
        self.speedtest_btn.setFixedHeight(28)
        self.speedtest_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.speedtest_btn.setStyleSheet("""
            QPushButton {
                background: #FF9800;
                color: white;
                border: none;
                border-radius: 8px;
                font-size: 11px;
            }
            QPushButton:hover { background: #F57C00; }
        """)
        self.speedtest_btn.clicked.connect(self._run_speedtest)
        tool_layout.addWidget(self.speedtest_btn)

        content_layout.addLayout(tool_layout)

        control_layout = QHBoxLayout()
        control_layout.setSpacing(8)

        self.system_proxy_btn = QPushButton("系统代理: 关")
        self.system_proxy_btn.setFixedHeight(28)
        self.system_proxy_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fafafa, stop:1 #f5f5f5);
                color: #666;
                border: 1px solid #e0e0e0;
                border-radius: 8px;
                font-size: 11px;
            }
            QPushButton:hover { background: #f0f7ff; border-color: #90caf9; }
        """)
        self.system_proxy_btn.clicked.connect(self._toggle_system_proxy)
        control_layout.addWidget(self.system_proxy_btn)

        self.toggle_button = QPushButton("启动代理")
        self.toggle_button.setFixedHeight(28)
        self.toggle_button.setStyleSheet("""
            QPushButton {
                background: #4CAF50;
                color: white;
                border: none;
                border-radius: 8px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover { background: #45a049; }
            QPushButton:pressed { background: #388E3C; }
        """)
        self.toggle_button.clicked.connect(self._toggle_proxy)
        control_layout.addWidget(self.toggle_button)

        content_layout.addLayout(control_layout)
        main_layout.addWidget(self.content_widget)

    def eventFilter(self, obj, event):
        if obj == self.windmill and event.type() == QEvent.MouseButtonPress:
            if event.button() == Qt.LeftButton:
                self._is_dragging = True
                self._drag_start_pos = event.globalPos()
                self._window_start_pos = self.pos()
                self.setCursor(Qt.ClosedHandCursor)
                self.grabMouse()
                return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event):
        pass

    def mouseMoveEvent(self, event):
        if self._is_dragging:
            delta = event.globalPos() - self._drag_start_pos
            self.move(self._window_start_pos + delta)

    def mouseReleaseEvent(self, event):
        if self._is_dragging:
            self._is_dragging = False
            self.setCursor(Qt.ArrowCursor)
            self.releaseMouse()
            delta = event.globalPos() - self._drag_start_pos
            if abs(delta.x()) < 5 and abs(delta.y()) < 5:
                self._toggle_collapse()

    def _expand(self):
        old_right = self.x() + self.width()
        old_top = self.y()
        self._is_collapsed = False
        self.settings_btn.show()
        self.close_btn.show()
        self.content_widget.show()
        self.setFixedSize(EXPANDED_WIDTH, EXPANDED_HEIGHT)
        self.move(old_right - EXPANDED_WIDTH, old_top)

    def _collapse(self):
        old_right = self.x() + self.width()
        old_top = self.y()
        self._is_collapsed = True
        self.settings_btn.hide()
        self.close_btn.hide()
        self.content_widget.hide()
        new_w = COLLAPSED_SIZE + 8
        new_h = COLLAPSED_SIZE + 8
        self.setFixedSize(new_w, new_h)
        self.move(old_right - new_w, old_top)

    def _toggle_collapse(self):
        if self._is_collapsed:
            self._expand()
        else:
            self._collapse()

    def update_status(self):
        running = self.plugin.is_running()
        if running:
            self.windmill.start_spin()
            self.status_text.setText("代理运行中")
            self.toggle_button.setText("停止代理")
            self.toggle_button.setStyleSheet("""
                QPushButton {
                    background: #F44336;
                    color: white;
                    border: none;
                    border-radius: 8px;
                    font-size: 11px;
                    font-weight: bold;
                }
                QPushButton:hover { background: #D32F2F; }
            """)
        else:
            self.windmill.stop_spin()
            self.status_text.setText("代理已停止")
            self.toggle_button.setText("启动代理")
            self.toggle_button.setStyleSheet("""
                QPushButton {
                    background: #4CAF50;
                    color: white;
                    border: none;
                    border-radius: 8px;
                    font-size: 11px;
                    font-weight: bold;
                }
                QPushButton:hover { background: #45a049; }
            """)
        self._update_sub_combo()
        self._update_node_combo()
        self._update_mode_buttons()
        self._update_system_proxy_btn()
        self._update_rule_combo()

    def _update_sub_combo(self):
        subs = self.plugin.get_subscriptions()
        active_index = self.plugin.get_active_subscription_index()
        self.sub_combo.blockSignals(True)
        self.sub_combo.clear()
        if not subs:
            self.sub_combo.addItem("暂无订阅")
            self.sub_combo.setEnabled(False)
        else:
            self.sub_combo.setEnabled(True)
            for i, sub in enumerate(subs):
                name = sub.get("name", f"订阅 {i + 1}")
                node_count = len(sub.get("nodes", []))
                self.sub_combo.addItem(f"{name} ({node_count} 个节点)")
            if 0 <= active_index < len(subs):
                self.sub_combo.setCurrentIndex(active_index)
        self.sub_combo.blockSignals(False)

    def _on_sub_changed(self, index):
        if self.sub_combo.isEnabled():
            self.plugin.set_active_subscription(index)
            self._update_node_combo()

    def _update_node_combo(self):
        nodes = self.plugin.get_nodes()
        selected_index = self.plugin._selected_node_index
        self.node_combo.blockSignals(True)
        self.node_combo.clear()
        if not nodes:
            self.node_combo.addItem("暂无节点")
            self.node_combo.setEnabled(False)
            self.node_combo.blockSignals(False)
            return
        self.node_combo.setEnabled(True)
        for node in nodes:
            name = node.get('name', '未知节点')
            latency = node.get('latency', 0)
            if latency and latency < 99999:
                latency_text = f" [{latency}ms]"
            else:
                latency_text = ""
            self.node_combo.addItem(f"{name}{latency_text}")
        if 0 <= selected_index < len(nodes):
            self.node_combo.setCurrentIndex(selected_index)
        self.node_combo.blockSignals(False)

    @staticmethod
    def _mode_btn_style(state, index, last_index):
        """生成模式按钮样式，首尾按钮有外侧圆角"""
        r = 8
        left = f"border-top-left-radius: {r}px; border-bottom-left-radius: {r}px;" if index == 0 else ""
        right = f"border-top-right-radius: {r}px; border-bottom-right-radius: {r}px;" if index == last_index else ""
        margin_left = "" if index == 0 else "margin-left: -1px;"
        if state == "selected":
            return f"""
                QPushButton {{
                    font-size: 12px;
                    border: 1px solid #90caf9;
                    background: #bbdefb;
                    color: #1565c0;
                    padding: 4px 8px;
                    font-weight: bold;
                    {left}{right}{margin_left}
                }}
            """
        return f"""
            QPushButton {{
                font-size: 12px;
                border: 1px solid #e0e0e0;
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fafafa, stop:1 #f5f5f5);
                color: #555;
                padding: 4px 8px;
                {left}{right}{margin_left}
            }}
            QPushButton:hover {{ background: #f0f7ff; border-color: #90caf9; }}
        """

    def _update_mode_buttons(self):
        current_mode = self.plugin.get_mode()
        mode_map = {"direct": 0, "proxy": 1, "global": 2}
        current_idx = mode_map.get(current_mode, 1)
        last_idx = len(self._mode_buttons) - 1
        for i, btn in enumerate(self._mode_buttons):
            state = "selected" if i == current_idx else "normal"
            btn.setStyleSheet(self._mode_btn_style(state, i, last_idx))

    def _update_system_proxy_btn(self):
        if self.plugin.is_system_proxy_enabled():
            self.system_proxy_btn.setText("系统代理: 开")
            self.system_proxy_btn.setStyleSheet("""
                QPushButton {
                    background: #2196F3;
                    color: white;
                    border: none;
                    border-radius: 8px;
                    font-size: 11px;
                }
                QPushButton:hover { background: #1976D2; }
            """)
        else:
            self.system_proxy_btn.setText("系统代理: 关")
            self.system_proxy_btn.setStyleSheet("""
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #fafafa, stop:1 #f5f5f5);
                    color: #666;
                    border: 1px solid #e0e0e0;
                    border-radius: 8px;
                    font-size: 11px;
                }
                QPushButton:hover { background: #f0f7ff; border-color: #90caf9; }
            """)

    def _update_rule_combo(self):
        """更新规则源下拉框"""
        rule_sources = self.plugin.get_rule_sources()
        active_index = self.plugin.get_active_rule_source_index()
        self.rule_combo.blockSignals(True)
        self.rule_combo.clear()
        if not rule_sources:
            self.rule_combo.addItem("暂无规则源")
            self.rule_combo.setEnabled(False)
        else:
            self.rule_combo.setEnabled(True)
            for i, rule_source in enumerate(rule_sources):
                name = rule_source.get("name", f"规则源 {i + 1}")
                rule_type = rule_source.get("type", "builtin")
                rule_count = len(rule_source.get("rules", []))
                self.rule_combo.addItem(f"{name} ({rule_type}, {rule_count} 条规则)")
            if 0 <= active_index < len(rule_sources):
                self.rule_combo.setCurrentIndex(active_index)
        self.rule_combo.blockSignals(False)

    def _on_rule_changed(self, index):
        """规则源下拉框选择变化"""
        if self.rule_combo.isEnabled():
            self.plugin.set_active_rule_source(index)

    def _on_node_changed(self, index):
        if self.node_combo.isEnabled():
            self.plugin.select_node(index)

    def _on_mode_btn_clicked(self, mode, index):
        self.plugin.set_mode(mode)
        self._update_mode_buttons()

    def _toggle_proxy(self):
        if self.plugin.is_running():
            self.plugin.stop_proxy()
        else:
            self.plugin.start_proxy()
        self.update_status()

    def _open_settings(self):
        self.plugin.open_settings_dialog()

    def _close_plugin(self):
        """关闭插件：停止代理、禁用系统代理、关闭悬浮窗"""
        self.plugin.stop_proxy()
        self.plugin._disable_system_proxy()
        self.close()

    def _toggle_system_proxy(self):
        self.plugin.toggle_system_proxy()
        self.update_status()

    def _refresh_subscription(self):
        """刷新订阅"""
        self.refresh_sub_btn.setEnabled(False)
        self.refresh_sub_btn.setText("刷新中...")
        
        import threading
        
        def do_refresh():
            try:
                self.plugin.update_subscription()
            except Exception as e:
                print(f"刷新订阅失败: {e}")
            self.refresh_done.emit()
        
        thread = threading.Thread(target=do_refresh, daemon=True)
        thread.start()

    def _on_refresh_done(self):
        """刷新完成"""
        self.refresh_sub_btn.setEnabled(True)
        self.refresh_sub_btn.setText("刷新订阅")
        self.update_status()

    def _run_speedtest(self):
        """运行测速"""
        self.speedtest_btn.setEnabled(False)
        self.speedtest_btn.setText("测速中...")
        
        import threading
        
        def do_speedtest():
            try:
                self.plugin.speedtest_nodes()
            except Exception as e:
                print(f"测速失败: {e}")
            self.speedtest_done.emit()
        
        thread = threading.Thread(target=do_speedtest, daemon=True)
        thread.start()

    def _on_speedtest_done(self):
        """测速完成"""
        self.speedtest_btn.setEnabled(True)
        self.speedtest_btn.setText("测速")
        self.update_status()