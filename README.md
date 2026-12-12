# BML-MdtResourceLibrary

[BML（BookMindustryLauncher）](https://github.com/ch-BookBanana/BookMdtLauncher) 下载页三个下载源的 **release 元数据镜像库**。

GitHub Actions 每 **10 分钟**跑一次，把下面三个仓库的 releases 抓下来、按 BML 的规则分类，写进根目录 `mdtCore/`，有变化就自动提交并推送到 `ch-TinyBook` 账号下的本仓库。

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

## 工作流

`.github/workflows/update-mdtcore.yml`

- `schedule: "*/10 * * * *"` —— 每 10 分钟（GitHub cron 最小粒度 5 分钟，10 分钟受支持；高峰期可能延迟几分钟）。
- `workflow_dispatch` —— 也可以在 Actions 页面手动触发。
- 推送 `main` 分支且改动到脚本/工作流本身时也会跑一次。
- `permissions: contents: write`，用仓库自带的 `GITHUB_TOKEN` 提交，**不需要额外配置 Secret**。
- `concurrency` 保证同一时刻只有一个同步任务。
- 只有 `mdtCore/` 真的变了才提交；`mdtCore/.keepalive` 每 30 天更新一次，防止公开仓库因 60 天无活动被 GitHub 停用定时任务。
- 某个源抓取失败时：**不覆盖该源的旧文件**，其余源照常提交，任务标红提醒。

## 本地运行

只依赖 Python 标准库（3.9+）：

```bash
python scripts/fetch_releases.py            # 全量同步
python scripts/fetch_releases.py --dry-run  # 只抓取，不落盘
python scripts/fetch_releases.py --source origin
python -m unittest discover -s tests -v     # 离线单元测试
```

可选环境变量：

| 变量 | 作用 |
| --- | --- |
| `GITHUB_TOKEN` / `GH_TOKEN` | 认证请求；不设也能跑，但匿名限流 60 次/小时 |
| `MDTCORE_API_BASE` | 替换 API 根地址（镜像 / 测试用），默认 `https://api.github.com` |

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
