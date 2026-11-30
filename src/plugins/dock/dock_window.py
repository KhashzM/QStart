"""
Dock 栏悬浮窗口 - 类似 macOS Dock 的悬浮式应用启动栏
"""

import os
import sys
from typing import Dict, List, Optional

from PyQt5.QtCore import (
    Qt, QTimer, QPropertyAnimation, QEasingCurve, QPoint, QSize, 
    QParallelAnimationGroup, pyqtSignal, QMimeData, QRect
)
from PyQt5.QtGui import (
    QIcon, QPixmap, QPainter, QColor, QPen, QBrush, QLinearGradient,
    QDrag, QCursor, QFont, QPainterPath
)
from PyQt5.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QMenu,
    QAction, QApplication, QGraphicsDropShadowEffect, QToolTip,
    QFileDialog, QMessageBox
)


class DockIcon(QWidget):
    """Dock 图标控件"""
    
    clicked = pyqtSignal(str, str)  # 点击信号，传递应用路径和类型
    right_clicked = pyqtSignal(str, QPoint)  # 右键点击信号
    
    def __init__(self, app_info: Dict, icon_size: int = 48, parent=None):
        super().__init__(parent)
        self.app_info = app_info
        self.icon_size = icon_size
        self.is_running = False
        self.is_hovered = False
        self._scale = 1.0
        self._bounce_offset = 0
        self._setup_ui()
        
    def _setup_ui(self):
        """设置UI"""
        self.setFixedSize(self.icon_size + 16, self.icon_size + 30)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setAcceptDrops(True)
        
        # 加载图标
        self._load_icon()
        
    def _load_icon(self):
        """加载应用图标"""
        app_path = self.app_info.get('path', '')
        icon_path = self.app_info.get('icon', '')
        
        if icon_path and os.path.exists(icon_path):
            self.icon = QIcon(icon_path)
        elif app_path and os.path.exists(app_path):
            # 使用QFileIconProvider提取图标
            from PyQt5.QtWidgets import QFileIconProvider
            from PyQt5.QtCore import QFileInfo
            provider = QFileIconProvider()
            file_info = QFileInfo(app_path)
            self.icon = provider.icon(file_info)
            # 如果提取失败，使用应用程序图标
            if self.icon.isNull():
                self.icon = QIcon(app_path)
        else:
            # 默认图标
            self.icon = QApplication.style().standardIcon(QApplication.style().SP_FileIcon)
    
    def paintEvent(self, event):
        """绘制图标"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # 计算绘制区域
        icon_rect = self.rect().adjusted(8, 4, -8, -20)
        
        # 应用缩放
        if self._scale != 1.0:
            center = icon_rect.center()
            scaled_size = icon_rect.size() * self._scale
            icon_rect = QRect(
                center.x() - scaled_size.width() / 2,
                center.y() - scaled_size.height() / 2 + self._bounce_offset,
                scaled_size.width(),
                scaled_size.height()
            )
        
        # 绘制图标
        pixmap = self.icon.pixmap(int(icon_rect.width()), int(icon_rect.height()))
        painter.drawPixmap(icon_rect, pixmap)
        
        # 绘制运行指示器
        if self.is_running:
            indicator_rect = QRect(
                self.width() / 2 - 3,
                self.height() - 10,
                6, 6
            )
            painter.setBrush(QBrush(QColor("#4CAF50")))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(indicator_rect)
        
        # 绘制悬停效果
        if self.is_hovered:
            painter.setBrush(QBrush(QColor(255, 255, 255, 30)))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(icon_rect.adjusted(-4, -4, 4, 4), 8, 8)
        
        painter.end()
    
    def enterEvent(self, event):
        """鼠标进入事件"""
        self.is_hovered = True
        self.update()
        
    def leaveEvent(self, event):
        """鼠标离开事件"""
        self.is_hovered = False
        self.update()
        
    def mousePressEvent(self, event):
        """鼠标点击事件"""
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.app_info.get('path', ''), self.app_info.get('type', 'app'))
        elif event.button() == Qt.RightButton:
            self.right_clicked.emit(self.app_info.get('path', ''), event.globalPos())
    
    def set_running(self, running: bool):
        """设置运行状态"""
        self.is_running = running
        self.update()
    
    def set_scale(self, scale: float):
        """设置缩放比例"""
        self._scale = scale
        self.update()
    
    def bounce(self):
        """弹跳动画"""
        self._bounce_animation = QPropertyAnimation(self, b"bounce_offset")
        self._bounce_animation.setDuration(500)
        self._bounce_animation.setKeyValueAt(0, 0)
        self._bounce_animation.setKeyValueAt(0.2, -15)
        self._bounce_animation.setKeyValueAt(0.4, 0)
        self._bounce_animation.setKeyValueAt(0.6, -8)
        self._bounce_animation.setKeyValueAt(0.8, 0)
        self._bounce_animation.setKeyValueAt(1.0, 0)
        self._bounce_animation.start()
    
    def get_bounce_offset(self):
        """获取弹跳偏移"""
        return self._bounce_offset
    
    def set_bounce_offset(self, offset):
        """设置弹跳偏移"""
        self._bounce_offset = offset
        self.update()
    
    bounce_offset = property(get_bounce_offset, set_bounce_offset)


class DockWindow(QWidget):
    """Dock 栏悬浮窗口"""
    
    app_launched = pyqtSignal(str, str)  # 应用启动信号，传递路径和类型
    app_pinned = pyqtSignal(dict)   # 应用固定信号
    app_unpinned = pyqtSignal(str)  # 应用取消固定信号
    
    def __init__(self, plugin, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.position = "bottom"
        self.icon_size = 48
        self.auto_hide = False
        self.animation_enabled = True
        self.pinned_apps = []
        self.running_apps = []
        self.dock_icons = []
        self._is_collapsed = False  # 是否处于收缩状态
        self._full_height = 0  # 完整高度
        self._hide_delay = 500  # 隐藏延迟时间（毫秒）
        self._opacity = 200  # 背景透明度
        self._radius = 16  # 圆角大小
        
        # 隐藏定时器
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._collapse_dock)
        
        self._setup_window()
        self._setup_ui()
        self._setup_animations()
        
    def _setup_window(self):
        """设置窗口属性"""
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        
        # 添加阴影效果
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0, 0, 0, 80))
        shadow.setOffset(0, 4)
        self.setGraphicsEffect(shadow)
    
    def paintEvent(self, event):
        """绘制窗口"""
        super().paintEvent(event)
        
        # 绘制收缩状态的小条
        if self._is_collapsed:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)
            
            # 绘制小条
            rect = self.rect()
            painter.setBrush(QBrush(QColor(100, 100, 100, 150)))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(rect, 4, 4)
            
            painter.end()
    
    def _setup_ui(self):
        """设置UI布局"""
        self.main_layout = QHBoxLayout(self)
        self.main_layout.setContentsMargins(10, 10, 10, 10)
        self.main_layout.setSpacing(4)
        
        # 创建容器
        self.container = QWidget()
        self._update_container_style()
        self.main_layout.addWidget(self.container)
        
        # 根据位置选择布局方向
        if self.position in ["left", "right"]:
            self.icon_layout = QVBoxLayout(self.container)
            self.icon_layout.setContentsMargins(4, 8, 12, 8)
        else:
            self.icon_layout = QHBoxLayout(self.container)
            self.icon_layout.setContentsMargins(8, 4, 8, 12)
        self.icon_layout.setSpacing(4)
    
    def _update_container_style(self):
        """更新容器样式"""
        self.container.setStyleSheet(f"""
            QWidget {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(255, 255, 255, {self._opacity}),
                    stop:1 rgba(240, 240, 240, {self._opacity}));
                border-radius: {self._radius}px;
                border: 1px solid rgba(255, 255, 255, 100);
            }}
        """)
    
    def _setup_animations(self):
        """设置动画"""
        self._show_animation = None
        self._hide_animation = None
    
    def update_apps(self, pinned_apps: List[Dict], running_apps: List[Dict]):
        """更新应用列表"""
        self.pinned_apps = pinned_apps
        self.running_apps = running_apps
        self._rebuild_icons()
    
    def update_running_apps(self, running_apps: List[Dict]):
        """更新运行中的应用"""
        self.running_apps = running_apps
        self._update_running_indicators()
    
    def update_settings(self, position: str = None, icon_size: int = None,
                       auto_hide: bool = None, animation_enabled: bool = None,
                       hide_delay: int = None, opacity: int = None, radius: int = None):
        """更新设置"""
        old_position = self.position
        if position is not None:
            self.position = position
        if icon_size is not None:
            print(f"[Dock] 更新图标大小: {icon_size}")
            self.icon_size = icon_size
        if auto_hide is not None:
            self.auto_hide = auto_hide
        if animation_enabled is not None:
            self.animation_enabled = animation_enabled
        if hide_delay is not None:
            self._hide_delay = hide_delay
        if opacity is not None:
            self._opacity = opacity
        if radius is not None:
            self._radius = radius
        
        # 如果位置改变，需要重建布局
        if old_position != self.position and position is not None:
            self._rebuild_layout()
        
        # 更新容器样式
        self._update_container_style()
        self._update_position()
        self._rebuild_icons()
    
    def _rebuild_layout(self):
        """重建布局（位置改变时）"""
        # 清除旧布局
        if self.icon_layout:
            while self.icon_layout.count():
                item = self.icon_layout.takeAt(0)
                if item.widget():
                    item.widget().setParent(None)
            QWidget().setLayout(self.icon_layout)
        
        # 创建新布局
        if self.position in ["left", "right"]:
            self.icon_layout = QVBoxLayout(self.container)
            self.icon_layout.setContentsMargins(4, 8, 12, 8)
        else:
            self.icon_layout = QHBoxLayout(self.container)
            self.icon_layout.setContentsMargins(8, 4, 8, 12)
        self.icon_layout.setSpacing(4)
    
    def _rebuild_icons(self):
        """重建图标列表"""
        # 清除现有图标
        for icon_widget in self.dock_icons:
            icon_widget.setParent(None)
            icon_widget.deleteLater()
        self.dock_icons.clear()
        
        # 创建新图标
        for app_info in self.pinned_apps:
            icon_widget = DockIcon(app_info, self.icon_size, self.container)
            icon_widget.clicked.connect(self._on_icon_clicked)
            icon_widget.right_clicked.connect(self._on_icon_right_clicked)
            self.icon_layout.addWidget(icon_widget)
            self.dock_icons.append(icon_widget)
        
        # 更新运行状态
        self._update_running_indicators()
        
        # 调整窗口大小
        self._adjust_size()
    
    def _update_running_indicators(self):
        """更新运行状态指示器"""
        running_paths = {app.get('path', '') for app in self.running_apps}
        
        for icon_widget in self.dock_icons:
            app_path = icon_widget.app_info.get('path', '')
            is_running = app_path in running_paths
            icon_widget.set_running(is_running)
    
    def _adjust_size(self):
        """调整窗口大小"""
        icon_count = len(self.dock_icons)
        if icon_count == 0:
            return
        
        print(f"[Dock] _adjust_size: icon_size={self.icon_size}, icon_count={icon_count}")
        
        if self.position == "bottom" or self.position == "top":
            width = icon_count * (self.icon_size + 20) + 20
            height = self.icon_size + 40
        else:
            width = self.icon_size + 40
            height = icon_count * (self.icon_size + 30) + 20
        
        print(f"[Dock] 新尺寸: {width}x{height}")
        self.setFixedSize(width, height)
        self._update_position()
    
    def _update_position(self):
        """更新窗口位置"""
        screen = QApplication.primaryScreen().geometry()
        
        if self.position == "bottom":
            x = (screen.width() - self.width()) / 2
            y = screen.height() - self.height() - 45
        elif self.position == "top":
            x = (screen.width() - self.width()) / 2
            y = 10
        elif self.position == "left":
            x = 0
            y = (screen.height() - self.height()) / 2
        elif self.position == "right":
            x = screen.width() - self.width()
            y = (screen.height() - self.height()) / 2
        else:
            return
        
        self.move(int(x), int(y))
    
    def _on_icon_clicked(self, app_path: str, item_type: str = "app"):
        """图标点击事件"""
        if app_path:
            self.app_launched.emit(app_path, item_type)
            
            # 弹跳动画
            if self.animation_enabled:
                for icon in self.dock_icons:
                    if icon.app_info.get('path') == app_path:
                        icon.bounce()
                        break
    
    def _on_icon_right_clicked(self, app_path: str, global_pos: QPoint):
        """图标右键点击事件"""
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background: white;
                border: 1px solid #ddd;
                border-radius: 8px;
                padding: 5px;
            }
            QMenu::item {
                padding: 8px 20px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background: #e8f5e9;
                color: #2e7d32;
            }
        """)
        
        # 打开应用
        open_action = QAction("打开应用", self)
        open_action.triggered.connect(lambda: self.app_launched.emit(app_path))
        menu.addAction(open_action)
        
        menu.addSeparator()
        
        # 取消固定
        unpin_action = QAction("从 Dock 移除", self)
        unpin_action.triggered.connect(lambda: self.app_unpinned.emit(app_path))
        menu.addAction(unpin_action)
        
        menu.exec_(global_pos)
    
    def showEvent(self, event):
        """窗口显示事件"""
        super().showEvent(event)
        self._update_position()
    
    def enterEvent(self, event):
        """鼠标进入事件"""
        if self.auto_hide:
            # 取消隐藏定时器
            self._hide_timer.stop()
            if self._is_collapsed:
                self._expand_dock()
    
    def leaveEvent(self, event):
        """鼠标离开事件"""
        if self.auto_hide and not self._is_collapsed:
            # 启动隐藏定时器
            self._hide_timer.start(self._hide_delay)
    
    def _collapse_dock(self):
        """收缩dock栏"""
        if self._is_collapsed:
            return
        
        self._is_collapsed = True
        self._full_height = self.height()
        
        # 隐藏所有图标
        for icon_widget in self.dock_icons:
            icon_widget.hide()
        
        # 隐藏容器
        self.container.hide()
        
        # 设置收缩后的大小
        collapsed_height = 8
        if self.position in ["bottom", "top"]:
            self.setFixedHeight(collapsed_height)
        else:
            self.setFixedWidth(collapsed_height)
        
        self._update_position()
    
    def _expand_dock(self):
        """展开dock栏"""
        if not self._is_collapsed:
            return
        
        self._is_collapsed = False
        
        # 显示容器
        self.container.show()
        
        # 显示所有图标
        for icon_widget in self.dock_icons:
            icon_widget.show()
        
        # 重新调整大小
        self._adjust_size()
    
    def dragEnterEvent(self, event):
        """拖拽进入事件"""
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
    
    def dropEvent(self, event):
        """拖拽放下事件"""
        urls = event.mimeData().urls()
        for url in urls:
            file_path = url.toLocalFile()
            if file_path and os.path.exists(file_path):
                # 获取文件信息
                file_name = os.path.basename(file_path)
                app_info = {
                    "name": file_name,
                    "path": file_path,
                    "icon": ""
                }
                self.app_pinned.emit(app_info)
        
        event.acceptProposedAction()
