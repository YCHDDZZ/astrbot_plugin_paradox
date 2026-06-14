"""
Paradox Interactive 游戏资讯插件
支持查询游戏新闻、Wiki 文档和游戏列表
支持命令和自然语言两种方式触发
"""

import os
import sys
import subprocess
import threading

def _auto_install_deps():
    """后台线程自动检测并安装依赖（不阻塞模块加载）"""
    def _install():
        plugin_dir = os.path.dirname(os.path.abspath(__file__))
        requirements_file = os.path.join(plugin_dir, "requirements.txt")
        if not os.path.exists(requirements_file):
            return
        try:
            with open(requirements_file, "r", encoding="utf-8") as f:
                packages = [line.strip() for line in f if line.strip() and not line.startswith("#")]
        except Exception:
            return
        if not packages:
            return
        try:
            pip_path = sys.executable
            cmd = [pip_path, "-m", "pip", "install", "-r", requirements_file, "--no-cache-dir", "-q"]
            subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        except Exception:
            try:
                cmd = [pip_path, "-m", "pip", "install", "-r", requirements_file, "--user", "-q"]
                subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            except Exception:
                pass
    threading.Thread(target=_install, daemon=True).start()

_auto_install_deps()

import aiohttp
import asyncio
import base64
import io
import json
from datetime import datetime
from pathlib import Path

from astrbot.api.event import filter, AstrMessageEvent
from astrbot.api.star import Context, Star, register
from astrbot.api import logger
from astrbot.core.agent.tool import FunctionTool
import astrbot.api.message_components as Comp


# ============ 懒加载 paradox_source ============

def _lazy_import_paradox_source():
    plugin_dir = os.path.dirname(os.path.abspath(__file__))
    if plugin_dir not in sys.path:
        sys.path.insert(0, plugin_dir)
    try:
        return __import__("paradox_source")
    except ModuleNotFoundError:
        _auto_install_deps()
        import time
        time.sleep(2)
        return __import__("paradox_source")

paradox_source = _lazy_import_paradox_source()
ParadoxSource = paradox_source.ParadoxSource


