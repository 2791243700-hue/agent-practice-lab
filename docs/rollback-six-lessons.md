# 切回六关版，同时保留十一关版

旧版标签是 [backup-six-lessons-0461c61](https://github.com/2791243700-hue/agent-practice-lab/tree/backup-six-lessons-0461c61)，对应 [PR #19 合并提交](https://github.com/2791243700-hue/agent-practice-lab/commit/0461c61c02574930a5e02fbac5d8409998659331)。即使以后主分支更新，这个标签也指向引入第 07–11 关和第二次数据库迁移之前的代码。

**代码和学习数据分开恢复。** Git 标签保存代码、课件和依赖锁文件。学习记录在自己的电脑里。想看到升级前的进度，要使用升级前的 SQLite 数据库、实训文件和提交快照。没有旧数据备份也可以用空目录运行六关版。

## 首次升级前，先保留一份数据

在六关仓库根目录执行下列 PowerShell 命令。先完成正在进行的任务，处理待批准请求。停止后需要重新输入 Key。使用自定义数据目录时，下面两处 `data` 都应改成实际目录。

```powershell
$ErrorActionPreference = "Stop"
.\scripts\stop.ps1 -DataDir .\data
if ($LASTEXITCODE -ne 0) { throw "停服未成功，请先确认使用的数据目录。" }
$backup = Join-Path $PWD ("work\local-backups\six-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Path $backup | Out-Null
foreach ($name in @("school.sqlite3", "school.sqlite3-wal", "snapshots", "workspaces")) {
    $item = Join-Path .\data $name
    if (Test-Path -LiteralPath $item) {
        Copy-Item -LiteralPath $item -Destination $backup -Recurse
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $backup "school.sqlite3"))) { throw "没有找到学习数据库。" }
Write-Output $backup
```

已经升级的电脑请直接使用之前保存的六关备份。备份中应当是 `0001_initial` 版本。不要将已升级的 `0002_practice_inbox` 数据库直接交给旧服务，也不要在唯一一份学习库上做降级。升级后新产生的学习记录保留在十一关版中。

## 单独启动旧版

以下命令从已克隆的项目根目录执行，使用新目录和不同端口。运行中的十一关版可以继续使用。已有旧版目录时，直接在那个目录启动即可。

```powershell
git fetch origin tag backup-six-lessons-0461c61
$commit = git rev-list -n 1 backup-six-lessons-0461c61
if ($commit -ne "0461c61c02574930a5e02fbac5d8409998659331") { throw "旧版标签与预期不符。" }
git worktree add --detach ..\agent-practice-lab-six $commit
if ($LASTEXITCODE -ne 0) { throw "未创建独立目录，请检查上面的提示。" }
Set-Location ..\agent-practice-lab-six
uv sync --project apps/api --locked
npm --prefix apps/web ci
```

要带回升级前的记录，在首次启动旧版前，把上一步输出的备份路径填入下面的 `$backup`。想从空白进度开始可跳过这一段。

```powershell
$backup = Read-Host "输入六关备份目录的完整路径"
if (-not (Test-Path -LiteralPath (Join-Path $backup "school.sqlite3"))) { throw "备份里没有学习数据库。" }
if (Test-Path -LiteralPath .\data) { throw "已有数据目录，请先核对，避免覆盖。" }
Copy-Item -LiteralPath $backup -Destination .\data -Recurse
```

在六关目录启动。

```powershell
.\scripts\start.ps1 -WebPort 3300 -ApiPort 8300 -Demo
```

打开 [六关版首页](http://127.0.0.1:3300/)，确认课程目录显示 6 关，再到「学习记录」核对原来的实训、成绩和文件。新旧版本使用不同的本地服务与数据副本，后续修改不会互相同步。每次都从工作副本启动，保留最初的备份。

## 回到十一关版

在六关目录运行 `.\scripts\stop.ps1`。回到原项目目录，若服务仍在运行，直接打开[十一关版学习路线](http://127.0.0.1:3000/roadmap)。若已停止，运行 `.\scripts\start.ps1 -Demo`。不需要重写提交历史、强制推送或覆盖新版数据。

更多验证见[第 07–11 关交付记录](workshops-2026-12-29.md)。
