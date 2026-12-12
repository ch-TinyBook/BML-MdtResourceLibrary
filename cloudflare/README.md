# Cloudflare Worker 定时触发

GitHub 自带的 `schedule` 对新仓库经常不触发（[已知问题](https://github.com/orgs/community/discussions/213230)），
这个 Worker 用 Cloudflare 的 Cron Triggers 每 10 分钟调一次 `workflow_dispatch`，把定时补上。

| Cron (UTC) | 触发 |
| --- | --- |
| `*/10 * * * *` | `update-mdtcore.yml` |
| `0 20 * * *` | `update-mods.yml` |

免费计划够用：144 次/天，远低于 10 万次/天的额度。

## 1. 建一个细粒度 Token

GitHub → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**

- **Resource owner**：`ch-TinyBook`
- **Repository access**：Only select repositories → `BML-MdtResourceLibrary`
- **Permissions**：`Actions` → **Read and write**（只需要这一项）
- **Expiration**：按你的习惯；到期换 token 时重新 `wrangler secret put` 一次即可

> 这个 token 只能触发本仓库的 Actions，改不了代码；即使泄露影响也有限。

## 2. 安装/登录 wrangler

需要 Node.js 18+：

```bash
cd cloudflare
npx wrangler login          # 浏览器授权 Cloudflare 账号
```

如果 `wrangler.toml` 里的 `name = "bml-mdt-resource-trigger"` 已被占用，改成别的名字
（Worker 名字全局唯一，但只影响 `*.workers.dev` 地址）。

## 3. 写入 token

```bash
npx wrangler secret put GITHUB_TOKEN
# 粘贴第 1 步的 token，回车
```

可选：给手动 HTTP 触发加一道口令

```bash
npx wrangler secret put TRIGGER_KEY
```

## 4. 部署

```bash
npx wrangler deploy
```

部署成功后会打印形如 `https://bml-mdt-resource-trigger.<你的子域>.workers.dev` 的地址。

## 5. 验证

```bash
npx wrangler tail            # 另开一个终端看日志
curl https://bml-mdt-resource-trigger.<你的子域>.workers.dev/
```

`curl` 会返回两个 workflow 的 dispatch 结果（HTTP 204 即成功，返回体里 `ok: true`）。
然后去仓库 Actions 页面确认出现 `event=workflow_dispatch` 的运行。

定时是否生效：Cloudflare 控制台 → Workers & Pages → 该 Worker → **Triggers**，
应能看到两条 Cron；也可以等 10 分钟后看 `wrangler tail` 的输出。

## 常用命令

```bash
npx wrangler deploy          # 更新代码
npx wrangler tail            # 实时日志
npx wrangler delete          # 删掉 Worker（同时删掉定时）
```

## 说明

- Cron 表达式是 **UTC**，`0 20 * * *` = 北京时间次日 04:00。
- 要改频率只改 `wrangler.toml` 的 `crons` 再 `deploy`；Worker 代码里的映射表
  `CRON_TO_WORKFLOW` 也要同步改。
- Worker 只是「按时敲门」，真正的抓取/提交仍然在 GitHub Actions 里完成；
  本仓库的 workflow 本身不依赖 Worker，删掉 Worker 只是回到 GitHub 原生定时。
