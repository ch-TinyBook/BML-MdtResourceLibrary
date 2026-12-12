# Netlify 定时触发

用 Netlify 的 **Scheduled Functions** 补上 GitHub 不触发的定时。免费档就支持，
函数跑在 Netlify 的服务器上，不需要你的电脑、也不需要 UptimeRobot 的 POST 会员。

| 函数 | Cron (UTC) | 触发 |
| --- | --- | --- |
| `sync-core.mjs` | `*/10 * * * *` | `update-mdtcore.yml` |
| `sync-mods.mjs` | `0 20 * * *` | `update-mods.yml` |

## 部署（网页）

1. 打开 https://app.netlify.com ，用 **GitHub 登录**。
2. **Add new site → Import an existing project → Deploy with GitHub**，
   授权后选 `ch-TinyBook/BML-MdtResourceLibrary`。
3. 构建设置（`netlify.toml` 已经写好，没自动填就手动填）：
   - Build command：留空
   - Publish directory：`netlify/public`
   - Functions directory：`netlify/functions`
4. 点 **Deploy site**。
5. **Site configuration → Environment variables → Add a variable**：
   - Key：`GITHUB_TOKEN`
   - Value：fine-grained PAT（本仓库 `Actions: Read and write`）
6. **Deploys → Trigger deploy → Deploy site**，让函数拿到新环境变量。
7. **Functions** 页面能看到 `sync-core` 和 `sync-mods`，点进去有 Logs；
   第一次定时最多等 10 分钟。

## 部署（CLI，可选）

```bash
npx netlify-cli login
npx netlify-cli deploy --prod --dir=netlify/public --functions=netlify/functions
npx netlify-cli env:set GITHUB_TOKEN <token>
npx netlify-cli deploy --prod --dir=netlify/public --functions=netlify/functions
```

## 注意

- Cron 是 **UTC**；`0 20 * * *` = 北京时间次日 04:00。
- Scheduled Functions 每次最多跑 **30 秒**，这里只是发一个 dispatch 请求，几秒就完。
- 免费档有月度额度，但一次调用不到 1 秒，288 次/天用量可以忽略。
- 如果 Netlify 也慢/打不开，告诉我，最后还有“GitHub workflow 自循环”这条路（不依赖任何外部服务，但会一直占一个 runner，属于取巧做法）。