@register(
    "astrbot_plugin_paradox",
    "YCHDDZZ",
    "Paradox Interactive 游戏资讯插件",
    "v1.2.0"
)
class ParadoxPlugin(Star):
    def __init__(self, context: Context, config=None):
        super().__init__(context)
        self.config = config
        self.session: aiohttp.ClientSession = None
        self.source: ParadoxSource = None
        self._news_cache = {}
        self._user_output_mode = {}
        self._custom_commands = []
        # 短命令映射: {短命令: (子命令, 默认参数)}
        self._shortcuts = {
            "/pdxgames": ("games", {}),
            "/pdxnews": ("news", {}),
            "/pdxwiki": ("wiki", {}),
            "/pdxhelp": ("help", {}),
        }

    async def initialize(self):
        self.session = aiohttp.ClientSession()
        self.source = ParadoxSource(self.session)
        await self._load_custom_commands()
        logger.info("Paradox 插件已加载")

    async def terminate(self):
        if self.session:
            await self.session.close()
        logger.info("Paradox 插件已卸载")

    def _check_permission(self, event: AstrMessageEvent) -> tuple:
        mode = self.config.get("whitelist_mode", "disabled") if self.config else "disabled"
        if mode == "disabled":
            return True, ""
        sender_id = str(event.get_sender_id())
        group_id = event.message_obj.group_id if hasattr(event.message_obj, 'group_id') else ""
        if mode == "whitelist":
            allowed_users_text = (self.config.get("allowed_users", "") or "").strip()
            allowed_groups_text = (self.config.get("allowed_groups", "") or "").strip()
            allowed_users = [u.strip() for u in allowed_users_text.split("\n") if u.strip()]
            allowed_groups = [g.strip() for g in allowed_groups_text.split("\n") if g.strip()]
            if not group_id:
                if allowed_users and sender_id not in allowed_users:
                    return False, "该用户不在白名单中，无法使用此插件。"
            else:
                user_ok = not allowed_users or sender_id in allowed_users
                group_ok = not allowed_groups or str(group_id) in allowed_groups
                if not user_ok or not group_ok:
                    reason_parts = []
                    if not user_ok: reason_parts.append("用户不在白名单")
                    if not group_ok: reason_parts.append("群聊不在白名单")
                    return False, f"权限拒绝: {'; '.join(reason_parts)}。"
        elif mode == "blacklist":
            blocked_users_text = (self.config.get("blocked_users", "") or "").strip()
            blocked_groups_text = (self.config.get("blocked_groups", "") or "").strip()
            blocked_users = [u.strip() for u in blocked_users_text.split("\n") if u.strip()]
            blocked_groups = [g.strip() for g in blocked_groups_text.split("\n") if g.strip()]
            if blocked_users and sender_id in blocked_users:
                return False, "该用户已被禁止使用此插件。"
            if group_id and str(group_id) in blocked_groups:
                return False, "该群聊已被禁止使用此插件。"
        return True, ""

    def _get_output_mode(self, event: AstrMessageEvent) -> str:
        sender_id = str(event.get_sender_id())
        default = self.config.get("default_output_mode", "text") if self.config else "text"
        return self._user_output_mode.get(sender_id, default)

    def _get_news_image(self, game_name: str, news: list, count: int) -> str:
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            logger.warning("生成图片需要 PIL 库，请安装: pip install Pillow")
            return None
        line_height = 30
        padding = 20
        lines = []
        lines.append(f"  {game_name} 最新资讯")
        lines.append("")
        for i, item in enumerate(news[:count], 1):
            title = item.get('title', '无标题')
            date = item.get('date', '')
            link = item.get('link', '')
            lines.append(f"{i}. {title}")
            if date: lines.append(f"   [{date}]")
            if link and len(link) > 60: link = link[:57] + "..."
            lines.append(f"   {link}")
            lines.append("")
        estimated_height = padding * 2 + 60 + len(lines) * line_height
        img = Image.new('RGB', (600, estimated_height), color=(15, 25, 35))
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 16)
            font_title = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 22)
            font_link = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 12)
        except Exception:
            try:
                font = ImageFont.truetype("C:/Windows/Fonts/simsun.ttc", 16)
                font_title = ImageFont.truetype("C:/Windows/Fonts/simsun.ttc", 22)
                font_link = ImageFont.truetype("C:/Windows/Fonts/simsun.ttc", 12)
            except Exception:
                font = ImageFont.load_default()
                font_title = font
                font_link = font
        y = padding
        draw.text((padding, padding), "  Paradox Interactive", fill=(200, 200, 200), font=font_title)
        y += 25
        draw.text((padding, y), f"{game_name}", fill=(73, 205, 155), font=font_title)
        y += 40
        for line in lines:
            if line.startswith("  "): color, f = (180,180,180), font
            elif line.startswith("   ["): color, f = (100,160,200), font_link
            elif line.startswith("   "): color, f = (100,160,200), font_link
            else: color, f = (220,220,220), font
            draw.text((padding, y), line, fill=color, font=f)
            y += line_height
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)
        return base64.b64encode(buf.read()).decode('utf-8')

    async def _do_news_query(self, event: AstrMessageEvent, game: str, count: int):
        game_info = self.source.resolve_game(game)
        if not game_info:
            available = ", ".join(info["name"] for info in await self.source.get_game_list())
            yield event.plain_result(f"未找到游戏: {game}\n可用游戏:\n{available}")
            return
        if self.config and self.config.get("enable_cache", True):
            cached = self._news_cache.get(game_info["slug"])
            ttl = self.config.get("cache_ttl", 3600)
            if cached and (datetime.now() - cached["time"]).seconds < ttl:
                news = cached["data"]
            else:
                news = await self.source.get_news(game_info["slug"], count)
                self._news_cache[game_info["slug"]] = {"data": news, "time": datetime.now()}
        else:
            news = await self.source.get_news(game_info["slug"], count)
        if not news:
            yield event.plain_result(f"未找到 {game_info['name']} 的最新新闻。")
            return
        output_mode = self._get_output_mode(event)
        if output_mode == "image":
            img_base64 = self._get_news_image(game_info["name"], news, count)
            if img_base64:
                img_bytes = base64.b64decode(img_base64)
                yield event.chain_result([Comp.Image.from_bytes(img_bytes)])
            else:
                yield self._build_news_text(event, game_info, news, count)
                return
        else:
            yield self._build_news_text(event, game_info, news, count)

    async def _build_news_text(self, event, game_info, news, count):
        lines = [f"**{game_info['name']} 最新资讯:**\n"]
        for i, item in enumerate(news[:count], 1):
            lines.append(f"**{i}. {item['title']}**")
            if item.get("date"): lines.append(f"   日期: {item['date']}")
            if item.get("link"): lines.append(f"   链接: {item['link']}")
            lines.append("")
        yield event.plain_result("\n".join(lines))

    async def _load_custom_commands(self):
        if not self.config: return
        custom_cmds = self.config.get("custom_commands", []) or []
        if not isinstance(custom_cmds, list): return
        for cmd_cfg in custom_cmds:
            if not isinstance(cmd_cfg, dict): continue
            cmd_name = cmd_cfg.get("command", "")
            game = cmd_cfg.get("game", "")
            count = cmd_cfg.get("count", 3)
            alias_str = cmd_cfg.get("alias", "")
            if not cmd_name or not game: continue
            aliases = [a.strip() for a in alias_str.split(",") if a.strip()] if alias_str else []
            game_name = game
            news_count = count
            async def _cmd_handler(event: AstrMessageEvent, g=game_name, n=news_count):
                allowed, reason = self._check_permission(event)
                if not allowed:
                    yield event.plain_result(reason)
                    return
                yield await self._do_news_query(event, g, n)
            decorated = filter.command(cmd_name, alias=aliases)(_cmd_handler)
            decorated(_cmd_handler)
            self._custom_commands.append({"name": cmd_name, "game": game_name, "count": news_count, "handler": _cmd_handler})
            logger.info(f"自定义指令已注册: /{cmd_name} -> {game_name}")

    # ============ 长命令（完整路径） ============

    @filter.command("paradox", alias=["pdx", "p"])
    async def paradox_root(self, event: AstrMessageEvent):
        allowed, reason = self._check_permission(event)
        if not allowed:
            yield event.plain_result(reason)
            return
        yield event.plain_result(self._get_help_text())

    @filter.command("paradox games", alias=["pdxgames", "pg"])
    async def paradox_games(self, event: AstrMessageEvent):
        allowed, reason = self._check_permission(event)
        if not allowed:
            yield event.plain_result(reason)
            return
        games = await self.source.get_game_list()
        lines = ["**Paradox Interactive 旗下游戏:**\n"]
        for i, game in enumerate(games, 1):
            lines.append(f"{i}. **{game['name']}**")
        lines.append(f"\n共 {len(games)} 款游戏")
        yield event.plain_result("\n".join(lines))

    @filter.command("paradox news", alias=["pdxnews", "pn"])
    async def paradox_news(self, event: AstrMessageEvent, game: str = ""):
        allowed, reason = self._check_permission(event)
        if not allowed:
            yield event.plain_result(reason)
            return
        if not game:
            yield event.plain_result("请指定游戏名称，例如:\n/pn Stellaris")
            return
        count = self.config.get("news_count", 5) if self.config else 5
        async for ret in self._do_news_query(event, game, count):
            yield ret

    @filter.command("paradox wiki", alias=["pdxwiki", "pw"])
    async def paradox_wiki(self, event: AstrMessageEvent, game: str = "", query: str = ""):
        allowed, reason = self._check_permission(event)
        if not allowed:
            yield event.plain_result(reason)
            return
        if not game or not query:
            yield event.plain_result("用法:\n/pw [游戏] [关键词]\n示例: /pw Stellaris 星域事件")
            return
        game_info = self.source.resolve_game(game)
        if not game_info:
            yield event.plain_result(f"未找到游戏: {game}")
            return
        max_chars = self.config.get("wiki_max_chars", 2000) if self.config else 2000
        result = await self.source.search_wiki(game_info["wiki"], query, max_chars)
        yield event.plain_result(f"**{game_info['name']} Wiki - {query}**\n\n{result}")

    @filter.command("paradox help", alias=["pdxhelp", "ph"])
    async def paradox_help(self, event: AstrMessageEvent):
        yield event.plain_result(self._get_help_text())

    # ============ 输出模式切换 ============

    @filter.command("pdx模式", alias=["paradox模式", "pdxmode", "outputmode", "po"])
    async def paradox_mode(self, event: AstrMessageEvent, mode: str = ""):
        allowed, reason = self._check_permission(event)
        if not allowed:
            yield event.plain_result(reason)
            return
        enable_switch = self.config.get("enable_output_mode_switch", True) if self.config else True
        if not enable_switch:
            yield event.plain_result("输出模式切换功能未在配置中启用。")
            return
        sender_id = str(event.get_sender_id())
        current_mode = self._get_output_mode(event)
        if not mode:
            yield event.plain_result(
                f"**当前输出模式: {current_mode}**\n\n"
                "用法: /pdx模式 [text|image]\n"
                "- text: 纯文字输出\n"
                "- image: 图片卡片输出\n\n"
                "配置中可设置默认模式。"
            )
        elif mode in ("text", "image"):
            self._user_output_mode[sender_id] = mode
            yield event.plain_result(f"输出模式已切换为: **{mode}**")
        else:
            yield event.plain_result(f"未知模式: {mode}，请使用 text 或 image。")

    # ============ 黑白名单管理 ============

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("pdx白名单", alias=["paradox白名单", "pdxwhitelist", "pdxwl", "pwl"])
    async def paradox_whitelist(self, event: AstrMessageEvent, action: str = "", target: str = ""):
        if not action:
            yield event.plain_result(
                "白名单管理命令:\n"
                "- /pdx白名单 list - 查看当前白名单\n"
                "- /pdx白名单 add [用户ID/群ID] - 添加白名单\n"
                "- /pdx白名单 del [用户ID/群ID] - 移除白名单\n\n"
                "注意: 需要在插件配置中将 whitelist_mode 设为 'whitelist'"
            )
            return
        mode = self.config.get("whitelist_mode", "disabled") if self.config else "disabled"
        if mode != "whitelist":
            yield event.plain_result("当前黑白名单模式为关闭状态，请在配置中启用白名单模式。")
            return
        sender_id = str(event.get_sender_id())
        group_id = event.message_obj.group_id if hasattr(event.message_obj, 'group_id') else ""
        if action == "list":
            allowed_users = (self.config.get("allowed_users", "") or "").strip()
            allowed_groups = (self.config.get("allowed_groups", "") or "").strip()
            lines = ["**当前白名单:**"]
            if allowed_users:
                lines.append("\n允许的用户:")
                for u in allowed_users.split("\n"): lines.append(f"  - {u.strip()}")
            else:
                lines.append("\n允许的用户: (空)")
            if allowed_groups:
                lines.append("\n允许的群聊:")
                for g in allowed_groups.split("\n"): lines.append(f"  - {g.strip()}")
            else:
                lines.append("\n允许的群聊: (空)")
            yield event.plain_result("\n".join(lines))
        elif action in ("add", "del"):
            if not target:
                yield event.plain_result("请指定目标 ID。")
                return
            if group_id and target == str(group_id):
                field, label = "allowed_groups", "群聊"
            else:
                field, label = "allowed_users", "用户"
            current = (self.config.get(field, "") or "").strip()
            targets = [t.strip() for t in current.split("\n") if t.strip()]
            if action == "add":
                if target not in targets:
                    targets.append(target)
                    self.config[field] = "\n".join(targets)
                    self.config.save_config()
                    yield event.plain_result(f"已将 {label} {target} 添加到白名单。")
                else:
                    yield event.plain_result(f"{label} {target} 已在白名单中。")
            elif action == "del":
                if target in targets:
                    targets.remove(target)
                    self.config[field] = "\n".join(targets)
                    self.config.save_config()
                    yield event.plain_result(f"已将 {label} {target} 从白名单中移除。")
                else:
                    yield event.plain_result(f"{label} {target} 不在白名单中。")
        else:
            yield event.plain_result("未知操作，请使用 add/del/list。")

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("pdx黑名单", alias=["paradox黑名单", "pdxblacklist", "pdxbl", "pbl"])
    async def paradox_blacklist(self, event: AstrMessageEvent, action: str = "", target: str = ""):
        if not action:
            yield event.plain_result(
                "黑名单管理命令:\n"
                "- /pdx黑名单 list - 查看当前黑名单\n"
                "- /pdx黑名单 add [用户ID/群ID] - 添加黑名单\n"
                "- /pdx黑名单 del [用户ID/群ID] - 移除黑名单\n\n"
                "注意: 需要在插件配置中将 whitelist_mode 设为 'blacklist'"
            )
            return
        mode = self.config.get("whitelist_mode", "disabled") if self.config else "disabled"
        if mode != "blacklist":
            yield event.plain_result("当前黑白名单模式为关闭状态，请在配置中启用黑名单模式。")
            return
        sender_id = str(event.get_sender_id())
        group_id = event.message_obj.group_id if hasattr(event.message_obj, 'group_id') else ""
        if action == "list":
            blocked_users = (self.config.get("blocked_users", "") or "").strip()
            blocked_groups = (self.config.get("blocked_groups", "") or "").strip()
            lines = ["**当前黑名单:**"]
            if blocked_users:
                lines.append("\n被禁用的用户:")
                for u in blocked_users.split("\n"): lines.append(f"  - {u.strip()}")
            else:
                lines.append("\n被禁用的用户: (空)")
            if blocked_groups:
                lines.append("\n被禁用的群聊:")
                for g in blocked_groups.split("\n"): lines.append(f"  - {g.strip()}")
            else:
                lines.append("\n被禁用的群聊: (空)")
            yield event.plain_result("\n".join(lines))
        elif action in ("add", "del"):
            if not target:
                yield event.plain_result("请指定目标 ID。")
                return
            if group_id and target == str(group_id):
                field, label = "blocked_groups", "群聊"
            else:
                field, label = "blocked_users", "用户"
            current = (self.config.get(field, "") or "").strip()
            targets = [t.strip() for t in current.split("\n") if t.strip()]
            if action == "add":
                if target not in targets:
                    targets.append(target)
                    self.config[field] = "\n".join(targets)
                    self.config.save_config()
                    yield event.plain_result(f"已将 {label} {target} 加入黑名单。")
                else:
                    yield event.plain_result(f"{label} {target} 已在黑名单中。")
            elif action == "del":
                if target in targets:
                    targets.remove(target)
                    self.config[field] = "\n".join(targets)
                    self.config.save_config()
                    yield event.plain_result(f"已将 {label} {target} 从黑名单中移除。")
                else:
                    yield event.plain_result(f"{label} {target} 不在黑名单中。")
        else:
            yield event.plain_result("未知操作，请使用 add/del/list。")

    # ============ 自定义指令管理 ============

    @filter.permission_type(filter.PermissionType.ADMIN)
    @filter.command("pdx自定义指令", alias=["paradox自定义指令", "pdxcc", "pcc"])
    async def paradox_custom_cmd(self, event: AstrMessageEvent, action: str = "", cmd_name: str = "", game: str = ""):
        if not action:
            yield event.plain_result(
                "自定义指令管理:\n"
                "- /pdx自定义指令 list - 查看所有自定义指令\n"
                "- /pdx自定义指令 add [指令名] [游戏名] - 添加快捷指令\n"
                "- /pdx自定义指令 del [指令名] - 删除自定义指令\n\n"
                "例如: /pdx自定义指令 add stellar Stellaris\n"
                "之后使用 /stellar 即可直接查询 Stellaris 新闻。"
            )
            return
        if action == "list":
            cmds = self.config.get("custom_commands", []) or []
            lines = ["**当前自定义指令:**"]
            if cmds:
                for c in cmds:
                    if isinstance(c, dict):
                        lines.append(f"  /{c.get('command', '?')} -> {c.get('game', '?')} ({c.get('count', 3)} 条)")
            else:
                lines.append("  (暂无自定义指令)")
            yield event.plain_result("\n".join(lines))
        elif action == "add":
            if not cmd_name or not game:
                yield event.plain_result("用法: /pdx自定义指令 add [指令名] [游戏名]")
                return
            cmds = self.config.get("custom_commands", []) or []
            for c in cmds:
                if isinstance(c, dict) and c.get("command") == cmd_name:
                    yield event.plain_result(f"自定义指令 /{cmd_name} 已存在。")
                    return
            new_cmd = {"command": cmd_name, "alias": "", "game": game, "count": 3}
            cmds.append(new_cmd)
            self.config["custom_commands"] = cmds
            self.config.save_config()
            yield event.plain_result(f"已添加自定义指令: /{cmd_name} -> {game} (3 条新闻)")
            logger.info(f"用户添加自定义指令: /{cmd_name} -> {game}")
        elif action == "del":
            if not cmd_name:
                yield event.plain_result("用法: /pdx自定义指令 del [指令名]")
                return
            cmds = self.config.get("custom_commands", []) or []
            new_cmds = [c for c in cmds if not (isinstance(c, dict) and c.get("command") == cmd_name)]
            if len(new_cmds) == len(cmds):
                yield event.plain_result(f"自定义指令 /{cmd_name} 不存在。")
                return
            self.config["custom_commands"] = new_cmds
            self.config.save_config()
            yield event.plain_result(f"已删除自定义指令: /{cmd_name}")
            logger.info(f"用户删除自定义指令: /{cmd_name}")
        else:
            yield event.plain_result("未知操作，请使用 add/del/list。")

    # ============ LLM 工具 ============

    async def _get_llm_tools(self):
        return [
            FunctionTool(name="get_paradox_games", description="Get the list of all Paradox Interactive games and their slugs", parameters={}, func=self._tool_get_games),
            FunctionTool(name="get_paradox_news", description="Get the latest news for a Paradox Interactive game.", parameters={"game_name": {"type": "str", "description": "The name of the game"}}, func=self._tool_get_news),
            FunctionTool(name="search_paradox_wiki", description="Search the Paradox Interactive official Wiki.", parameters={"game_name": {"type": "str", "description": "Game name"}, "query": {"type": "str", "description": "Search query"}}, func=self._tool_search_wiki)
        ]

    async def _tool_get_games(self, **kwargs):
        games = await self.source.get_game_list()
        return "\n".join(f"- {g['name']} (slug: {g['slug']})" for g in games)

    async def _tool_get_news(self, game_name: str, **kwargs):
        game_info = self.source.resolve_game(game_name)
        if not game_info:
            return f"游戏 '{game_name}' 未找到。"
        count = self.config.get("news_count", 5) if self.config else 5
        news = await self.source.get_news(game_info["slug"], count)
        if not news:
            return f"未找到 {game_info['name']} 的最新新闻。"
        lines = [f"**{game_info['name']} 最新资讯:**"]
        for i, item in enumerate(news[:count], 1):
            lines.append(f"\n{i}. {item['title']}")
            if item.get("date"): lines.append(f"   {item['date']}")
            if item.get("link"): lines.append(f"   {item['link']}")
        return "\n".join(lines)

    async def _tool_search_wiki(self, game_name: str, query: str, **kwargs):
        game_info = self.source.resolve_game(game_name)
        if not game_info:
            return f"游戏 '{game_name}' 未找到。"
        max_chars = self.config.get("wiki_max_chars", 2000) if self.config else 2000
        return await self.source.search_wiki(game_info["wiki"], query, max_chars)

    def _get_help_text(self) -> str:
        return """**Paradox 游戏资讯查询**

超短指令:
- `/p` — 帮助
- `/pg` — 游戏列表
- `/pn [游戏]` — 新闻
- `/pw [游戏] [关键词]` — Wiki
- `/po [text|image]` — 切换输出模式

短指令:
- `/pdx games` / `/pdx games` — 游戏列表
- `/pdx news [游戏]` / `/pdxnews [游戏]` — 新闻
- `/pdx wiki [游戏] [关键词]` / `/pdxwiki` — Wiki
- `/pdx help` — 帮助

自定义短指令:
- `/pdx自定义指令 add [指令名] [游戏名]` — 例如 `/pdx自定义指令 add stellar Stellaris`
- 之后用 `/stellar` 直接查新闻

自然语言:
- "Stellaris 最近有什么新闻？"
- "CK3 的帝国制度是什么？"
"""
