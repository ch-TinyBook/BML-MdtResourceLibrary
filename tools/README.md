# Windows 计划任务兜底

没有 Cloudflare 账号、也不想注册 cron-job.org 时用这个：让本机每 10 分钟调一次
GitHub 的 `workflow_dispatch`，补上 GitHub 自己没触发的定时。

## 安装（三步）

```powershell
# 1. 录入 token（弹窗；fine-grained PAT，只给本仓库 Actions: Read and write）
python tools\win_trigger.py --set-token

# 2. 注册计划任务（右键「使用 PowerShell 运行」也可以）
powershell -ExecutionPolicy Bypass -File tools\install_win_task.ps1

# 3. 立刻测一次
Start-ScheduledTask -TaskName "BML-MdtResourceLibrary-Trigger"
```

然后打开仓库 Actions 页面，应该能看到一条 `event=workflow_dispatch` 的运行。

## 行为

- 每 **10 分钟**触发一次 `update-mdtcore.yml`。
- 每 **24 小时**触发一次 `update-mods.yml`（用 `mods_last_dispatch.json` 记上次时间）。
- 日志：`%LOCALAPPDATA%\BML-MdtResourceLibrary\trigger.log`
- token 用 Windows DPAPI 加密存在 `%LOCALAPPDATA%\BML-MdtResourceLibrary\token.bin`，
  只有当前 Windows 用户能解开，不进仓库、不进命令行。

## 缺点

**电脑关机/睡眠时不会同步**。介意的话还是用：
- Cloudflare Worker（`cloudflare/`，免费账号）
- 或 cron-job.org（免费账号，网页配置）

## 卸载

```powershell
Unregister-ScheduledTask -TaskName "BML-MdtResourceLibrary-Trigger" -Confirm:$false
```

（删掉计划任务即可，仓库和 token 文件都不受影响；token 可手动删 `%LOCALAPPDATA%\BML-MdtResourceLibrary\token.bin`。）
