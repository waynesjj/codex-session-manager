# Codex Session Manager

为 Codex Desktop 的聊天起一个便于检索的名字，按任务进度整理侧边栏。v0.3.1 是默认手动调用的通用 Skill 内测版，支持 Windows 11，WSL2 为实验支持。仅依赖 Python 3.10+ 标准库和客户端已有的会话管理工具。

[组内试用指南](docs/pilot.md) · [问题反馈](docs/feedback.md) · [质量回归与盲测](docs/quality.md)

## 快速开始

1. 有仓库读取权限的成员克隆仓库，在根目录运行 `python -B install.py` 预览，确认后运行 `python -B install.py --apply`。WSL 用 python3。安装位置为 `~/.agents/skills/codex-session-manager`。遇到同名 Skill 或链接目录时停止，不覆盖。
2. 新开桌面聊天，输入 `$codex-session-manager 检查当前环境，先不修改`。确认客户端有会话列表、改名、分区移动工具。命令行只用于脚本检查，独立 CLI 会话不支持桌面管理。
3. 输入 `$codex-session-manager 初始化九分区，复用已有同名分区，缺失的列出来让我确认`。确认后通过桌面接口创建缺失分区。初始化会校验分区映射、创建独立个人基准，不会重排分区。已存在的历史窗口默认跳过，初始化窗口本身也属于历史窗口。
4. 另开一个有明确业务主题的聊天，输入 `$codex-session-manager 按当前任务命名并分区`。例如 `[APP] 商品搜索结果去重`。对未分区的历史窗口，可明确要求「接管当前聊天并规范重命名」。

安装不修改全局 AGENTS.md。无需后台进程。仅在用户明确授权启用自动模式时写入个人指令块。详见[三种模式与回退](docs/operations.md#模式切换)。

| 调用示例 | 结果 |
|---|---|
| `$codex-session-manager 切换到预览模式` | preview，仅给建议 |
| `$codex-session-manager 切换到手动模式` | manual，默认，明确要求后执行 |
| `$codex-session-manager 开启自动模式，允许追加个人会话管理指令块` | auto，在新聊天首次明确任务与阶段变化时尝试管理当前窗口 |
| `$codex-session-manager 关闭自动模式并移除专属指令块，恢复手动` | 保留其余指令、分区、标题和管理记录 |

首次安装只复制 Skill 文件。禁止同时安装同名插件和独立 Skill。升级、回滚和卸载使用仓库根目录的 [版本维护命令](docs/operations.md#版本维护)。

## 分区和保护

| 分区 | 适用情形 |
|---|---|
| ◐ 正在推进 | 开发、排查或返工 |
| ◇ 待决策 | 等待选择或批准 |
| ◎ 待验收与发布 | 交付、验证及发布 |
| ○ 待启动 | 已排计划 |
| ⊖ 已搁置 | 主动暂停或阻塞 |
| ✓ 已完成 | 用户明确确认整体结束 |
| ≡ 工程规范与技术参考 | 长期规范 |
| ⚙︎ 开发工具 | 工具维护 |
| ∞ 长期学习 | 学习记录 |

可用 `$codex-session-manager 只预览整理建议`。默认只查看元数据，不自动读取其他聊天正文。首次标题来源是启发式判断，可能无法区分同一轮内手动修改的标题。重要标题请明确要求保留。现有手动分区、置顶、归档和受保护项默认跳过。历史接管只接受当前未分区且无管理记录的窗口。

需要判断任务进度时，可以输入「$codex-session-manager 允许读取受管任务最近两轮请求和结论，先预览分区建议」。节选会进入当前模型上下文。默认不启用，敏感项目请使用元数据预览。移动前确认清单，证据不足时保留原位。详见[整理边界](docs/operations.md#主动整理)。

## 数据与兼容性

脚本使用客户端内部 SQLite 结构，只读查询。客户端升级后字段或分区名变化可能导致停止。初始化和用户明确授权的登记仅写入当前配置目录下独立的 `codex-session-manager/`。配置目录取 CODEX_HOME 或 ~/.codex，每个主机独立初始化。禁止共享数据库、个人策略或会话文件。脚本输出可能含标题、目录及聊天 ID，进入当前模型上下文。工具无自建网络服务，不能保证模型离线处理。详见 [运行与隐私说明](docs/operations.md)。

## 开发验证

[普通业务首轮输入、模拟桌面及恢复边界](docs/desktop-flow.md)

在仓库根目录执行以下命令。使用包含 v0.2.0 和 v0.3.0 标签的完整 Git 克隆。测试使用模拟数据库和临时用户目录，不要求真实桌面数据。可选设置环境变量 `CSM_TEST_CLI=1` 并将 Codex 可执行文件加入当前进程 PATH，额外验证本地 prompt-input 对自动指令的加载和移除。

```sh
python -X utf8 -B tests/quality.py check
python -B tests/bootstrap.py
python -B tests/profile.py
python -B tests/first_management.py
python -B tests/first_management.py --wsl
```

[版本记录](CHANGELOG.md) · 私有预览，未经许可请勿再分发。
