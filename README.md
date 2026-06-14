<div align="center">

# AstrBot Paradox 游戏资讯插件

**查询 Paradox Interactive 旗下游戏的开发资讯、新闻和官方 Wiki 文档**

<img src="https://img.shields.io/badge/version-v1.2.0-76bad9" alt="version">
<img src="https://img.shields.io/badge/python-3.10+-blue.svg" alt="python">
<img src="https://img.shields.io/badge/astrbot->=4.0.0-76bad9" alt="astrbot">

<br>

<a href="https://github.com/YCHDDZZ/astrbot_plugin_paradox">GitHub</a> ｜
<a href="https://github.com/YCHDDZZ/astrbot_plugin_paradox/issues">Issue Tracker</a>

</div>

## ✨ 功能特点

- 📰 **新闻查询** — 自动抓取 Paradox 官网最新游戏资讯
- 📖 **Wiki 搜索** — 查询 Paradox 官方 Wiki 文档内容
- 🎮 **游戏列表** — 支持 14 款 Paradox 游戏，含别名解析
- 🎨 **图片输出** — 可选将新闻生成卡片图片
- 🔧 **自定义指令** — 一键创建快捷指令
- 🛡️ **黑白名单** — 支持按用户/群聊控制访问权限
- 🤖 **自然语言** — 通过 LLM 工具自动触发
- ⚡ **超短指令** — `/p`, `/pg`, `/pn`, `/pw` 等

## 📦 安装使用

1. 将 `astrbot_plugin_paradox` 文件夹放入 AstrBot 的 `data/plugins/` 目录
2. 安装依赖：`pip install -r requirements.txt`（插件加载时会自动安装）
3. 在 AstrBot WebUI 中重载插件
4. 在插件设置页面配置参数

## 📚 指令列表

### 超短指令

| 指令 | 功能 | 示例 |
|------|------|------|
| `/p` | 帮助信息 | `/p` |
| `/pg` | 列出所有游戏 | `/pg` |
| `/pn [游戏名]` | 查询最新新闻 | `/pn Stellaris` |
| `/pw [游戏] [关键词]` | 搜索 Wiki | `/pw Stellaris 星域事件` |
| `/po [text\|image]` | 切换输出模式 | `/po image` |

### 短指令

| 指令 | 功能 | 示例 |
|------|------|------|
| `/pdx games` | 列出所有游戏 | `/pdx games` |
| `/pdx news [游戏]` | 查询最新新闻 | `/pdx news Stellaris` |
| `/pdx wiki [游戏] [关键词]` | 搜索 Wiki | `/pdx wiki CK3 帝国制度` |
| `/pdx help` | 显示帮助 | `/pdx help` |
| `/pdx白名单 [操作]` | 白名单管理（管理员） | `/pdx白名单 list` |
| `/pdx黑名单 [操作]` | 黑名单管理（管理员） | `/pdx黑名单 add 123456` |
| `/pdx自定义指令 [操作]` | 自定义指令管理 | `/pdx自定义指令 add stellar Stellaris` |

### 完整指令

| 指令 | 功能 | 示例 |
|------|------|------|
| `/paradox games` | 列出所有游戏 | `/paradox games` |
| `/paradox news [游戏]` | 查询最新新闻 | `/paradox news Stellaris` |
| `/paradox wiki [游戏] [关键词]` | 搜索 Wiki | `/paradox wiki CK3 帝国制度` |
| `/paradox help` | 显示帮助 | `/paradox help` |

## 🎯 自定义指令示例

```
# 添加快捷指令：/stellar 直接查 Stellaris 新闻
/pdx自定义指令 add stellar Stellaris

# 之后使用：
/stellar → 返回 3 条 Stellaris 新闻
```

## 📋 配置项

| 配置项 | 类型 | 默认值 | 说明 |
|--------|------|--------|------|
| `news_count` | int | 5 | 每次返回的新闻条数 |
| `wiki_max_chars` | int | 2000 | Wiki 结果最大字符数 |
| `enable_cache` | bool | true | 启用新闻缓存 |
| `cache_ttl` | int | 3600 | 缓存过期时间（秒） |
| `default_output_mode` | string | text | 默认输出模式 (text/image) |
| `enable_output_mode_switch` | bool | true | 允许用户切换输出模式 |
| `whitelist_mode` | string | disabled | 黑白名单模式 |
| `allowed_users` | text | "" | 白名单用户 ID（每行一个） |
| `allowed_groups` | text | "" | 白名单群聊 ID（每行一个） |
| `blocked_users` | text | "" | 黑名单用户 ID（每行一个） |
| `blocked_groups` | text | "" | 黑名单群聊 ID（每行一个） |
| `custom_commands` | list | [] | 自定义指令列表 |

## 🎮 支持的游戏

| 游戏 | 别名 |
|------|------|
| Stellaris | stellar, stella |
| Crusader Kings III | ck3, ck ii |
| Europa Universalis IV | eu4 |
| Europa Universalis V | eu5 |
| Hearts of Iron IV | hoi4 |
| Victoria 3 | vic3 |
| Cities: Skylines II | cs2 |
| Imperator: Rome | imperator |
| Surviving Mars | survivingmars |
| Prison Architect | prisonarchitect |
| Surviving the Aftermath | sta |
| Age of Wonders 4 | aow4 |
| Vampire: The Masquerade - Bloodlines 2 | vtm |
| Millennia | millennia |

## 📂 文件结构

```
astrbot_plugin_paradox/
├── main.py                  # 插件主逻辑
├── paradox_source.py        # 数据源模块（新闻+Wiki）
├── metadata.yaml            # 插件元数据
├── _conf_schema.json        # 配置 Schema
├── requirements.txt         # Python 依赖
└── logo.png                 # 插件图标（可选）
```

## ⚙️ 技术细节

- **新闻抓取** — 解析 Paradox 官网 Next.js 内嵌 JSON 数据
- **Wiki 查询** — 调用 MediaWiki API，Cloudflare 防护下自动回退到搜索链接
- **图片生成** — 使用 Pillow 在内存中绘制深色主题卡片图片
- **异步请求** — 使用 aiohttp 进行所有网络请求
- **自动依赖安装** — 插件加载时自动检测并安装依赖

## ⚠️ 注意事项

- 图片输出需要安装 Pillow：`pip install Pillow`
- Wiki API 受 Cloudflare 防护，插件会自动回退到提供搜索链接
- 黑白名单中的用户/群聊 ID 为明文存储

## 🔗 相关资源

- [AstrBot 官方文档](https://docs.astrbot.app)
- [AstrBot GitHub](https://github.com/AstrBotDevs/AstrBot)
- [Paradox Interactive](https://www.paradoxinteractive.com)
- [Paradox Wikis](https://www.paradoxwikis.com)

## ❤️ 作者

[YCHDDZZ](https://github.com/YCHDDZZ)

## 📄 许可证

[AGPL-3.0](LICENSE)
