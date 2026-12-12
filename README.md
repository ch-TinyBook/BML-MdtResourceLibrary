# BML-MdtResourceLibrary

[BML（BookMindustryLauncher）](https://github.com/ch-BookBanana/BookMdtLauncher) 用的资源镜像库：

- **`mdtCore/`** —— 下载页三个下载源的 release 元数据，每 **10 分钟**同步一次（见下表）。
- **`mdtMods/`** —— mods 首页的 mod 索引（官方 registry 前 500），每天同步一次。
- 两层 **`index.json`** 给启动器走 raw 直链 + SHA-256 校验，**全程不碰 GitHub API**。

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

## 索引（启动器用）

启动器不能依赖 GitHub API（限流 / 网络），所以仓库里维护两层 `index.json`，全部走
`raw.githubusercontent.com` 直链 + SHA-256：

```text
/
├── index.json          # 本层：每个子文件夹 index.json 的直链 + sha256
├── mdtCore/
│   ├── index.json      # 本层：每个数据文件的直链 + sha256 + 大小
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
  "folders": {
    "mdtCore": {
      "index_url": "https://raw.githubusercontent.com/ch-TinyBook/BML-MdtResourceLibrary/main/mdtCore/index.json",
      "sha256": "f82875a02ed5dec1f85cc019a1071f0d748791d2a05ea56a48822eb5350d29e8"
    },
    "mdtMods": {
      "index_url": "https://raw.githubusercontent.com/ch-TinyBook/BML-MdtResourceLibrary/main/mdtMods/index.json",
      "sha256": "8b8a1bff6e6c936037a28e721f6d2d925722fe8c670b71187280a12b7f6bb6cd"
    }
  }
}
```

`/mdtCore/index.json`：

```json
{
  "version": 1,
  "files": {
    "origin.json": {
      "url": "https://raw.githubusercontent.com/ch-TinyBook/BML-MdtResourceLibrary/main/mdtCore/origin.json",
      "sha256": "51483d2bac6e71342179d31aeff6bfb0c5423aea1b557f5ac2c9c56713c3c68f",
      "size": 297603
    }
  }
}
```

启动器流程：

1. `GET /index.json` → 拿到 `mdtCore/index.json` 的直链和 sha256，下载后校验。
2. `GET mdtCore/index.json` → 拿到三个数据文件的直链、sha256、大小。
3. 按需下载数据文件并校验 sha256。

索引是**确定性**的（只有 `url` / `sha256` / `size`，没有时间戳），数据不变就不会产生新提交。
哈希算法统一为 SHA-256（小写十六进制）。

> raw.githubusercontent.com 有几分钟 CDN 缓存；如果刚提交就拿索引，可能拿到上一版。
> 校验 sha256 不一致时重试即可。

## 工作流

两个工作流分开跑，互不影响：

| 工作流 | 频率 | 内容 |
| --- | --- | --- |
| [update-mdtcore.yml](.github/workflows/update-mdtcore.yml) | 每 10 分钟 | 三个下载源的 releases → `mdtCore/` |
| [update-mods.yml](.github/workflows/update-mods.yml) | 每天 20:00 UTC | mod 索引前 500 → `mdtMods/` |

两者都会顺带重建两层 `index.json`。

`update-mdtcore.yml`：

- `schedule: "*/10 * * * *"` —— 每 10 分钟（GitHub cron 最小粒度 5 分钟，10 分钟受支持）。注意 GitHub 的定时任务是 best-effort：高峰期会延迟；**新仓库/新账号的 cron 注册可能要 1~2 小时，个别情况下会迟迟不触发**（见下文兜底）。
- `workflow_dispatch` —— 也可以在 Actions 页面手动触发。
- 推送 `main` 分支且改动到脚本/工作流本身时也会跑一次。
- `permissions: contents: write`，用仓库自带的 `GITHUB_TOKEN` 提交，**不需要额外配置 Secret**。
- `concurrency` 保证同一时刻只有一个同步任务。
- 只有 `mdtCore/` 真的变了才提交；`mdtCore/.keepalive` 每 30 天更新一次，防止公开仓库因 60 天无活动被 GitHub 停用定时任务。
- 某个源抓取失败时：**不覆盖该源的旧文件**，其余源照常提交，任务标红提醒。

### schedule 迟迟不触发时

这是 GitHub 调度器对新仓库的已知问题，不是 workflow 写错了。表现：手动 `workflow_dispatch` 正常，但 Actions 里始终没有 `event=schedule` 的运行记录。

**国内可用、免费的首选**：Netlify 的 Scheduled Functions（跑在 Netlify 服务器上，10 分钟精度）：

- 说明与步骤：[netlify/README.md](netlify/README.md)
- 部署后 `netlify/functions/sync-core.mjs` 每 10 分钟触发 `update-mdtcore.yml`，
  `sync-mods.mjs` 每天 20:00 UTC 触发 `update-mods.yml`

**备选**：Cloudflare Worker（`cloudflare/`，需要免费 Cloudflare 账号）：

```bash
cd cloudflare
npx wrangler login
npx wrangler secret put GITHUB_TOKEN   # fine-grained PAT：本仓库 Actions: Read and write
npx wrangler deploy
```

详见 [cloudflare/README.md](cloudflare/README.md)。它会每 10 分钟触发 `update-mdtcore.yml`、每天 20:00 UTC 触发 `update-mods.yml`。

不想用 Cloudflare 的话，任何支持自定义请求的定时服务（cron-job.org 等）也可以用下面的方式：

```http
POST https://api.github.com/repos/ch-TinyBook/BML-MdtResourceLibrary/actions/workflows/update-mdtcore.yml/dispatches
Authorization: Bearer <fine-grained PAT>
Accept: application/vnd.github+json
Content-Type: application/json

{"ref":"main"}
```

建议用 fine-grained token，只勾选本仓库的 `Actions: Read and write`——即使泄露也改不了代码。

## 本地运行

只依赖 Python 标准库（3.9+）：

```bash
python scripts/fetch_releases.py            # 全量同步 mdtCore
python scripts/fetch_releases.py --dry-run  # 只抓取，不落盘
python scripts/fetch_releases.py --source origin
python scripts/fetch_mods.py                # 全量同步 mdtMods
python scripts/fetch_mods.py --limit 50 --dry-run
python scripts/build_index.py               # 重建两层 index.json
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
