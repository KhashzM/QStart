"""
Dock 栏插件 - 类似 macOS Dock 的悬浮式应用启动栏

功能特性：
1. 悬浮式 Dock 栏，可拖拽到屏幕任意边缘
2. 应用固定和快速启动
3. 运行状态显示（指示器）
4. 动画效果（放大、弹跳）
5. 右键菜单操作
6. 拖拽添加应用
"""

import json
import os
import sys
import subprocess
import threading
from typing import Any, Dict, List, Optional

from PyQt5.QtCore import Qt, QTimer, QSettings
from PyQt5.QtWidgets import QApplication

from plugin_base import PluginBase


class DockPlugin(PluginBase):
    """Dock 栏插件"""

    def __init__(self):
        super().__init__()
        self._dock_window = None
        self._pinned_apps = []  # [{"name": "", "path": "", "icon": ""}]
        self._dock_position = "bottom"  # bottom, left, right
        self._icon_size = 48
        self._auto_hide = False
        self._animation_enabled = True
        self._running_apps = []  # 当前运行的应用列表
        self._process_monitor_timer = None

    @property
    def name(self) -> str:
        return "Dock 栏"

    @property
    def description(self) -> str:
        return "类似 macOS Dock 的悬浮式应用启动栏"

    @property
    def version(self) -> str:
        return "1.0.0"

    @property
    def author(self) -> str:
        return "QStart"

    @property
    def keywords(self) -> list:
        return ["dock", "启动栏", "应用", "快速启动", "任务栏"]

    @property
    def trigger_mode(self) -> str:
        return "action"

    def get_settings_schema(self) -> list:
        return [
            {
                "key": "_section_dock",
                "label": "Dock 栏设置",
                "type": "_section_header",
            },
            {
                "key": "dock_position",
                "label": "Dock 位置",
                "type": "select",
                "options": [
                    {"value": "bottom", "label": "屏幕底部"},
                    {"value": "left", "label": "屏幕左侧"},
                    {"value": "right", "label": "屏幕右侧"},
                ],
                "default": "bottom",
                "description": "Dock 栏显示位置",
            },
            {
                "key": "dock_size",
                "label": "Dock 栏大小",
                "type": "number",
                "default": 60,
                "min": 40,
                "max": 100,
                "description": "Dock 栏整体大小（40-100）",
            },
            {
                "key": "auto_hide",
                "label": "自动隐藏",
                "type": "checkbox",
                "default": False,
                "check_label": "鼠标离开时自动隐藏 Dock 栏",
            },
            {
                "key": "hide_delay",
                "label": "隐藏延迟",
                "type": "number",
                "default": 500,
                "min": 100,
                "max": 3000,
                "description": "鼠标离开后延迟多少毫秒隐藏（100-3000）",
            },
            {
                "key": "dock_opacity",
                "label": "透明度",
                "type": "number",
                "default": 200,
                "min": 50,
                "max": 255,
                "description": "Dock 栏背景透明度（50-255，越小越透明）",
            },
            {
                "key": "dock_radius",
                "label": "圆角大小",
                "type": "number",
                "default": 16,
                "min": 0,
                "max": 30,
                "description": "Dock 栏圆角大小（0-30像素）",
            },
            {
                "key": "animation_enabled",
                "label": "动画效果",
                "type": "checkbox",
                "default": True,
                "check_label": "启用图标放大和弹跳动画",
            },
            {
                "key": "_section_apps",
                "label": "应用管理",
                "type": "_section_header",
            },
            {
                "key": "open_dock_manager",
                "label": "管理固定应用",
                "type": "button",
                "text": "打开管理器",
                "description": "添加、删除和排序固定的应用程序",
            },
        ]

    def on_load(self):
        """插件加载时调用"""
        print(f"[{self.name}] 插件加载")
        self._load_settings()
        self._load_pinned_apps()
        # 加载完成后自动显示dock栏
        self._show_dock()

    def on_unload(self):
        """插件卸载时调用"""
        print(f"[{self.name}] 插件卸载")
        self._hide_dock()
        self._stop_process_monitor()

    def on_enable(self):
        """插件启用时调用"""
        print(f"[{self.name}] 插件启用")
        self._show_dock()
        self._start_process_monitor()

    def on_disable(self):
        """插件禁用时调用"""
        print(f"[{self.name}] 插件禁用")
        self._hide_dock()
        self._stop_process_monitor()

    def on_settings_changed(self):
        """设置更改后调用"""
        self._load_settings()
        print(f"[{self.name}] 设置更新: dock_size={self._dock_size}, opacity={self._dock_opacity}, radius={self._dock_radius}")
        if self._dock_window:
            self._dock_window.update_settings(
                position=self._dock_position,
                icon_size=self._icon_size,
                auto_hide=self._auto_hide,
                animation_enabled=self._animation_enabled,
                hide_delay=self._hide_delay,
                opacity=self._dock_opacity,
                radius=self._dock_radius,
            )

    def _load_settings(self):
        """加载设置"""
        settings = self.get_settings()
        self._dock_position = settings.get("dock_position", "bottom")
        self._dock_size = int(settings.get("dock_size", 60))
        # 图标大小按dock栏大小的比例计算（图标大小 = dock栏大小 *0.7）
        self._icon_size = int(self._dock_size *0.7)
        self._auto_hide = settings.get("auto_hide", False)
        self._animation_enabled = settings.get("animation_enabled", True)
        self._hide_delay = int(settings.get("hide_delay", 500))
        self._dock_opacity = int(settings.get("dock_opacity", 200))
        self._dock_radius = int(settings.get("dock_radius", 16))

    def _load_pinned_apps(self):
        """加载固定的应用列表"""
        try:
            data_path = os.path.join(os.path.dirname(__file__), "pinned_apps.json")
            if os.path.exists(data_path):
                with open(data_path, "r", encoding="utf-8") as f:
                    self._pinned_apps = json.load(f)
                print(f"[{self.name}] 加载了 {len(self._pinned_apps)} 个固定应用")
        except Exception as e:
            print(f"[{self.name}] 加载固定应用失败: {e}")
            self._pinned_apps = []

    def _save_pinned_apps(self):
        """保存固定的应用列表"""
        try:
            data_path = os.path.join(os.path.dirname(__file__), "pinned_apps.json")
            with open(data_path, "w", encoding="utf-8") as f:
                json.dump(self._pinned_apps, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[{self.name}] 保存固定应用失败: {e}")

    def _show_dock(self):
        """显示 Dock 栏"""
        print(f"[{self.name}] _show_dock 被调用")
        try:
            if self._dock_window is None:
                print(f"[{self.name}] 创建 DockWindow")
                # 使用相对导入
                from .dock_window import DockWindow
                self._dock_window = DockWindow(self)
                self._dock_window.app_launched.connect(self._on_app_launched)
                self._dock_window.app_pinned.connect(self._on_app_pinned)
                self._dock_window.app_unpinned.connect(self._on_app_unpinned)
                print(f"[{self.name}] DockWindow 创建成功")

            print(f"[{self.name}] 更新 dock 应用列表，固定应用数: {len(self._pinned_apps)}")
            self._dock_window.update_apps(self._pinned_apps, self._running_apps)
            self._dock_window.update_settings(
                position=self._dock_position,
                icon_size=self._icon_size,
                auto_hide=self._auto_hide,
                animation_enabled=self._animation_enabled,
                hide_delay=self._hide_delay,
                opacity=self._dock_opacity,
                radius=self._dock_radius,
            )
            print(f"[{self.name}] 显示 dock 窗口")
            self._dock_window.show()
            print(f"[{self.name}] dock 窗口已显示")
        except Exception as e:
            print(f"[{self.name}] 显示 dock 失败: {e}")
            import traceback
            traceback.print_exc()

    def _hide_dock(self):
        """隐藏 Dock 栏"""
        if self._dock_window:
            self._dock_window.hide()

    def _start_process_monitor(self):
        """启动进程监控"""
        if self._process_monitor_timer is None:
            self._process_monitor_timer = QTimer()
            self._process_monitor_timer.timeout.connect(self._update_running_apps)
            self._process_monitor_timer.start(2000)  # 每2秒更新一次
        self._update_running_apps()

    def _stop_process_monitor(self):
        """停止进程监控"""
        if self._process_monitor_timer:
            self._process_monitor_timer.stop()
            self._process_monitor_timer = None

    def _update_running_apps(self):
        """更新运行中的应用列表"""
        try:
            import psutil
            running = []
            for proc in psutil.process_iter(['pid', 'name', 'exe']):
                try:
                    info = proc.info
                    if info['exe']:
                        running.append({
                            'pid': info['pid'],
                            'name': info['name'],
                            'path': info['exe'],
                        })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass

            self._running_apps = running
            if self._dock_window:
                self._dock_window.update_running_apps(running)
        except ImportError:
            # psutil 不可用时，使用 Windows API
            self._update_running_apps_win32()

    def _update_running_apps_win32(self):
        """使用 Windows API 更新运行中的应用列表"""
        try:
            import ctypes
            from ctypes import wintypes

            # 获取前台窗口
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            if hwnd:
                length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buffer = ctypes.create_unicode_buffer(length + 1)
                    ctypes.windll.user32.GetWindowTextW(hwnd, buffer, length + 1)
                    # 简化处理：只记录前台窗口
                    pass
        except Exception:
            pass

    def on_open_dock_manager(self):
        """打开dock管理对话框"""
        from .dock_manager_dialog import DockManagerDialog
        dialog = DockManagerDialog(self)
        dialog.exec_()
    
    def _on_app_launched(self, app_path: str, item_type: str = "app"):
        """应用或插件启动回调"""
        print(f"[{self.name}] 启动: {app_path},类型: {item_type}")
        try:
            if item_type == "plugin":
                # 启动插件功能
                self._launch_plugin(app_path)
            elif os.path.exists(app_path):
                subprocess.Popen([app_path], shell=True)
        except Exception as e:
            print(f"[{self.name}] 启动失败: {e}")
    
    def _launch_plugin(self, plugin_keyword: str):
        """启动插件功能"""
        try:
            # 通过搜索关键词触发插件
            if hasattr(self, '_plugin_manager') and self._plugin_manager:
                results = self._plugin_manager.search(plugin_keyword)
                if results:
                    # 执行第一个结果的action
                    result = results[0]
                    if 'action' in result and callable(result['action']):
                        result['action']()
                        print(f"[{self.name}] 已启动插件: {plugin_keyword}")
                    elif 'execute' in result and callable(result['execute']):
                        result['execute']()
                        print(f"[{self.name}] 已启动插件: {plugin_keyword}")
        except Exception as e:
            print(f"[{self.name}] 启动插件失败: {e}")

    def _on_app_pinned(self, app_info: Dict):
        """应用固定回调"""
        # 检查是否已存在
        for app in self._pinned_apps:
            if app.get('path') == app_info.get('path'):
                return
        self._pinned_apps.append(app_info)
        self._save_pinned_apps()
        if self._dock_window:
            self._dock_window.update_apps(self._pinned_apps, self._running_apps)

    def _on_app_unpinned(self, app_path: str):
        """应用取消固定回调"""
        self._pinned_apps = [a for a in self._pinned_apps if a.get('path') != app_path]
        self._save_pinned_apps()
        if self._dock_window:
            self._dock_window.update_apps(self._pinned_apps, self._running_apps)

    def add_pinned_app(self, name: str, path: str, icon: str = "", item_type: str = "app"):
        """添加固定应用或插件"""
        app_info = {"name": name, "path": path, "icon": icon, "type": item_type}
        self._on_app_pinned(app_info)

    def remove_pinned_app(self, path: str):
        """移除固定应用"""
        self._on_app_unpinned(path)

    def get_pinned_apps(self) -> List[Dict]:
        """获取固定应用列表"""
        return self._pinned_apps.copy()

    def search(self, query: str) -> List[Dict[str, Any]]:
        """搜索方法"""
        results = []
        query_lower = query.lower()
        if "dock" in query_lower or "启动栏" in query_lower or "任务栏" in query_lower:
            results.append({
                "type": "action",
                "name": "显示/隐藏 Dock 栏",
                "description": "切换 Dock 栏的显示状态",
                "icon": "🪟",
                "action": self._toggle_dock_action,
            })
            results.append({
                "type": "action",
                "name": "Dock 栏设置",
                "description": "打开 Dock 栏设置",
                "icon": "⚙️",
                "action": self._open_settings_action,
            })
        return results
    
    def _toggle_dock_action(self):
        """切换dock显示/隐藏"""
        if self._dock_window and self._dock_window.isVisible():
            self._hide_dock()
        else:
            self._show_dock()
    
    def _open_settings_action(self):
        """打开设置"""
        pass

    def handle(self, query: str, context: Optional[Dict] = None) -> Dict[str, Any]:
        """处理用户输入"""
        if context and context.get("action") == "toggle_dock":
            if self._dock_window and self._dock_window.isVisible():
                self._hide_dock()
                return {"type": "display", "message": "Dock 栏已隐藏"}
            else:
                self._show_dock()
                return {"type": "display", "message": "Dock 栏已显示"}
        elif context and context.get("action") == "open_settings":
            return {"type": "display", "message": "请在设置中配置 Dock 栏"}
        return {"type": "display", "message": "Dock 栏插件已加载"}
