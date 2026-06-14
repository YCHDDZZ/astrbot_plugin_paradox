"""
Paradox Interactive 数据源模块
提供新闻抓取和 Wiki 搜索功能
"""

import json
import re
import aiohttp
from bs4 import BeautifulSoup
from typing import List, Dict, Optional


# 游戏 slug 到显示名/Wiki 子域的映射
GAMES_MAP = {
    "stellaris": {"name": "Stellaris", "wiki": "stellaris"},
    "crusader-kings-iii": {"name": "Crusader Kings III", "wiki": "ck3"},
    "europa-universalis-iv": {"name": "Europa Universalis IV", "wiki": "eu4"},
    "europa-universalis-v": {"name": "Europa Universalis V", "wiki": "eu5"},
    "hearts-of-iron-iv": {"name": "Hearts of Iron IV", "wiki": "hoi4"},
    "victoria-3": {"name": "Victoria 3", "wiki": "vic3"},
    "cities-skylines-ii": {"name": "Cities: Skylines II", "wiki": "cs2"},
    "imperator-rome": {"name": "Imperator: Rome", "wiki": "imperator"},
    "surviving-mars": {"name": "Surviving Mars", "wiki": "survivingmars"},
    "prison-architect": {"name": "Prison Architect", "wiki": "prisonarchitect"},
    "surviving-the-aftermath": {"name": "Surviving the Aftermath", "wiki": "sta"},
    "age-of-wonders-4": {"name": "Age of Wonders 4", "wiki": "aow4"},
    "vampire-the-masquerade-bloodlines-2": {"name": "Vampire: The Masquerade - Bloodlines 2", "wiki": "vtm"},
    "millennia": {"name": "Millennia", "wiki": "millennia"},
}


