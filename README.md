# BML-MdtResourceLibrary

[BML（BookMindustryLauncher）](https://github.com/ch-BookBanana/BookMdtLauncher) 用的资源镜像库：

- **`mdtCore/`** —— 下载页三个下载源的 release 元数据，由 Cloudflare Worker 每 **10 分钟**触发同步（见下表）。
- **`mdtMods/`** —— mods 首页的 mod 索引（官方 registry 前 500），每天同步一次。
- 每层统一格式的 **`index.json`** 给启动器走 raw 直链 + SHA-256 递归校验，**全程不碰 GitHub API**。

有变化才自动提交并推送到 `ch-TinyBook` 账号下的本仓库。

### mdtCore 数据源

| 来源 | 仓库 | 分类规则 | 输出 |
| --- | --- | --- | --- |
| 原版 | [Anuken/Mindustry](https://github.com/Anuken/Mindustry) | 按版本号分类（`v5` / `v6` / `v7` / `v8` …） | `mdtCore/origin.json` |
| MindustryX | [TinyLake/MindustryX](https://github.com/TinyLake/MindustryX) | 名称含 `X` → `alpha`，含 `B` → `beta` | `mdtCore/mindustryx.json` |
| MindustryARC | [Jackson11500/Mindustry-CN-ARC-Builds](https://github.com/Jackson11500/Mindustry-CN-ARC-Builds) | 无分类（沿用 BML 的 `"."` 键） | `mdtCore/mindustryarc.json` |

## 数据格式

与 BML 的本地缓存 `BML/cache/search/games/*.json` **结构完全一致**（只依赖 JSON 语义，不依赖空白格式）：

```jsonc
{
  "intro": "<上游仓库 README 正文>",
  "versions": {
    "v8": {
      "160.8": {
        "class": "v8",
        "name": "160.8",
        "title": "v8 Build 160.8",
        "intro": "<release 正文 Markdown>",
        "time": "2026-11-18 20:23:09",
        "releaseUrl": "https://github.com/Anuken/Mindustry/releases/tag/v160.8",
        "gameLinear": "https://github.com/.../Mindustry.jar",
        "assets": {
          "Mindustry.jar": {
            "name": "Mindustry.jar",
            "linear": "https://github.com/.../Mindustry.jar"
          }
        }
      }
    }
  }
}
```

- `versions` 的第一层键是分类：原版是 `v5`/`v6`…，MindustryX 是 `alpha`/`beta`，MindustryARC 是 `"."`。
- 第二层键是 BML 显示的版本名，值为该 release 的完整信息。
- 分类内、分类间都按 `time` 倒序，输出是**确定性**的：上游没变化时文件不会变，也就不会产生空提交。
- 本库会保存 MindustryX 的 **beta**（BML 本地缓存为了省空间只存 alpha）；这正是镜像库的意义。

## mods 索引（mdtMods/）

给启动器 mods 首页用。数据源是 [Anuken/MindustryMods](https://github.com/Anuken/MindustryMods)
—— 游戏内 mod 浏览器同款的官方自动索引（已筛过「有 `mod.hjson` / 有 `mindustry-mod` topic / 有 release」，
每 2 小时更新一次）。

取 **star 前 500**（50 × 10），每天刷新一次，写入 `mdtMods/mods.json`：

```json
{
  "version": 1,
  "mods": [
    {
      "name": "CLaJ",
      "repo": "https://github.com/xpdustry/claj",
      "readme": "https://raw.githubusercontent.com/xpdustry/claj/master/README.md",
      "version": "2.4.5",
      "stars": 46,
      "MdtModID": "claj"
    }
  ]
}
```

| 字段 | 含义 |
| --- | --- |
| `name` | 显示名称 |
| `repo` | 仓库地址（完整 URL） |
| `readme` | README 的 raw 直链；没有 README 时为 `null` |
| `version` | 最新版本（取自官方索引的 `version`） |
| `stars` | star 数 |
| `MdtModID` | 模组内部 ID，即 `mod.hjson` 里的 `name`（Claj 就是 `claj`） |

- 顺序按 `-stars, repo` 排列，结果确定性，内容不变不产生提交。
- README 直链通过 `GET /repos/{repo}/readme` 解析（自动处理 `README.md` / `README` / 默认分支）；
  已经拿到过的直接复用，日常只查新增 mod。
- `MdtModID` 取官方索引的 `internalName`；缺失时退回仓库名小写。
- 本索引**只用于 mods 首页列表**；启动器的搜索功能是实时查 GitHub，不经过本库。

## 索引（启动器用）

启动器不能依赖 GitHub API（限流 / 网络），所以仓库里维护 `index.json`，全部走
`raw.githubusercontent.com` 直链 + SHA-256。

**每一层都是同一个 schema**，`type` 直接说明「这个 `url` 拉回来是什么」：
`index` 就继续递归，`file` 就是数据文件。

```text
/
├── index.json          # entries: mdtCore / mdtMods（type=index）
├── mdtCore/
│   ├── index.json      # entries: origin.json …（type=file）
│   ├── origin.json
│   ├── mindustryx.json
│   └── mindustryarc.json
└── mdtMods/
    ├── index.json
    └── mods.json
```

`/index.json`：

```json
{
  "version": 1,
  "type": "index",
  "entries": [
    {
      "name": "mdtCore",
      "type": "index",
      "url": "https://raw.githubusercontent.com/ch-TinyBook/BML-MdtResourceLibrary/main/mdtCore/index.json",
      "sha256": "31fb9eadc67eebdb8d6460e09db17979333c9b683b3bdcc12f787c7de6837b62",
      "size": 913
    }
  ]
}
```

`/mdtCore/index.json`：

```json
{
  "version": 1,
  "type": "index",
  "entries": [
    {
      "name": "origin.json",
      "type": "file",
      "url": "https://raw.githubusercontent.com/ch-TinyBook/BML-MdtResourceLibrary/main/mdtCore/origin.json",
      "sha256": "51483d2bac6e71342179d31aeff6bfb0c5423aea1b557f5ac2c9c56713c3c68f",
      "size": 297603
    }
  ]
}
```

启动器流程（一个函数递归，不需要按层级写分支）：

```python
def walk(index_url, use):
    raw = get(index_url)
    index = json.loads(raw)
    assert index["type"] == "index"
    for e in index["entries"]:
        body = get(e["url"])
        assert sha256(body) == e["sha256"] and len(body) == e["size"]
        if e["type"] == "index":
            walk(e["url"], use)     # 拉回来还是索引 → 继续往下
        else:
            use(e["name"], body)    # 数据文件
```

- `type` 只有 `index` / `file`，含义就是「`url` 的内容类型」，不用猜目录还是文件。
- 每层字段完全一致：`name` / `type` / `url` / `sha256` / `size`。
- 索引是**确定性**的（没有时间戳），数据不变就不会产生新提交。
- 哈希算法统一为 SHA-256（小写十六进制）。

> raw.githubusercontent.com 有几分钟 CDN 缓存；如果刚提交就拿索引，可能拿到上一版。
> 校验 sha256 不一致时重试即可。

## 工作流

只有一个工作流 [update-mdtcore.yml](.github/workflows/update-mdtcore.yml)，跑完全部流程，
**每一轮至多产生一个提交**：

1. 每轮都同步三个下载源的 releases → `mdtCore/`
2. UTC 20 点那一轮（或手动触发时勾选 `force_mods`）顺带同步 mod 首页索引 → `mdtMods/`
3. 重建所有 `index.json`
4. 有变化才一次性提交（数据 + 索引在同一个 commit 里）并推送；commit message 由 [commit_message.py](scripts/commit_message.py) 根据本轮差异生成标题 + 正文（列明各源新增/更新/移除的版本、mods 的变化）。

触发来源：

- **Cloudflare Worker 的 Cron Triggers**（部署在 Cloudflare 账号下，不在本仓库）：
  只需 `*/10 * * * *` 一条，每轮调本工作流的 `workflow_dispatch`。
- Actions 页面的 **Run workflow**（手动，可勾选 `force_mods`）。
- 推送 `main` 且改动到脚本/工作流本身时也会跑一次。

要点：

- `permissions: contents: write`，用仓库自带的 `GITHUB_TOKEN` 提交，不需要额外 Secret。
- `concurrency` 保证同一时刻只有一个同步任务，不会出现两个 workflow 同时改 `index.json` 的竞态。
- 某个源抓取失败时：**不覆盖该源的旧文件**，其余部分照常提交，任务标红提醒。

> 为什么不用 GitHub 自带的 `schedule`：新仓库/新账号的 cron 可能迟迟不触发（本仓库实测两小时 0 次），
> 所以改用外部 Worker 触发。想切回的话，把 `on.schedule` 加回去即可。

### 换一个定时触发源

任何能定时发 HTTP 的服务都可以，只要每 10 分钟 POST 一次：

```http
POST https://api.github.com/repos/ch-TinyBook/BML-MdtResourceLibrary/actions/workflows/update-mdtcore.yml/dispatches
Authorization: Bearer <fine-grained PAT>
Accept: application/vnd.github+json
Content-Type: application/json

{"ref":"main"}
```

建议用 fine-grained token，只勾选本仓库的 `Actions: Read and write`。

## 本地运行

只依赖 Python 标准库（3.9+）：

```bash
python scripts/fetch_releases.py            # 全量同步 mdtCore
python scripts/fetch_releases.py --dry-run  # 只抓取，不落盘
python scripts/fetch_releases.py --source origin
python scripts/fetch_mods.py                # 全量同步 mdtMods
python scripts/fetch_mods.py --limit 50 --dry-run
python scripts/build_index.py               # 重建所有 index.json
python scripts/build_index.py --dry-run     # 只打印根索引
python -m unittest discover -s tests -v     # 离线单元测试
```

可选环境变量：

| 变量 | 作用 |
| --- | --- |
| `GITHUB_TOKEN` / `GH_TOKEN` | 认证请求；不设也能跑，但匿名限流 60 次/小时 |
| `MDTCORE_API_BASE` | 替换 API 根地址（镜像 / 测试用），默认 `https://api.github.com` |
| `MDTCORE_REPO` | 索引里 raw 直链的仓库，默认 `ch-TinyBook/BML-MdtResourceLibrary` |
| `MDTCORE_BRANCH` | 索引里 raw 直链的分支，默认 `main` |
| `MDTCORE_RAW_BASE` | 直接覆盖 raw 根地址（优先于上面两个） |
| `MDTMODS_REGISTRY` | 替换 mod 官方索引地址（也可指向本地文件），默认 Anuken/MindustryMods |
| `MDTMODS_LIMIT` | 取多少个 mod，默认 `500` |

## 实现说明

抓取方式逐字对应 BML 的「全量搜索」：

- `GET /repos/{repo}/releases?page=N&per_page=100`，最多翻 10 页（与 BML `searchAll` 一致）。
- 分类函数搬自 `src/utils/pages/downloads/sources/{origin,mindustryx,mindustryarc}.py` 的 `classify()`。
- 分类键归一、排序搬自 `sources/_init.py` 的 `_normalize_class()` / `_sort_versions()`。
- 与 BML 的差异只有两点，且都是有意的：
  1. 每轮全量重建（BML 是增量合并），这样 release 被编辑/撤回/重发也能如实反映；
  2. 失败时保留旧文件，不会用半成品覆盖历史。

## 新增一个下载源

在 `scripts/fetch_releases.py` 里加一项 `SOURCES`：`key`、`repo`、`intro_url`、`classify`、`sort`；`classify` 返回 BML 那套字典即可，其余（翻页、排序、落盘、失败保护）自动复用。

新源写出的 `mdtCore/<key>.json` 会被 `scripts/build_index.py` 自动收进索引，不需要手改任何 index.json。
