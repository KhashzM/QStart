"""Sing-box 代理插件 - 基于 Sing-box 内核的网络代理管理"""

import base64
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from plugin_base import PluginBase


class SingBoxPlugin(PluginBase):
    """Sing-box 代理插件：支持订阅导入、节点管理、系统代理"""

    def __init__(self):
        super().__init__()
        self._process = None
        self._running = False
        self._config_path = None
        self._float_window = None
        self._settings_dialog = None
        self._log_buffer = []
        self._log_lock = threading.Lock()
        
        self._nodes = []
        self._selected_node_index = 0
        self._mode = "proxy"
        self._system_proxy_enabled = False
        self._subscriptions = []  # [{"url": "", "name": "", "nodes": []}]
        self._active_subscription_index = 0
        self._data_changed_callback = None  # 数据变化回调
        self._restart_lock = threading.Lock()  # 重启锁
        
        # 规则源管理
        self._rule_sources = []  # [{"name": "", "type": "builtin|url|file|subscription", "source": "", "rules": [], "rule_set": []}]
        self._active_rule_source_index = 0  # 当前激活的规则源索引

    @property
    def name(self) -> str:
        return "Sing-box 代理"

    @property
    def description(self) -> str:
        return "基于 Sing-box 内核的网络代理插件，支持订阅导入、节点管理、系统代理"

    @property
    def version(self) -> str:
        return "1.1.0"

    @property
    def author(self) -> str:
        return "QStart"

    @property
    def keywords(self) -> List[str]:
        return ["proxy", "singbox", "代理", "网络"]

    @property
    def trigger_mode(self) -> str:
        return "action"

    def get_settings_schema(self) -> list:
        return [
            {
                "key": "_section_singbox",
                "label": "Sing-box 设置",
                "type": "_section_header",
            },
            {
                "key": "singbox_path",
                "label": "Sing-box 程序路径",
                "type": "file",
                "default": "",
                "description": "sing-box 可执行文件路径",
                "file_filter": "可执行文件 (*.exe);;所有文件 (*.*)"
            },
            {
                "key": "listen_port",
                "label": "本地代理端口",
                "type": "number",
                "default": 7890,
                "min": 1024,
                "max": 65535,
            },
            {
                "key": "_section_subscription",
                "label": "订阅管理",
                "type": "_section_header",
            },
            {
                "key": "open_subscription_manager",
                "label": "订阅管理",
                "type": "button",
                "text": "打开订阅管理",
                "description": "添加、修改、删除订阅和更新节点",
            },
            {
                "key": "_section_rule",
                "label": "规则管理",
                "type": "_section_header",
            },
            {
                "key": "open_rule_manager",
                "label": "规则源管理",
                "type": "button",
                "text": "打开规则管理",
                "description": "添加、修改、删除规则源和更新规则",
            },
            {
                "key": "_section_notify",
                "label": "通知设置",
                "type": "_section_header",
            },
            {
                "key": "notify_on_status_change",
                "label": "状态变化通知",
                "type": "checkbox",
                "default": True,
                "check_label": "代理启动/停止时显示通知",
            },
        ]

    def preview(self, query: str) -> str:
        q = query.strip().lower()
        status = "🟢 运行中" if self._running else "🔴 已停止"
        if q == "":
            return f"{status} | 使用 'proxy float' 打开悬浮窗"
        if q in ("start", "启动"):
            return f"启动代理（当前状态: {status}）"
        if q in ("stop", "停止"):
            return f"停止代理（当前状态: {status}）"
        if q in ("float", "悬浮窗"):
            return "打开代理悬浮窗"
        if q in ("status", "状态"):
            return f"查看代理状态（当前: {status}）"
        if q in ("config", "配置"):
            return "打开代理配置"
        if q in ("update", "更新订阅"):
            return "更新订阅节点"
        return f"代理命令: {q}"

    def on_load(self) -> None:
        self._ensure_config_dir()
        self._load_log()
        self._load_subscription_data()
        print(f"[{self.name}] 已加载 - 关键词: {self.keywords}")

    def on_enable(self) -> None:
        try:
            if hasattr(self, "_plugin_manager"):
                notif_plugin = self._plugin_manager.get_plugin("通知中心")
                if notif_plugin:
                    notif_plugin.register_sender("Sing-box 代理", "代理状态变化通知", True)
        except Exception as e:
            print(f"[{self.name}] 注册通知发送者失败: {e}")

        self._load_subscription_data()
        
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(100, self._create_float_window_with_delay)
        
        print(f"[{self.name}] 已启用")

    def on_disable(self) -> None:
        self.stop_proxy()
        self._disable_system_proxy()
        if self._float_window:
            self._float_window.close()
            self._float_window = None
        print(f"[{self.name}] 已禁用")

    def on_unload(self) -> None:
        self.stop_proxy()
        self._disable_system_proxy()
        if self._float_window:
            self._float_window.close()
            self._float_window = None
        self._save_log()
        print(f"[{self.name}] 已卸载")

    def on_settings_changed(self) -> None:
        pass

    def _ensure_config_dir(self):
        data_dir = os.path.join(os.path.dirname(__file__), "..", "..", "data")
        os.makedirs(data_dir, exist_ok=True)
        self._config_path = os.path.join(data_dir, "singbox_config.json")

    def _get_singbox_path(self) -> str:
        import shutil
        import tempfile
        
        plugin_dir = os.path.dirname(__file__)
        exe_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else plugin_dir
        
        # 优先查找插件目录下的sing-box.exe
        default_candidates = [
            os.path.join(plugin_dir, "sing-box-windows-amd64", "sing-box.exe"),
            os.path.join(plugin_dir, "sing-box.exe"),
            os.path.join(exe_dir, "sing-box-windows-amd64", "sing-box.exe"),
            os.path.join(exe_dir, "sing-box.exe"),
            "sing-box.exe",
        ]
        
        # 查找默认路径
        default_path = ""
        for candidate in default_candidates:
            if os.path.exists(candidate):
                default_path = candidate
                break
        
        settings = self.get_settings()
        path = settings.get("singbox_path", "").strip()
        
        # 如果设置了路径但文件不存在，或者路径不在插件目录或exe目录下，使用默认路径
        if not path or not os.path.exists(path):
            path = default_path
        elif default_path:
            # 检查路径是否在插件目录或exe目录下
            norm_path = os.path.normcase(os.path.normpath(path))
            norm_plugin = os.path.normcase(os.path.normpath(plugin_dir))
            norm_exe = os.path.normcase(os.path.normpath(exe_dir))
            if not norm_path.startswith(norm_plugin) and not norm_path.startswith(norm_exe):
                path = default_path
        
        if not path or not os.path.exists(path):
            return ""
        
        # 如果路径包含非ASCII字符，复制到临时目录
        try:
            path.encode('ascii')
            return path
        except UnicodeEncodeError:
            temp_path = os.path.join(tempfile.gettempdir(), "sing-box.exe")
            if not os.path.exists(temp_path):
                shutil.copy2(path, temp_path)
            return temp_path

    def _parse_vmess_link(self, link: str) -> Optional[Dict]:
        try:
            if not link.startswith("vmess://"):
                return None
            data = link[8:]
            if len(data) % 4 != 0:
                data += "=" * (4 - len(data) % 4)
            decoded = base64.b64decode(data).decode("utf-8")
            info = json.loads(decoded)
            return {
                "type": "vmess",
                "name": info.get("ps", "VMess节点"),
                "server": info.get("add", ""),
                "server_port": int(info.get("port", 443)),
                "uuid": info.get("id", ""),
                "alter_id": int(info.get("aid", 0)),
                "security": info.get("scy", "auto"),
                "tls": info.get("tls", "").lower() == "tls",
                "sni": info.get("sni", "") or info.get("host", ""),
                "network": info.get("net", "tcp"),
                "ws_path": info.get("path", "/"),
                "ws_host": info.get("host", ""),
            }
        except Exception as e:
            print(f"[{self.name}] 解析 VMess 链接失败: {e}")
            return None

    def _parse_vless_link(self, link: str) -> Optional[Dict]:
        try:
            if not link.startswith("vless://"):
                return None
            data = link[8:]
            
            # 解析 fragment (#后面的部分) 作为节点名称
            name = "VLESS节点"
            if "#" in data:
                fragment = data.split("#", 1)[1]
                import urllib.parse
                name = urllib.parse.unquote(fragment)
                data = data.split("#", 1)[0]
            
            parts = data.split("@")
            if len(parts) != 2:
                return None
            uuid_part, addr_part = parts[0], parts[1]
            uuid = uuid_part.split("?")[0]
            
            addr_port = addr_part.split(":")
            server = addr_port[0]
            port_part = addr_port[1].split("?")[0] if len(addr_port) > 1 else "443"
            
            query_str = ""
            for part in [uuid_part, addr_part]:
                if "?" in part:
                    query_str = part.split("?", 1)[1]
                    break
            
            query_params = {}
            if query_str:
                for param in query_str.split("&"):
                    k, v = param.split("=", 1) if "=" in param else (param, "")
                    query_params[k.lower()] = v
            
            security = query_params.get("security", "").lower()
            flow = query_params.get("flow", "")
            # 有 flow (如 xtls-rprx-vision) 或 security=tls/reality 时都需要 TLS
            tls = security in ("tls", "reality") or bool(flow)
            
            return {
                "type": "vless",
                "name": name,
                "server": server,
                "server_port": int(port_part),
                "uuid": uuid,
                "flow": flow,
                "tls": tls,
                "network": query_params.get("net", "tcp"),
                "ws_path": query_params.get("path", "/"),
                "ws_host": query_params.get("host", ""),
                "sni": query_params.get("sni", ""),
                "fp": query_params.get("fp", ""),
                "pbk": query_params.get("pbk", ""),
                "sid": query_params.get("sid", ""),
            }
        except Exception as e:
            print(f"[{self.name}] 解析 VLESS 链接失败: {e}")
            return None

    def _parse_trojan_link(self, link: str) -> Optional[Dict]:
        try:
            if not link.startswith("trojan://"):
                return None
            data = link[10:]
            
            # 解析 fragment (#后面的部分) 作为节点名称
            name = "Trojan节点"
            if "#" in data:
                fragment = data.split("#", 1)[1]
                import urllib.parse
                name = urllib.parse.unquote(fragment)
                data = data.split("#", 1)[0]
            
            parts = data.split("@")
            if len(parts) != 2:
                return None
            password = parts[0].split("?")[0]
            addr_part = parts[1]
            
            addr_port = addr_part.split(":")
            server = addr_port[0]
            port_part = addr_port[1].split("?")[0] if len(addr_port) > 1 else "443"
            
            query_str = ""
            if "?" in data:
                query_str = data.split("?", 1)[1]
            
            query_params = {}
            if query_str:
                for param in query_str.split("&"):
                    k, v = param.split("=", 1) if "=" in param else (param, "")
                    query_params[k.lower()] = v
            
            return {
                "type": "trojan",
                "name": name,
                "server": server,
                "server_port": int(port_part),
                "password": password,
                "tls": True,
                "sni": query_params.get("sni", server),
            }
        except Exception as e:
            print(f"[{self.name}] 解析 Trojan 链接失败: {e}")
            return None

    def _parse_ss_link(self, link: str) -> Optional[Dict]:
        try:
            if not link.startswith("ss://"):
                return None
            raw_data = link[5:]
            
            # 解析 fragment (#后面的部分) 作为节点名称
            name = None
            if "#" in raw_data:
                fragment = raw_data.split("#", 1)[1]
                import urllib.parse
                name = urllib.parse.unquote(fragment)
                raw_data = raw_data.split("#", 1)[0]
            
            if len(raw_data) % 4 != 0:
                raw_data += "=" * (4 - len(raw_data) % 4)
            decoded = base64.b64decode(raw_data).decode("utf-8")
            parts = decoded.split("@")
            if len(parts) != 2:
                return None
            method_pass, addr_port = parts[0], parts[1]
            
            method_parts = method_pass.split(":")
            method = method_parts[0]
            password = ":".join(method_parts[1:])
            
            addr_port_parts = addr_port.split(":")
            server = addr_port_parts[0]
            port = int(addr_port_parts[1])
            
            if not name:
                name = f"SS-{method}"
            
            return {
                "type": "shadowsocks",
                "name": name,
                "server": server,
                "server_port": port,
                "method": method,
                "password": password,
            }
        except Exception as e:
            print(f"[{self.name}] 解析 SS 链接失败: {e}")
            return None

    def _parse_subscription_content(self, content: str) -> Dict:
        """解析订阅内容，返回包含节点和规则的字典"""
        result = {"nodes": [], "rules": [], "rule_set": []}
        try:
            content = content.strip()
            
            # 尝试 URL 解码
            if "%" in content and not content.startswith("{") and not content.startswith("["):
                try:
                    content = urllib.parse.unquote(content)
                except Exception:
                    pass
            
            # 尝试 base64 解码
            if not content.startswith("{") and not content.startswith("["):
                try:
                    padding = 4 - len(content) % 4
                    if padding != 4:
                        content += "=" * padding
                    decoded = base64.b64decode(content).decode("utf-8")
                    if decoded.startswith("{") or decoded.startswith("[") or "://" in decoded:
                        content = decoded
                except Exception:
                    pass
            
            # 解析JSON格式
            if content.startswith("{"):
                data = json.loads(content)
                result["nodes"] = self._parse_clash_subscription(content)
                
                # 提取sing-box格式的规则
                route = data.get("route", {})
                result["rules"] = route.get("rules", [])
                result["rule_set"] = route.get("rule_set", [])
                
            elif content.startswith("["):
                result["nodes"] = self._parse_clash_subscription(content)
                
            elif "proxies:" in content or "Proxy:" in content or "proxy-groups:" in content:
                # Clash YAML格式 - 没有sing-box的路由规则
                result["nodes"] = self._parse_clash_subscription(content)
                
            else:
                # 链接格式
                result["nodes"] = self._parse_clash_subscription(content)
            
            print(f"[{self.name}] 解析订阅内容: {len(result['nodes'])} 个节点, {len(result['rules'])} 条规则, {len(result['rule_set'])} 个规则集")
        except Exception as e:
            print(f"[{self.name}] 解析订阅内容失败: {e}")
            import traceback
            traceback.print_exc()
        
        return result

    def _parse_clash_subscription(self, content: str) -> List[Dict]:
        nodes = []
        try:
            content = content.strip()
            print(f"[{self.name}] 订阅内容前100字符: {content[:100]}")
            
            # 尝试 URL 解码
            if "%" in content and not content.startswith("{") and not content.startswith("["):
                try:
                    content = urllib.parse.unquote(content)
                    print(f"[{self.name}] URL 解码成功")
                except Exception:
                    pass
            
            # 尝试 base64 解码
            if not content.startswith("{") and not content.startswith("["):
                try:
                    # 添加 padding
                    padding = 4 - len(content) % 4
                    if padding != 4:
                        content += "=" * padding
                    decoded = base64.b64decode(content).decode("utf-8")
                    if decoded.startswith("{") or decoded.startswith("[") or "://" in decoded:
                        content = decoded
                        print(f"[{self.name}] Base64 解码成功")
                except Exception:
                    pass
            
            if content.startswith("{"):
                data = json.loads(content)
                proxies = data.get("proxies", [])
                print(f"[{self.name}] JSON 格式，包含 {len(proxies)} 个代理")
                for proxy in proxies:
                    node = self._parse_clash_proxy(proxy)
                    if node:
                        nodes.append(node)
            elif content.startswith("["):
                data = json.loads(content)
                print(f"[{self.name}] JSON 数组格式，包含 {len(data)} 个代理")
                for proxy in data:
                    node = self._parse_clash_proxy(proxy)
                    if node:
                        nodes.append(node)
            elif "proxies:" in content or "Proxy:" in content or "proxy-groups:" in content:
                # Clash YAML 格式
                try:
                    import yaml
                    data = yaml.safe_load(content)
                    proxies = data.get("proxies", []) or data.get("Proxy", [])
                    print(f"[{self.name}] Clash YAML 格式，包含 {len(proxies)} 个代理")
                    unsupported_types = set()
                    for proxy in proxies:
                        node = self._parse_clash_proxy(proxy)
                        if node:
                            nodes.append(node)
                        else:
                            ptype = proxy.get("type", "unknown")
                            unsupported_types.add(ptype)
                    if unsupported_types:
                        print(f"[{self.name}] 不支持的代理类型: {unsupported_types}")
                except ImportError:
                    print(f"[{self.name}] YAML 解析需要安装 PyYAML，尝试正则提取链接")
                    import re
                    links = re.findall(r'(vmess://[^\s]+|vless://[^\s]+|trojan://[^\s]+|ss://[^\s]+)', content)
                    print(f"[{self.name}] 正则提取到 {len(links)} 个链接")
                    for link in links:
                        node = self._parse_vmess_link(link) or self._parse_vless_link(link) or self._parse_trojan_link(link) or self._parse_ss_link(link)
                        if node:
                            nodes.append(node)
                except Exception as e:
                    print(f"[{self.name}] YAML 解析失败: {e}，尝试正则提取链接")
                    import re
                    links = re.findall(r'(vmess://[^\s]+|vless://[^\s]+|trojan://[^\s]+|ss://[^\s]+)', content)
                    print(f"[{self.name}] 正则提取到 {len(links)} 个链接")
                    for link in links:
                        node = self._parse_vmess_link(link) or self._parse_vless_link(link) or self._parse_trojan_link(link) or self._parse_ss_link(link)
                        if node:
                            nodes.append(node)
            else:
                lines = content.split("\n")
                print(f"[{self.name}] 链接格式，共 {len(lines)} 行")
                for line in lines:
                    line = line.strip()
                    if not line:
                        continue
                    node = self._parse_vmess_link(line) or self._parse_vless_link(line) or self._parse_trojan_link(line) or self._parse_ss_link(line)
                    if node:
                        nodes.append(node)
            
            print(f"[{self.name}] 解析订阅完成，获取 {len(nodes)} 个节点")
        except Exception as e:
            print(f"[{self.name}] 解析订阅失败: {e}")
            import traceback
            traceback.print_exc()
        return nodes

    def _parse_clash_proxy(self, proxy: Dict) -> Optional[Dict]:
        try:
            proxy_type = proxy.get("type", "").lower()
            if proxy_type == "vmess":
                return {
                    "type": "vmess",
                    "name": proxy.get("name", "VMess节点"),
                    "server": proxy.get("server", ""),
                    "server_port": proxy.get("port", 443),
                    "uuid": proxy.get("uuid", ""),
                    "alter_id": proxy.get("alterId", 0),
                    "security": proxy.get("cipher", "auto"),
                    "tls": proxy.get("tls", False),
                    "network": proxy.get("network", "tcp"),
                    "ws_path": proxy.get("ws-opts", {}).get("path", "/"),
                    "ws_host": proxy.get("ws-opts", {}).get("headers", {}).get("Host", ""),
                    "sni": proxy.get("servername", ""),
                }
            elif proxy_type == "vless":
                flow = proxy.get("flow", "")
                tls = proxy.get("tls", False) or bool(flow)
                return {
                    "type": "vless",
                    "name": proxy.get("name", "VLESS节点"),
                    "server": proxy.get("server", ""),
                    "server_port": proxy.get("port", 443),
                    "uuid": proxy.get("uuid", ""),
                    "flow": flow,
                    "tls": tls,
                    "network": proxy.get("network", "tcp"),
                    "ws_path": proxy.get("ws-opts", {}).get("path", "/"),
                    "ws_host": proxy.get("ws-opts", {}).get("headers", {}).get("Host", ""),
                    "sni": proxy.get("servername", "") or proxy.get("sni", ""),
                    "fp": proxy.get("client-fingerprint", ""),
                    "pbk": proxy.get("public-key", ""),
                    "sid": proxy.get("short-id", ""),
                }
            elif proxy_type == "trojan":
                return {
                    "type": "trojan",
                    "name": proxy.get("name", "Trojan节点"),
                    "server": proxy.get("server", ""),
                    "server_port": proxy.get("port", 443),
                    "password": proxy.get("password", ""),
                    "tls": True,
                    "sni": proxy.get("servername", ""),
                }
            elif proxy_type in ("shadowsocks", "ss"):
                return {
                    "type": "shadowsocks",
                    "name": proxy.get("name", "SS节点"),
                    "server": proxy.get("server", ""),
                    "server_port": proxy.get("port", 443),
                    "method": proxy.get("cipher", "chacha20-ietf-poly1305"),
                    "password": proxy.get("password", ""),
                }
            elif proxy_type == "http":
                return {
                    "type": "http",
                    "name": proxy.get("name", "HTTP节点"),
                    "server": proxy.get("server", ""),
                    "server_port": proxy.get("port", 8080),
                    "username": proxy.get("username", ""),
                    "password": proxy.get("password", ""),
                }
            elif proxy_type in ("hysteria", "hysteria2", "hy2"):
                return {
                    "type": "hysteria2",
                    "name": proxy.get("name", "Hy2节点"),
                    "server": proxy.get("server", ""),
                    "server_port": proxy.get("port", 443),
                    "password": proxy.get("password", ""),
                    "tls": True,
                    "sni": proxy.get("sni", "") or proxy.get("servername", ""),
                    "skip_cert_verify": proxy.get("skip-cert-verify", False),
                }
            elif proxy_type == "tuic":
                return {
                    "type": "tuic",
                    "name": proxy.get("name", "TUIC节点"),
                    "server": proxy.get("server", ""),
                    "server_port": proxy.get("port", 443),
                    "uuid": proxy.get("uuid", ""),
                    "password": proxy.get("password", ""),
                    "tls": True,
                    "sni": proxy.get("sni", "") or proxy.get("servername", ""),
                    "skip_cert_verify": proxy.get("skip-cert-verify", False),
                }
            elif proxy_type == "wireguard":
                return {
                    "type": "wireguard",
                    "name": proxy.get("name", "WG节点"),
                    "server": proxy.get("server", ""),
                    "server_port": proxy.get("port", 443),
                    "private_key": proxy.get("private-key", ""),
                    "peer_public_key": proxy.get("public-key", ""),
                    "local_address": proxy.get("ip", "") or proxy.get("local-address", ""),
                    "mtu": proxy.get("mtu", 1408),
                    "reserved": proxy.get("reserved", []),
                }
            elif proxy_type == "ssr":
                return {
                    "type": "shadowsocksr",
                    "name": proxy.get("name", "SSR节点"),
                    "server": proxy.get("server", ""),
                    "server_port": proxy.get("port", 443),
                    "method": proxy.get("cipher", "chacha20-ietf-poly1305"),
                    "password": proxy.get("password", ""),
                    "protocol": proxy.get("protocol", ""),
                    "protocol_param": proxy.get("protocol-param", ""),
                    "obfs": proxy.get("obfs", ""),
                    "obfs_param": proxy.get("obfs-param", ""),
                }
        except Exception:
            return None
        return None

    def update_subscription(self, index: int = -1) -> bool:
        """更新订阅，index=-1 更新当前激活的订阅"""
        if index == -1:
            index = self._active_subscription_index
        
        if index < 0 or index >= len(self._subscriptions):
            return False
        
        sub = self._subscriptions[index]
        if not sub.get("url"):
            return False
        
        try:
            req = urllib.request.Request(sub["url"], headers={"User-Agent": "QStart/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                content = resp.read().decode("utf-8")
            
            # 解析订阅内容
            parsed_content = self._parse_subscription_content(content)
            nodes = parsed_content.get("nodes", [])
            rules = parsed_content.get("rules", [])
            rule_set = parsed_content.get("rule_set", [])
            
            sub["nodes"] = nodes
            
            # 保存订阅自带的规则
            if rules or rule_set:
                self._sub_rules = rules
                self._sub_rule_set = rule_set
                sub["rules"] = rules
                sub["rule_set"] = rule_set
                print(f"[{self.name}] 解析到订阅规则: {len(rules)} 条规则, {len(rule_set)} 个规则集")
            
            if index == self._active_subscription_index:
                # 保持选中的节点
                selected_node = self.get_selected_node()
                selected_name = selected_node.get("name", "") if selected_node else ""
                self._nodes = nodes
                # 尝试找到同名节点
                self._selected_node_index = 0
                for i, node in enumerate(nodes):
                    if node.get("name", "") == selected_name:
                        self._selected_node_index = i
                        break
            
            self._save_subscription_data()
            self._send_notification("✅ 订阅更新成功", f"{sub.get('name', '订阅')} 共获取 {len(nodes)} 个节点")
            print(f"[{self.name}] 订阅更新成功，获取 {len(nodes)} 个节点")
            return True
        except Exception as e:
            print(f"[{self.name}] 更新订阅失败: {e}")
            self._send_notification("❌ 订阅更新失败", str(e))
            return False

    def update_all_subscriptions(self):
        """更新所有订阅"""
        for i in range(len(self._subscriptions)):
            self.update_subscription(i)

    def add_subscription(self, url: str, name: str = "", auto_update: bool = True) -> int:
        """添加订阅，返回索引"""
        if not name:
            name = f"订阅 {len(self._subscriptions) + 1}"
        index = len(self._subscriptions)
        self._subscriptions.append({"url": url, "name": name, "nodes": []})
        self._save_subscription_data()
        
        if auto_update:
            self.update_subscription(index)
        
        return index

    def remove_subscription(self, index: int) -> bool:
        """删除订阅"""
        if 0 <= index < len(self._subscriptions):
            self._subscriptions.pop(index)
            if self._active_subscription_index >= len(self._subscriptions):
                self._active_subscription_index = max(0, len(self._subscriptions) - 1)
            self._update_active_nodes()
            self._save_subscription_data()
            return True
        return False

    def update_subscription_info(self, index: int, url: str, name: str) -> bool:
        """更新订阅信息"""
        if 0 <= index < len(self._subscriptions):
            self._subscriptions[index]["url"] = url
            self._subscriptions[index]["name"] = name
            self._save_subscription_data()
            return True
        return False

    def get_subscriptions(self) -> List[Dict]:
        """获取所有订阅"""
        return self._subscriptions

    def notify_data_changed(self):
        """通知数据变化，刷新悬浮窗"""
        if self._data_changed_callback:
            try:
                self._data_changed_callback()
            except Exception:
                pass

    def get_active_subscription_index(self) -> int:
        """获取当前激活的订阅索引"""
        return self._active_subscription_index

    def set_active_subscription(self, index: int) -> bool:
        """设置激活的订阅"""
        if 0 <= index < len(self._subscriptions):
            self._active_subscription_index = index
            self._update_active_nodes()
            self._save_subscription_data()
            return True
        return False

    def _update_active_nodes(self):
        """更新当前激活的节点列表"""
        if 0 <= self._active_subscription_index < len(self._subscriptions):
            self._nodes = self._subscriptions[self._active_subscription_index].get("nodes", [])
        else:
            self._nodes = []
        # 切换订阅时重置选中的节点索引
        if self._selected_node_index >= len(self._nodes):
            self._selected_node_index = 0

    # ==================== 规则源管理 ====================
    
    def get_rule_sources(self) -> List[Dict]:
        """获取所有规则源"""
        return self._rule_sources
    
    def get_active_rule_source_index(self) -> int:
        """获取当前激活的规则源索引"""
        return self._active_rule_source_index
    
    def set_active_rule_source(self, index: int) -> bool:
        """设置激活的规则源"""
        if 0 <= index < len(self._rule_sources):
            self._active_rule_source_index = index
            self._save_subscription_data()
            return True
        return False
    
    def add_rule_source(self, name: str, rule_type: str, source: str = "", auto_update: bool = True) -> int:
        """添加规则源，返回索引"""
        if not name:
            name = f"规则源 {len(self._rule_sources) + 1}"
        index = len(self._rule_sources)
        rule_source = {
            "name": name,
            "type": rule_type,
            "source": source,
            "rules": [],
            "rule_set": []
        }
        self._rule_sources.append(rule_source)
        self._save_subscription_data()
        
        if auto_update and rule_type == "url" and source:
            self.update_rule_source(index)
        
        return index
    
    def remove_rule_source(self, index: int) -> bool:
        """删除规则源"""
        if 0 <= index < len(self._rule_sources):
            self._rule_sources.pop(index)
            if self._active_rule_source_index >= len(self._rule_sources):
                self._active_rule_source_index = max(0, len(self._rule_sources) - 1)
            self._save_subscription_data()
            return True
        return False
    
    def update_rule_source_info(self, index: int, name: str, rule_type: str, source: str) -> bool:
        """更新规则源信息"""
        if 0 <= index < len(self._rule_sources):
            self._rule_sources[index]["name"] = name
            self._rule_sources[index]["type"] = rule_type
            self._rule_sources[index]["source"] = source
            self._save_subscription_data()
            return True
        return False
    
    def update_rule_source(self, index: int) -> bool:
        """更新规则源（从URL获取规则）"""
        if index < 0 or index >= len(self._rule_sources):
            return False
        
        rule_source = self._rule_sources[index]
        if rule_source["type"] != "url" or not rule_source.get("source"):
            return False
        
        try:
            req = urllib.request.Request(rule_source["source"], headers={"User-Agent": "QStart/1.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                content = resp.read().decode("utf-8")
            
            # 解析规则内容
            parsed_rules = self._parse_rule_content(content)
            rule_source["rules"] = parsed_rules.get("rules", [])
            rule_source["rule_set"] = parsed_rules.get("rule_set", [])
            
            self._save_subscription_data()
            self._send_notification("✅ 规则更新成功", f"{rule_source['name']} 共获取 {len(rule_source['rules'])} 条规则")
            print(f"[{self.name}] 规则源更新成功，获取 {len(rule_source['rules'])} 条规则")
            return True
        except Exception as e:
            print(f"[{self.name}] 更新规则源失败: {e}")
            self._send_notification("❌ 规则更新失败", str(e))
            return False
    
    def update_all_rule_sources(self):
        """更新所有URL类型的规则源"""
        for i, rule_source in enumerate(self._rule_sources):
            if rule_source["type"] == "url":
                self.update_rule_source(i)
    
    def _parse_rule_content(self, content: str) -> Dict:
        """解析规则内容，返回规则数据"""
        result = {"rules": [], "rule_set": []}
        try:
            content = content.strip()
            
            # 尝试 URL 解码
            if "%" in content and not content.startswith("{") and not content.startswith("["):
                try:
                    content = urllib.parse.unquote(content)
                except Exception:
                    pass
            
            # 尝试 base64 解码
            if not content.startswith("{") and not content.startswith("["):
                try:
                    padding = 4 - len(content) % 4
                    if padding != 4:
                        content += "=" * padding
                    decoded = base64.b64decode(content).decode("utf-8")
                    if decoded.startswith("{") or decoded.startswith("["):
                        content = decoded
                except Exception:
                    pass
            
            # 解析JSON格式
            if content.startswith("{"):
                data = json.loads(content)
                # 提取sing-box格式的规则
                route = data.get("route", {})
                result["rules"] = route.get("rules", [])
                result["rule_set"] = route.get("rule_set", [])
            elif content.startswith("["):
                # 可能是规则数组
                data = json.loads(content)
                if data and isinstance(data[0], dict):
                    result["rules"] = data
            
            print(f"[{self.name}] 解析规则内容: {len(result['rules'])} 条规则, {len(result['rule_set'])} 个规则集")
        except Exception as e:
            print(f"[{self.name}] 解析规则内容失败: {e}")
            import traceback
            traceback.print_exc()
        
        return result
    
    def _get_active_rules(self) -> Tuple[List, List]:
        """获取当前激活的规则源的规则"""
        if 0 <= self._active_rule_source_index < len(self._rule_sources):
            rule_source = self._rule_sources[self._active_rule_source_index]
            return rule_source.get("rules", []), rule_source.get("rule_set", [])
        return [], []
    
    def _load_rule_source_from_file(self, file_path: str) -> Dict:
        """从文件加载规则"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            return self._parse_rule_content(content)
        except Exception as e:
            print(f"[{self.name}] 从文件加载规则失败: {e}")
            return {"rules": [], "rule_set": []}

    def _load_subscription_data(self):
        try:
            data_path = os.path.join(os.path.dirname(__file__), "..", "..", "data", "singbox_subscription.json")
            if os.path.exists(data_path):
                with open(data_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self._subscriptions = data.get("subscriptions", [])
                    self._active_subscription_index = data.get("active_index", 0)
                    self._mode = data.get("mode", "proxy")
                    self._update_active_nodes()
                    
                    # 兼容旧数据
                    if not self._subscriptions and data.get("nodes"):
                        old_url = data.get("subscription_url", "")
                        if old_url:
                            self._subscriptions = [{"url": old_url, "name": "默认订阅", "nodes": data.get("nodes", [])}]
                            self._update_active_nodes()
                    
                    self._selected_node_index = data.get("selected_index", 0)
                    
                    # 加载规则源数据
                    self._rule_sources = data.get("rule_sources", [])
                    self._active_rule_source_index = data.get("active_rule_source_index", 0)
                    
                    # 兼容旧数据：如果没有规则源数据，创建默认规则源
                    if not self._rule_sources:
                        self._rule_sources = [
                            {
                                "name": "内置规则（国内直连）",
                                "type": "builtin",
                                "source": "",
                                "rules": [],
                                "rule_set": []
                            }
                        ]
                        self._active_rule_source_index = 0
        except Exception:
            self._subscriptions = []
            self._nodes = []
            self._selected_node_index = 0
            self._rule_sources = [
                {
                    "name": "内置规则（国内直连）",
                    "type": "builtin",
                    "source": "",
                    "rules": [],
                    "rule_set": []
                }
            ]
            self._active_rule_source_index = 0

    def _save_subscription_data(self):
        try:
            data_path = os.path.join(os.path.dirname(__file__), "..", "..", "data", "singbox_subscription.json")
            data = {
                "subscriptions": self._subscriptions,
                "active_index": self._active_subscription_index,
                "nodes": self._nodes,
                "selected_index": self._selected_node_index,
                "mode": self._mode,
                "rule_sources": self._rule_sources,
                "active_rule_source_index": self._active_rule_source_index,
            }
            with open(data_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[{self.name}] 保存订阅数据失败: {e}")

    def speedtest_nodes(self) -> List[Dict]:
        """对所有节点进行测速"""
        results = []
        # 记录当前选中节点的标识
        selected_node = self.get_selected_node()
        selected_name = selected_node.get("name", "") if selected_node else ""
        
        for i, node in enumerate(self._nodes):
            latency = self._test_node_latency(node)
            node["latency"] = latency
            results.append({"index": i, "name": node.get("name", ""), "latency": latency})
            print(f"[{self.name}] 节点 {node.get('name', '')} 延迟: {latency}ms")
        
        # 按延迟排序
        self._nodes.sort(key=lambda x: x.get("latency", 99999))
        # 排序后恢复选中节点
        for i, node in enumerate(self._nodes):
            if node.get("name", "") == selected_name:
                self._selected_node_index = i
                break
        self._save_subscription_data()
        
        return results

    def _test_node_latency(self, node: Dict) -> int:
        """测试单个节点的延迟（TCP连接测试）"""
        import socket
        try:
            server = node.get("server", "")
            port = node.get("server_port", 443)
            
            if not server:
                return 99999
            
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(2)
                start_time = time.time()
                result = sock.connect_ex((server, port))
                end_time = time.time()
            
            if result == 0:
                return int((end_time - start_time) * 1000)
            else:
                return 99999
        except Exception:
            return 99999

    def get_nodes(self) -> List[Dict]:
        return self._nodes

    def get_selected_node(self) -> Optional[Dict]:
        if self._nodes and 0 <= self._selected_node_index < len(self._nodes):
            return self._nodes[self._selected_node_index]
        return None

    def select_node(self, index: int) -> bool:
        if 0 <= index < len(self._nodes):
            self._selected_node_index = index
            self._save_subscription_data()
            print(f"[{self.name}] 选择节点: {index} - {self._nodes[index]['name']}")
            if self._running:
                print(f"[{self.name}] 代理运行中，重启以切换节点...")
                threading.Thread(target=self._restart_proxy_thread, daemon=True).start()
            return True
        return False

    def _restart_proxy_thread(self):
        if not self._restart_lock.acquire(blocking=False):
            return  # 已经有重启在进行中
        try:
            self.stop_proxy()
            time.sleep(0.5)
            self.start_proxy()
        finally:
            self._restart_lock.release()

    def set_mode(self, mode: str) -> bool:
        if mode in ("direct", "proxy", "global"):
            self._mode = mode
            self._save_subscription_data()
            if self._running:
                self.restart_proxy()
            return True
        return False

    def get_mode(self) -> str:
        return self._mode

    def _enable_system_proxy(self) -> bool:
        try:
            settings = self.get_settings()
            port = settings.get("listen_port", 7890)
            
            import winreg
            import ctypes
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings", 0, winreg.KEY_ALL_ACCESS) as key:
                winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
                winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, f"127.0.0.1:{port}")
                winreg.SetValueEx(key, "ProxyOverride", 0, winreg.REG_SZ, "localhost;127.*;10.*;172.16.*;172.17.*;172.18.*;172.19.*;172.20.*;172.21.*;172.22.*;172.23.*;172.24.*;172.25.*;172.26.*;172.27.*;172.28.*;172.29.*;172.30.*;172.31.*;192.168.*;<local>")
            
            # 通知系统刷新代理设置
            INTERNET_OPTION_SETTINGS_CHANGED = 39
            INTERNET_OPTION_REFRESH = 37
            ctypes.windll.wininet.InternetSetOptionW(0, INTERNET_OPTION_SETTINGS_CHANGED, 0, 0)
            ctypes.windll.wininet.InternetSetOptionW(0, INTERNET_OPTION_REFRESH, 0, 0)
            
            self._system_proxy_enabled = True
            print(f"[{self.name}] 系统代理已启用 (127.0.0.1:{port})")
            return True
        except Exception as e:
            print(f"[{self.name}] 启用系统代理失败: {e}")
            return False

    def _disable_system_proxy(self) -> bool:
        try:
            import winreg
            import ctypes
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings", 0, winreg.KEY_ALL_ACCESS) as key:
                winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
            
            # 通知系统刷新代理设置
            INTERNET_OPTION_SETTINGS_CHANGED = 39
            INTERNET_OPTION_REFRESH = 37
            ctypes.windll.wininet.InternetSetOptionW(0, INTERNET_OPTION_SETTINGS_CHANGED, 0, 0)
            ctypes.windll.wininet.InternetSetOptionW(0, INTERNET_OPTION_REFRESH, 0, 0)
            
            self._system_proxy_enabled = False
            print(f"[{self.name}] 系统代理已禁用")
            return True
        except Exception as e:
            print(f"[{self.name}] 禁用系统代理失败: {e}")
            return False

    def toggle_system_proxy(self) -> bool:
        if self._system_proxy_enabled:
            return self._disable_system_proxy()
        else:
            return self._enable_system_proxy()

    def is_system_proxy_enabled(self) -> bool:
        return self._system_proxy_enabled

    def _generate_config(self, force_mode: str = None) -> str:
        settings = self.get_settings()
        listen_port = settings.get("listen_port", 7890)
        node = self.get_selected_node()
        
        # 直连模式下不需要节点
        mode = force_mode or self._mode
        if not node and mode != "direct":
            return ""

        # 直连模式下的最简配置
        if mode == "direct" or not node:
            return json.dumps({
                "log": {"level": "info", "timestamp": True},
                "inbounds": [{
                    "type": "mixed",
                    "tag": "mixed-in",
                    "listen": "127.0.0.1",
                    "listen_port": listen_port,
                }],
                "outbounds": [
                    {"type": "direct", "tag": "direct"},
                ],
                "route": {"rule_set": [], "rules": [], "final": "direct", "auto_detect_interface": True},
            }, indent=2, ensure_ascii=False)

        outbound = {
            "type": node["type"],
            "tag": "proxy",
            "server": node["server"],
            "server_port": node["server_port"],
        }

        if node["type"] == "vmess":
            outbound["uuid"] = node["uuid"]
            outbound["alter_id"] = node.get("alter_id", 0)
            outbound["security"] = node.get("security", "auto")
            outbound["packet_encoding"] = "xudp"
        
        elif node["type"] == "vless":
            outbound["uuid"] = node["uuid"]
            if node.get("flow"):
                outbound["flow"] = node["flow"]
            outbound["packet_encoding"] = "xudp"
        
        elif node["type"] == "trojan":
            outbound["password"] = node["password"]
        
        elif node["type"] == "shadowsocks":
            outbound["method"] = node.get("method", "chacha20-ietf-poly1305")
            outbound["password"] = node["password"]
        elif node["type"] == "hysteria2":
            outbound["password"] = node["password"]
            outbound["tls"] = {
                "enabled": True,
                "server_name": node.get("sni") or node["server"],
                "insecure": node.get("skip_cert_verify", False),
            }
        elif node["type"] == "tuic":
            outbound["uuid"] = node["uuid"]
            outbound["password"] = node["password"]
            outbound["tls"] = {
                "enabled": True,
                "server_name": node.get("sni") or node["server"],
                "insecure": node.get("skip_cert_verify", False),
            }
        elif node["type"] == "wireguard":
            outbound["private_key"] = node["private_key"]
            outbound["peer_public_key"] = node["peer_public_key"]
            if node.get("local_address"):
                outbound["local_address"] = [node["local_address"]] if isinstance(node["local_address"], str) else node["local_address"]
            outbound["mtu"] = node.get("mtu", 1408)
            if node.get("reserved"):
                outbound["reserved"] = node["reserved"]
        elif node["type"] == "shadowsocksr":
            outbound["method"] = node.get("method", "chacha20-ietf-poly1305")
            outbound["password"] = node["password"]
            if node.get("protocol"):
                outbound["protocol"] = node["protocol"]
            if node.get("protocol_param"):
                outbound["protocol_param"] = node["protocol_param"]
            if node.get("obfs"):
                outbound["obfs"] = node["obfs"]
            if node.get("obfs_param"):
                outbound["obfs_param"] = node["obfs_param"]
        elif node["type"] == "http":
            if node.get("username"):
                outbound["username"] = node["username"]
            if node.get("password"):
                outbound["password"] = node["password"]

        # TLS 配置（hysteria2/tuic/wireguard 已在各自分支中配置）
        if node.get("tls", False) and node["type"] not in ("hysteria2", "tuic", "wireguard"):
            tls_config = {
                "enabled": True,
                "server_name": node.get("sni") or node["server"],
            }
            # Reality 支持
            if node.get("pbk"):
                tls_config["reality"] = {
                    "enabled": True,
                    "public_key": node["pbk"],
                    "short_id": node.get("sid", ""),
                }
            # TLS 指纹
            if node.get("fp"):
                tls_config["utls"] = {"enabled": True, "fingerprint": node["fp"]}
            outbound["tls"] = tls_config

        network = node.get("network", "tcp")
        if network == "ws":
            outbound["transport"] = {
                "type": "ws",
                "path": node.get("ws_path", "/"),
                "headers": {"Host": node.get("ws_host", node["server"])},
            }
        elif network == "grpc":
            outbound["transport"] = {"type": "grpc", "service_name": node.get("ws_path", "").strip("/")}
        elif network == "h2":
            outbound["transport"] = {"type": "h2", "host": [node.get("ws_host", node["server"])], "path": node.get("ws_path", "/")}

        route_final = "direct" if mode == "direct" else "proxy"

        # 分流规则：国内直连，国外代理
        rules = []
        rule_set = []
        if mode == "proxy":
            # 获取当前激活的规则源
            active_rules, active_rule_set = self._get_active_rules()
            
            if active_rules:
                # 使用规则源的规则
                rules = active_rules
                rule_set = active_rule_set
                rule_source_name = self._rule_sources[self._active_rule_source_index]["name"] if 0 <= self._active_rule_source_index < len(self._rule_sources) else "未知"
                print(f"[{self.name}] 使用规则源 [{rule_source_name}]: {len(rules)} 条规则, {len(rule_set)} 个规则集")
            else:
                # 使用默认内置规则
                rules = [
                    # 广告拦截
                    {"type": "logical", "mode": "or", "rules": [
                        {"domain_suffix": [
                            "adservice.google.com", "pagead2.googlesyndication.com",
                            "doubleclick.net", "googlesyndication.com",
                        ]}
                    ], "outbound": "block"},
                    # 私有 IP 直连
                    {"type": "ip_is_private", "outbound": "direct"},
                    # 国内常用域名直连
                    {"domain_suffix": [
                        ".cn", ".com.cn", ".net.cn", ".org.cn",
                        ".baidu.com", ".baidubce.com", ".bdstatic.com",
                        ".qq.com", ".qpic.cn", ".gtimg.cn", ".tencent.com",
                        ".taobao.com", ".tmall.com", ".alibaba.com", ".alicdn.com",
                        ".jd.com", ".360buyimg.com",
                        ".weibo.com", ".sina.com", ".sinaimg.cn",
                        ".163.com", ".126.com", ".netease.com",
                        ".bilibili.com", ".hdslb.com",
                        ".zhihu.com", ".zhimg.com",
                        ".douyin.com", ".toutiao.com", ".bytedance.com", ".byteimg.com",
                        ".xiaomi.com", ".mi.com", ".huawei.com",
                        ".miwifi.com", ".router.com",
                    ], "outbound": "direct"},
                    # 国内 IP 直连
                    {"type": "ip_cidr", "ip_cidr": [
                        "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8",
                        "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
                        "224.0.0.0/4", "240.0.0.0/4",
                    ], "outbound": "direct"},
                    # 中国 IP 段直连
                    {"type": "ip_cidr", "ip_cidr": [
                        "1.0.1.0/24", "1.0.2.0/23", "1.0.8.0/21", "1.0.32.0/19",
                        "14.0.0.0/11", "14.104.0.0/13", "14.112.0.0/12",
                        "27.8.0.0/13", "27.16.0.0/12", "27.36.0.0/14",
                        "27.40.0.0/13", "27.50.128.0/17", "27.54.192.0/18",
                        "27.106.128.0/18", "27.115.0.0/17",
                        "36.0.0.0/11", "36.32.0.0/14", "36.36.0.0/16",
                        "36.37.0.0/18", "36.40.0.0/13", "36.48.0.0/15",
                        "36.56.0.0/13", "36.96.0.0/11",
                        "39.0.0.0/11", "39.64.0.0/10", "39.128.0.0/10",
                        "42.0.0.0/8", "43.224.0.0/13", "43.236.0.0/14",
                        "45.112.0.0/12", "49.0.0.0/11", "49.32.0.0/11",
                        "49.64.0.0/10", "49.128.0.0/11",
                        "58.0.0.0/9", "59.32.0.0/11", "59.64.0.0/10",
                        "60.0.0.0/10", "60.160.0.0/11", "60.194.0.0/15",
                        "60.200.0.0/13", "60.208.0.0/12", "60.252.0.0/16",
                        "61.0.0.0/12", "61.28.0.0/15", "61.45.128.0/17",
                        "61.48.0.0/13", "61.128.0.0/10",
                        "101.0.0.0/9", "103.0.0.0/10", "106.0.0.0/8",
                        "110.0.0.0/7", "112.0.0.0/5", "120.0.0.0/6",
                        "124.0.0.0/7", "125.0.0.0/8",
                        "202.0.0.0/7", "210.0.0.0/7", "218.0.0.0/7",
                        "220.0.0.0/6", "223.0.0.0/8",
                    ], "outbound": "direct"},
                ]
                print(f"[{self.name}] 使用默认内置规则: {len(rules)} 条规则")

        config = {
            "log": {"level": "info", "timestamp": True},
            "inbounds": [{
                "type": "mixed",
                "tag": "mixed-in",
                "listen": "127.0.0.1",
                "listen_port": listen_port,
            }],
            "outbounds": [
                outbound,
                {"type": "direct", "tag": "direct"},
                {"type": "block", "tag": "block"},
            ],
            "route": {
                "rule_set": rule_set,
                "rules": rules,
                "auto_detect_interface": True,
                "final": route_final,
            },
        }

        if mode == "global":
            config["route"]["final"] = "proxy"

        return json.dumps(config, ensure_ascii=False, indent=2)

    def _save_config_file(self, force_mode: str = None) -> bool:
        config_content = self._generate_config(force_mode=force_mode)
        if not config_content:
            return False
        try:
            with open(self._config_path, "w", encoding="utf-8") as f:
                f.write(config_content)
            return True
        except Exception as e:
            print(f"[{self.name}] 保存配置文件失败: {e}")
            return False

    def _append_log(self, line: str):
        with self._log_lock:
            self._log_buffer.append(line)
            if len(self._log_buffer) > 1000:
                self._log_buffer = self._log_buffer[-1000:]

    def _load_log(self):
        try:
            log_path = os.path.join(os.path.dirname(__file__), "..", "..", "data", "singbox_log.txt")
            if os.path.exists(log_path):
                with open(log_path, "r", encoding="utf-8") as f:
                    self._log_buffer = [line.rstrip("\n") for line in f.readlines()[-500:]]
        except Exception:
            self._log_buffer = []

    def _save_log(self):
        try:
            log_path = os.path.join(os.path.dirname(__file__), "..", "..", "data", "singbox_log.txt")
            with open(log_path, "w", encoding="utf-8") as f:
                f.write("\n".join(self._log_buffer))
        except Exception as e:
            print(f"[{self.name}] 保存日志失败: {e}")

    def _log_reader(self, pipe):
        try:
            for line in iter(pipe.readline, ""):
                if line.strip():
                    self._append_log(line.strip())
                    print(f"[Sing-box] {line.strip()}")
        except Exception:
            pass

    def start_proxy(self, direct_fallback: bool = False) -> bool:
        if self._running:
            return True
        
        node = self.get_selected_node()
        force_mode = "direct" if direct_fallback else None
        
        if not node and not direct_fallback:
            self._send_notification("❌ 启动失败", "请先导入订阅并选择节点")
            return False

        singbox_path = self._get_singbox_path()
        if not singbox_path:
            self._send_notification("❌ 启动失败", "未找到 sing-box 程序")
            return False

        if not self._save_config_file(force_mode=force_mode):
            self._send_notification("❌ 启动失败", "生成配置文件失败")
            return False

        try:
            # 清理可能残留的 sing-box 进程
            if sys.platform == "win32":
                try:
                    subprocess.run(
                        ["taskkill", "/F", "/IM", "sing-box.exe"],
                        capture_output=True, timeout=5
                    )
                except Exception:
                    pass

            # 将配置复制到无中文路径的临时目录，避免路径编码问题
            import tempfile
            import shutil
            temp_dir = tempfile.gettempdir()
            temp_config = os.path.join(temp_dir, "singbox_config.json")
            shutil.copy2(self._config_path, temp_config)
            
            self._process = subprocess.Popen(
                [singbox_path, "run", "-c", temp_config],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                env={**os.environ, "ENABLE_DEPRECATED_MISSING_DOMAIN_RESOLVER": "true"},
            )
            threading.Thread(target=self._log_reader, args=(self._process.stdout,), daemon=True).start()
            
            time.sleep(1)
            if self._process.poll() is None:
                self._running = True
                if direct_fallback:
                    self._send_notification("🟢 直连模式", "系统代理已开启（直连）")
                else:
                    self._send_notification("🟢 代理已启动", f"节点: {node['name']}")
                print(f"[{self.name}] 代理已启动")
                return True
            else:
                self._process = None
                return False
        except Exception as e:
            print(f"[{self.name}] 启动代理失败: {e}")
            return False

    def stop_proxy(self) -> bool:
        if not self._running or not self._process:
            return True
        try:
            self._process.terminate()
            self._process.wait(timeout=5)
        except Exception:
            try:
                self._process.kill()
            except Exception:
                pass
        self._running = False
        self._process = None
        self._send_notification("🔴 代理已停止", "Sing-box 进程已终止")
        print(f"[{self.name}] 代理已停止")
        return True

    def restart_proxy(self):
        self.stop_proxy()
        time.sleep(0.5)
        self.start_proxy()

    def is_running(self) -> bool:
        if self._process and self._process.poll() is None:
            return self._running
        self._running = False
        return False

    def get_status(self) -> Dict[str, Any]:
        settings = self.get_settings()
        node = self.get_selected_node()
        return {
            "running": self.is_running(),
            "singbox_path": self._get_singbox_path(),
            "listen_port": settings.get("listen_port", 7890),
            "node_name": node["name"] if node else "未选择",
            "node_count": len(self._nodes),
            "mode": self._mode,
            "system_proxy": self._system_proxy_enabled,
        }

    def get_logs(self, count: int = 100) -> List[str]:
        with self._log_lock:
            return self._log_buffer[-count:]

    def _send_notification(self, title: str, message: str):
        try:
            if not self.get_settings().get("notify_on_status_change", True):
                return
            if hasattr(self, "_plugin_manager"):
                notif_plugin = self._plugin_manager.get_plugin("通知中心")
                if notif_plugin:
                    notif_plugin.send_notification_from("Sing-box 代理", title, message)
        except Exception as e:
            print(f"[{self.name}] 发送通知失败: {e}")

    def open_float_window(self):
        try:
            from PyQt5.QtWidgets import QApplication
            app = QApplication.instance()
            if app is None:
                print(f"[{self.name}] QApplication 未创建")
                return
            
            print(f"[{self.name}] 正在打开悬浮窗...")
            
            from plugins.singbox.singbox_float_window import SingBoxFloatWindow
            if self._float_window is None or not self._float_window.isVisible():
                # 关闭旧窗口避免泄漏
                if self._float_window is not None:
                    self._float_window.close()
                    self._float_window.deleteLater()
                print(f"[{self.name}] 创建新的悬浮窗实例")
                self._float_window = SingBoxFloatWindow(self)
            else:
                print(f"[{self.name}] 显示已有的悬浮窗")
                self._float_window.show()
                self._float_window.raise_()
                self._float_window.activateWindow()
            
            print(f"[{self.name}] 悬浮窗已显示，位置: ({self._float_window.x()}, {self._float_window.y()}), 大小: ({self._float_window.width()}, {self._float_window.height()})")
        except Exception as e:
            print(f"[{self.name}] 打开悬浮窗失败: {e}")
            import traceback
            traceback.print_exc()

    def open_settings_dialog(self):
        try:
            from PyQt5.QtWidgets import QApplication
            if QApplication.instance() is None:
                return
            
            from plugins.singbox.singbox_settings_dialog import SingBoxSettingsDialog
            if self._settings_dialog is None or not self._settings_dialog.isVisible():
                self._settings_dialog = SingBoxSettingsDialog(self)
            self._settings_dialog.show()
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
        except Exception as e:
            print(f"[{self.name}] 打开设置对话框失败: {e}")

    def open_subscription_manager(self):
        """打开订阅管理对话框"""
        self.open_settings_dialog()

    def search(self, query: str) -> List[Dict[str, Any]]:
        return []

    def handle(self, query: str, context: Optional[Dict] = None) -> Dict[str, Any]:
        q = query.strip().lower()
        
        if q in ("start", "启动"):
            if self.start_proxy():
                return {"type": "display", "message": "🟢 代理已启动", "hide_window": True}
            return {"type": "display", "message": "🔴 代理启动失败"}
        
        if q in ("stop", "停止"):
            self.stop_proxy()
            return {"type": "display", "message": "🔴 代理已停止", "hide_window": True}
        
        if q in ("float", "悬浮窗"):
            self.open_float_window()
            return {"type": "display", "message": "🪟 已打开代理悬浮窗", "hide_window": True}
        
        if q in ("status", "状态"):
            status = self.get_status()
            return {"type": "display", "message": f"📊 代理状态\n运行: {'是' if status['running'] else '否'}\n节点: {status['node_name']}\n模式: {status['mode']}\n系统代理: {'是' if status['system_proxy'] else '否'}"}
        
        if q in ("config", "配置"):
            self.open_settings_dialog()
            return {"type": "display", "message": "⚙️ 已打开代理配置", "hide_window": True}
        
        if q in ("update", "更新订阅"):
            if self.update_subscription():
                return {"type": "display", "message": f"✅ 订阅更新成功，共 {len(self._nodes)} 个节点"}
            return {"type": "display", "message": "❌ 订阅更新失败"}
        
        return self._build_default_response()

    def _build_default_response(self) -> Dict[str, Any]:
        status = self.get_status()
        running_str = "🟢 运行中" if status["running"] else "🔴 已停止"
        
        items = [
            {"name": f"{running_str} - 启动/停止", "path": "proxy:toggle", "description": "点击切换代理状态", "icon": "🚀" if status["running"] else "⏹️", "action": self.toggle_proxy},
            {"name": "🪟 打开悬浮窗", "path": "proxy:float", "description": "打开代理悬浮窗界面", "icon": "🪟", "action": self._open_float_window_action},
            {"name": "⚙️ 配置代理", "path": "proxy:config", "description": "打开设置对话框", "icon": "⚙️", "action": self.open_settings_dialog},
            {"name": "📊 查看状态", "path": "proxy:status", "description": "查看代理状态信息", "icon": "📊", "action": lambda: self.handle("status")},
            {"name": "🔄 更新订阅", "path": "proxy:update", "description": "更新订阅节点", "icon": "🔄", "action": self.update_subscription},
        ]
        
        return {"type": "results", "message": f"🌐 Sing-box 代理 [{running_str}]", "data": items}

    def toggle_proxy(self):
        if self.is_running():
            self.stop_proxy()
        else:
            self.start_proxy()

    def _open_float_window_action(self):
        self.open_float_window()

    def _create_float_window_with_delay(self):
        try:
            from PyQt5.QtWidgets import QApplication
            if QApplication.instance() is None:
                print(f"[{self.name}] QApplication 未创建")
                return
            
            from plugins.singbox.singbox_float_window import SingBoxFloatWindow
            if self._float_window is None or not self._float_window.isVisible():
                print(f"[{self.name}] 创建悬浮窗...")
                self._float_window = SingBoxFloatWindow(self)
                print(f"[{self.name}] 悬浮窗已创建")
        except Exception as e:
            print(f"[{self.name}] 创建悬浮窗失败: {e}")
            import traceback
            traceback.print_exc()
        if self._float_window and self._float_window.isVisible():
            self._float_window.update_status()