class ParadoxSource:
    def __init__(self, session: aiohttp.ClientSession):
        self.session = session
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AstrBot-Plugin"
        }
        self._game_list_cache: Optional[List[Dict]] = None

    async def get_game_list(self) -> List[Dict]:
        """获取 Paradox 所有游戏列表"""
        if self._game_list_cache is not None:
            return self._game_list_cache

        games = []
        for slug, info in GAMES_MAP.items():
            games.append({
                "slug": slug,
                "name": info["name"],
                "wiki_subdomain": info["wiki"],
                "url": f"https://www.paradoxinteractive.com/games/{slug}"
            })

        self._game_list_cache = games
        return games

    def resolve_game(self, query: str) -> Optional[Dict]:
        """根据输入解析游戏名，返回游戏信息"""
        query_lower = query.lower().strip()

        # 常见别名映射
        aliases = {
            "ck3": "crusader-kings-iii",
            "ck ii": "crusader-kings-iii",
            "ck2": "crusader-kings-ii",
            "eu4": "europa-universalis-iv",
            "eu5": "europa-universalis-v",
            "hoi4": "hearts-of-iron-iv",
            "hoi3": "hearts-of-iron-iii",
            "vic3": "victoria-3",
            "vic2": "victoria-2",
            "cs2": "cities-skylines-ii",
            "stellar": "stellaris",
            "stella": "stellaris",
            "paradox": "stellaris",
        }

        if query_lower in aliases:
            slug = aliases[query_lower]
            if slug in GAMES_MAP:
                info = GAMES_MAP[slug]
                return {"slug": slug, "name": info["name"], "wiki": info["wiki"]}

        # 精确匹配 slug
        if query_lower in GAMES_MAP:
            slug = query_lower
            info = GAMES_MAP[slug]
            return {"slug": slug, "name": info["name"], "wiki": info["wiki"]}

        # 数字转罗马数字映射
        roman_map = {"0": "0", "1": "I", "2": "II", "3": "III", "4": "IV", "5": "V",
                     "6": "VI", "7": "VII", "8": "VIII", "9": "IX", "10": "X"}

        # 模糊匹配显示名 — 支持多词匹配
        for slug, info in GAMES_MAP.items():
            game_name_lower = info["name"].lower()
            words = query_lower.split()
            matched_words = 0
            for word in words:
                # 将数字转换为罗马数字再匹配
                converted_word = roman_map.get(word, word)
                if word in game_name_lower or converted_word.lower() in game_name_lower:
                    matched_words += 1
            if matched_words == len(words) and matched_words >= 1:
                return {"slug": slug, "name": info["name"], "wiki": info["wiki"]}

        return None

    async def get_news(self, game_slug: str, count: int = 5) -> List[Dict]:
        """获取某游戏的最新新闻"""
        url = f"https://www.paradoxinteractive.com/games/{game_slug}/news"
        try:
            async with self.session.get(
                url, headers=self.headers,
                timeout=aiohttp.ClientTimeout(total=30)
            ) as resp:
                if resp.status != 200:
                    return []
                html = await resp.text()
                return self._parse_news_nextjs(html, game_slug)
        except Exception:
            return []

    def _parse_news_nextjs(self, html: str, game_slug: str) -> List[Dict]:
        """从 Next.js 内嵌 JSON 中提取新闻数据"""
        try:
            idx_start = html.find("__NEXT_DATA__\"")
            if idx_start == -1:
                return []
            json_start = html.index('{', idx_start)
            idx_end = html.rfind('</script>')
            json_str = html[json_start:idx_end].strip()
            data = json.loads(json_str)

            page = data.get('props', {}).get('pageProps', {}).get('page', {})
            modules = page.get('modules', [])

            for module in modules:
                if module.get('type') == 'CardsModule':
                    cards = module.get('cards', [])
                    news_items = []
                    for card in cards:
                        heading = card.get('heading', '')
                        date = card.get('title', '')
                        href = card.get('href', '')
                        image = card.get('image', {}).get('url', '')

                        if not heading or len(heading) < 5:
                            continue

                        if href and not href.startswith('http'):
                            href = 'https://www.paradoxinteractive.com' + href

                        news_items.append({
                            'title': heading,
                            'date': date,
                            'link': href,
                            'image': image
                        })
                        if len(news_items) >= 20:
                            break
                    return news_items[:5]
        except Exception:
            pass

        return []

    def get_game_list_sync(self) -> List[Dict]:
        return self.get_game_list.__wrapped__(self) if hasattr(self.get_game_list, '__wrapped__') else self._game_list_cache or []

    def search_wiki_sync(self, wiki_subdomain: str, query: str, max_chars: int = 2000) -> str:
        """同步版 Wiki 搜索"""
        return self.search_wiki.__wrapped__(self, wiki_subdomain, query, max_chars) if hasattr(self.search_wiki, '__wrapped__') else ""
        """搜索 Paradox Wiki (尝试 API，失败则返回 Google 搜索提示)"""
        wiki_url = f"https://{wiki_subdomain}.paradoxwikis.com/api.php"

        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": 5,
            "format": "json",
            "srwhat": "titleinnamespace"
        }

        wiki_headers = {
            "User-Agent": self.headers.get("User-Agent", "AstrBot-Plugin"),
            "Accept": "application/json"
        }

        try:
            async with self.session.get(
                wiki_url, params=params, headers=wiki_headers,
                timeout=aiohttp.ClientTimeout(total=30)
            ) as resp:
                if resp.status != 200:
                    return await self._wiki_fallback(wiki_subdomain, query, max_chars)
                content_type = resp.content_type
                if 'application/json' not in content_type:
                    return await self._wiki_fallback(wiki_subdomain, query, max_chars)
                data = await resp.json()
        except Exception as e:
            return await self._wiki_fallback(wiki_subdomain, query, max_chars)

        results = data.get("query", {}).get("search", [])
        if results:
            parts = []
            for result in results:
                title = result.get("title", "")
                snippet = result.get("snippet", "")
                snippet = BeautifulSoup(snippet, "html.parser").get_text()
                parts.append(f"**{title}**: {snippet}")
                if len("\n".join(parts)) > max_chars:
                    break
            return "\n\n".join(parts[:max_chars])

        return await self._get_wiki_page(wiki_subdomain, query, max_chars)

    async def _wiki_fallback(self, wiki_subdomain: str, query: str, max_chars: int) -> str:
        """Wiki API 不可用时的回退方案 — 返回可访问的 Wiki 链接"""
        game_name_map = {
            "stellaris": "Stellaris",
            "ck3": "Crusader Kings III",
            "eu4": "Europa Universalis IV",
            "eu5": "Europa Universalis V",
            "hoi4": "Hearts of Iron IV",
            "vic3": "Victoria 3",
            "cs2": "Cities: Skylines II",
            "imperator": "Imperator: Rome",
            "survivingmars": "Surviving Mars",
            "prisonarchitect": "Prison Architect",
            "sta": "Surviving the Aftermath",
            "aow4": "Age of Wonders 4",
            "vtm": "Vampire: The Masquerade - Bloodlines 2",
            "millennia": "Millennia",
        }
        display_name = game_name_map.get(wiki_subdomain, wiki_subdomain)
        wiki_base = f"https://{wiki_subdomain}.paradoxwikis.com"
        search_url = f"{wiki_base}/wiki/Special:Search?search={query}"
        return (
            f"⚠️ Wiki API 暂时不可用 (Cloudflare 防护)，请手动访问以下链接查询：\n"
            f"\n🔗 {display_name} Wiki 搜索: {search_url}\n"
            f"📖 Wiki 主页: {wiki_base}"
        )

    async def _get_wiki_page(self, wiki_subdomain: str, query: str, max_chars: int) -> str:
        """尝试直接获取 Wiki 页面内容"""
        wiki_url = f"https://{wiki_subdomain}.paradoxwikis.com/api.php"

        params = {
            "action": "query",
            "titles": query,
            "prop": "extracts",
            "exintro": True,
            "explaintext": True,
            "format": "json"
        }

        wiki_headers = {
            "User-Agent": self.headers.get("User-Agent", "AstrBot-Plugin"),
            "Accept": "application/json"
        }

        try:
            async with self.session.get(
                wiki_url, params=params, headers=wiki_headers,
                timeout=aiohttp.ClientTimeout(total=30)
            ) as resp:
                content_type = resp.content_type
                if 'application/json' not in content_type:
                    return await self._wiki_fallback(wiki_subdomain, query, max_chars)
                data = await resp.json()
                pages = data.get("query", {}).get("pages", {})
                for page_id, page in pages.items():
                    if page_id == "-1":
                        return await self._wiki_fallback(wiki_subdomain, query, max_chars)
                    extract = page.get("extract", "")
                    if extract:
                        return extract[:max_chars]
        except Exception as e:
            return await self._wiki_fallback(wiki_subdomain, query, max_chars)

        return await self._wiki_fallback(wiki_subdomain, query, max_chars)
