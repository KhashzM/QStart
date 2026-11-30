import json
import os
import time
from typing import Any, Dict, List, Optional

from plugin_base import PluginBase


class TodoPlugin(PluginBase):
    def __init__(self):
        super().__init__()
        self._todos: List[Dict[str, Any]] = []
        self._todo_dialog = None

    @property
    def name(self) -> str:
        return "待办事项"

    @property
    def description(self) -> str:
        return "待办事项管理插件，支持待办列表的创建、编辑、完成和删除"

    @property
    def version(self) -> str:
        return "1.0.0"

    @property
    def author(self) -> str:
        return "QStart"

    @property
    def keywords(self) -> List[str]:
        return ["todo", "待办", "任务"]

    @property
    def trigger_mode(self) -> str:
        return "action"

    def preview(self, query: str) -> str:
        q = query.strip().lower()
        todo_count = len(self._todos)
        todo_done = sum(1 for t in self._todos if t.get("done", False))

        if q == "":
            return f"待办({todo_count}项, 完成{todo_done}项)"

        parts = q.split(None, 1)
        if len(parts) > 0:
            sub_cmd = parts[0]
            args = parts[1] if len(parts) > 1 else ""

            if sub_cmd in ("add", "new", "创建"):
                if args:
                    return f"添加待办: {args[:30]}..."
                return "添加待办事项"
            if sub_cmd in ("list", "show", "显示", "open", "打开"):
                return f"打开待办管理（共 {todo_count} 项）"
            if sub_cmd in ("clear", "清空"):
                return f"清空所有待办（共 {todo_count} 项）"

        return f"待办命令: {q}"

    def on_load(self) -> None:
        self._load_data()

    def on_unload(self) -> None:
        self._save_data()

    def on_enable(self) -> None:
        pass

    def on_disable(self) -> None:
        self._save_data()
        if self._todo_dialog and self._todo_dialog.isVisible():
            self._todo_dialog.close()

    def _load_data(self):
        try:
            path = self._get_storage_path()
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._todos = data.get("todos", [])
                    print(f"[{self.name}] 已加载 {len(self._todos)} 个待办")
            else:
                print(f"[{self.name}] 数据文件不存在，将创建新文件")
                self._todos = []
        except Exception as e:
            print(f"[{self.name}] 加载数据失败: {e}")
            self._todos = []

    def _save_data(self):
        try:
            path = self._get_storage_path()
            data = {
                "todos": self._todos,
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"[{self.name}] 已保存 {len(self._todos)} 个待办")
        except Exception as e:
            print(f"[{self.name}] 保存数据失败: {e}")

    def _get_storage_path(self) -> str:
        data_dir = os.path.join(os.path.dirname(__file__), "..", "..", "data")
        os.makedirs(data_dir, exist_ok=True)
        return os.path.join(data_dir, "todo.json")

    def _open_todo_dialog(self):
        try:
            from PyQt5.QtWidgets import QApplication
            if QApplication.instance() is None:
                print(f"[{self.name}] 无法打开对话框：QApplication 未创建")
                return

            from plugins.todo.todo_dialog import TodoDialog

            if self._todo_dialog is None or not self._todo_dialog.isVisible():
                self._todo_dialog = TodoDialog(self._todos)
                self._todo_dialog.set_save_callback(self._on_todo_save)

            self._todo_dialog.show()
            self._todo_dialog.raise_()
            self._todo_dialog.activateWindow()
            self._todo_dialog.input_field.setFocus()

        except Exception as e:
            print(f"[{self.name}] 打开待办对话框失败: {e}")

    def _on_todo_save(self, todos):
        self._todos = todos
        self._save_data()

    def search(self, query: str) -> List[Dict[str, Any]]:
        q = query.strip().lower()
        if not q or len(q) < 2:
            return []

        results = []

        for todo in self._todos:
            text = todo.get("text", "")
            if q in text.lower():
                status = "✓" if todo.get("done", False) else "○"
                results.append({
                    "name": f"{status} {text}",
                    "path": f"todo:{todo.get('id', '')}",
                    "description": f"待办{'(已完成)' if todo.get('done') else ''}",
                    "icon": "📋",
                    "action": lambda: self._open_todo_dialog(),
                })

        return results[:8]

    def handle(self, query: str, context: Optional[Dict] = None) -> Dict[str, Any]:
        q = query.strip().lower()

        if q == "":
            return self._build_summary()

        parts = q.split(None, 1)
        if len(parts) == 0:
            return self._build_summary()

        sub_cmd = parts[0]
        args = parts[1] if len(parts) > 1 else ""

        if sub_cmd in ("add", "new", "创建"):
            todo_text = args.strip()
            if todo_text:
                new_todo = {
                    "id": str(int(time.time() * 1000)),
                    "text": todo_text,
                    "done": False,
                }
                self._todos.append(new_todo)
                self._save_data()
                return {
                    "type": "display",
                    "message": f"✅ 已添加待办: {todo_text}",
                    "data": None,
                }
            else:
                return {
                    "type": "display",
                    "message": "⚠️ 请输入待办内容，如: todo add 买牛奶",
                    "data": None,
                }

        if sub_cmd in ("list", "show", "显示", "open", "打开"):
            self._open_todo_dialog()
            todo_done = sum(1 for t in self._todos if t.get("done", False))
            return {
                "type": "display",
                "message": f"📋 已打开待办管理（共 {len(self._todos)} 项，完成 {todo_done} 项）",
                "data": None,
                "hide_window": True,
            }

        if sub_cmd in ("clear", "清空"):
            count = len(self._todos)
            self._todos = []
            self._save_data()
            return {
                "type": "display",
                "message": f"📋 已清空 {count} 个待办",
                "data": None,
            }

        return {
            "type": "display",
            "message": f"📋 未知命令: {q}，可用命令: add/list/clear",
            "data": None,
        }

    def _build_summary(self) -> Dict[str, Any]:
        todo_count = len(self._todos)
        todo_done = sum(1 for t in self._todos if t.get("done", False))

        items = []

        if self._todos:
            for todo in self._todos[:10]:
                status = "✓" if todo.get("done", False) else "○"
                items.append({
                    "name": f"{status} {todo.get('text', '')}",
                    "path": f"todo:{todo.get('id', '')}",
                    "description": "待办",
                    "icon": "📋",
                    "action": lambda: self._open_todo_dialog(),
                })

        if items:
            return {
                "type": "results",
                "message": f"📋 待办({todo_count}项, 完成{todo_done}项)（点击查看/编辑）",
                "data": items,
            }
        else:
            return {
                "type": "display",
                "message": f"📋 待办({todo_count}项) | 输入 todo add 内容 来添加待办",
                "data": None,
            }
