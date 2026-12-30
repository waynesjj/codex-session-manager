# 运行与隐私说明

## 安装与环境

从仓库的 plugins/codex-session-manager/skills/codex-session-manager 目录安装。每个用户、每种运行环境各自安装和初始化。默认启用手动模式。不要把用户级 Skill 安装到不受信任的共享目录。自定义 CODEX_HOME 用户应先确认客户端实际加载的配置目录和已有同名技能。WSL2 需要 WSL_DISTRO_NAME 和对应 remote-wsl 主机，SSH 与普通 Linux 不支持。

初始化前，在技能根目录执行 `python -B scripts/initialize.py` 验证数据库基本结构。客户端创建或复用分区后，按 [分区模板](../plugins/codex-session-manager/skills/codex-session-manager/templates/sections.json) 通过标准输入传入仅含 sectionId 和 name 的 UTF-8 JSON 数组。先用 `python -B scripts/initialize.py --plan` 检查复用和缺失项，补齐后重新获取列表再用 `python -B scripts/initialize.py --apply` 完成校验和初始化。不要把桌面接口返回的整个聊天列表写成文件。可选 `--projects` 指定私有映射文件，格式见 [示例](../plugins/codex-session-manager/skills/codex-session-manager/templates/projects.example.json)。初始化遇到重名、缺失或配置差异会停止。WSL 仅能校验已建立的本地名称映射，必须在客户端核对共享 ID。

## 数据边界

- 读取 state_5.sqlite 的聊天元数据。Windows 从 .codex-global-state.sqlite 核对分区。WSL 使用本机 thread_sections。
- 首次判断标题来源时读取 session_index.jsonl 匹配项及当前会话的任务起止事件。不会输出会话正文。日常命名使用当前聊天已有上下文。
- 本地 policy.json 包含生效时间、主机、配置目录、项目和分区标识。单条记录存储标题、分区及保护信息。接管前会在同一私有目录中备份基准。
- 不收集遥测。会话修改必须通过桌面原生接口。脚本令牌用于检查计划是否已过期，不能替代用户授权。客户端与文件更新无法形成同一个事务，失败时先检查实际状态再决定是否继续。遇到异常退出遗留锁时，先确认没有正在执行的接管。
- 管理脚本不应获得其他主机或其他用户的配置目录。请勿提交真实运行状态、工单、截图、日志或员工信息。

## 模式切换

在安装后的 Skill 目录执行。使用 Python 3.10+，WSL 用 python3。示例需要在对应桌面用户的配置环境中运行。

```sh
python -B scripts/mode.py
python -B scripts/mode.py auto
python -B scripts/mode.py auto --apply
python -B scripts/mode.py preview --apply
python -B scripts/mode.py manual --apply
```

省略 --apply 只预览。手动和预览不依赖全局指令。保留禁止隐式调用的元数据，自动模式通过全局指令直接读取已安装 Skill，由 check --auto 复核当前模式。新开聊天后验证。模型仍可能漏触发。仅明确调用才可批量整理，所有模式都不会后台读取其他聊天正文。

切入和退出 auto 时在运行目录备份原策略与已有 AGENTS.md。只添加或移除本工具拥有的完整标记块，保留用户其他内容。对非 UTF-8、链接文件、已有同类规则、全局覆盖文件及被改动的标记块停止操作。遇到冲突先核对原件和备份，不自动强制覆盖。首次启用前检查 CODEX_HOME 是否指向预期用户目录。跨主机共享指令的链接请保持手动模式。全局指令与策略独立替换，写策略失败时尝试恢复指令；异常中断后核对两个文件和 adopt.lock，确认没有正在执行的操作后再排查。

## 兼容性诊断

在已安装的 Skill 目录运行 `python -X utf8 -B scripts/doctor.py`。按顺序检查系统和配置目录、桌面库字段、策略归属、分区映射及启用中的自动指令。仅输出检查状态和待核验工具名称。initialize 表示还需初始化，失败退出码为 1。遇到错误先核对对应环境或客户端版本，暂停写操作。工具可用性、桌面实际显示和 WSL 尚未生成的映射需在客户端核实。诊断不打开会话正文。

## 主动整理

普通 plan 只读元数据。仅在用户明确授权后，按 SKILL.md 对空闲候选逐条执行 `python -X utf8 -B scripts/organize.py recent --allow-content ID`。ID 来自本次 plan。读取本主机 sessions 下单个文件尾部最多 8 MiB，匹配最近至多两轮完整事件。每轮仅返回用户请求和最终答复的节选，每项最多 240 字符。工具输出不进入结果。中断、最近一轮未结束、格式异常或范围不足时跳过。路径、链接、常见凭据格式仅做尽力遮盖，不能保证匿名。节选交由当前模型判断，可能含业务信息或误导文字。请按数据权限限定范围。结果不写入本工具的状态文件，但当前对话可能保存工具输出。移动前复查原计划、客户端状态及证据版本。

## 版本维护

使用可信的新版仓库，关闭正在进行的管理操作，确认用户目录和 CODEX_HOME 对应同一份安装。每次只选一组命令。核对预览中的 current、target、disable_auto 后才执行。WSL 用 python3。

| 目的 | 预览 | 执行 |
|---|---|---|
| 从 0.2.0 或 0.3.0 升级 | `python -B install.py upgrade` | `python -B install.py upgrade --apply` |
| 恢复上次副本 | `python -B install.py rollback` | `python -B install.py rollback --apply` |
| 卸载并保留状态 | `python -B install.py uninstall` | `python -B install.py uninstall --apply` |

只维护本仓库 releases.json 收录且源码指纹一致的安装。手改、未知版本、链接或同名冲突时停止，不强制覆盖。指纹用于识别安装内容，不能证明下载来源可信。升级和回滚只替换 Skill，保留用户策略、项目、锁、标题和分区。卸载会先关闭已启用的自动模式并移除完整专属块，保留其他指令。卸载后 rollback 恢复代码，自动模式需重新明确开启。

副本存放在 ~/.agents/backups/codex-session-manager/，previous 是上一次移出的副本，更早副本使用随机目录名，不自动清理。进程中断后先核对安装目录、previous、策略与指令块，确认无维护进程再处理 maintenance.lock。操作完成后新开聊天，运行诊断。不要跨主机复制个人状态或直接改数据库。
