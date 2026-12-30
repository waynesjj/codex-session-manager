# Codex Session Manager

为 Codex Desktop 的新聊天自动起名，按任务进度整理侧边栏。当前试用版 **v0.3.1**，推荐 Windows 11 个人版，WSL2 为实验支持。

## 第一次使用

在 **Codex Desktop** 新开一个聊天，把下面两行一起发给 Codex。无需手动下载、运行命令或编辑配置。

```text
https://github.com/waynesjj/codex-session-manager
帮我安装并启用这个工具
```

准备好本机 Git 和 Python 3.10+。公开仓库可通过 HTTPS 直接克隆，无需申请协作者权限。Codex 会先检查环境，再安装和核对分区。首次启用时，请核对它列出的缺失分区和个人全局指令变更，**同意后回复一次确认**即可继续。客户端可能另行请求网络或目录写入权限。不要在聊天中发送密码或令牌。

**安装后新开聊天试用**，例如发送「商品列表翻到第二页会重复显示上一页的商品，帮我定位原因。」观察标题是否体现商品翻页重复、聊天是否进入「◐ 正在推进」。安装聊天和历史聊天默认保留原样。项目简称可以以后再配。

**想关闭自动管理**，发送 `$codex-session-manager 关闭自动模式，允许移除专属指令块并恢复手动模式`。其他个人指令和已有聊天保持不变。

[首次使用与验收指南](docs/pilot.md) · [问题反馈](docs/feedback.md) · [质量回归与盲测](docs/quality.md)

## 给 Codex 的安装与启用流程

当用户明确要求安装并启用本仓库时，在当前聊天中依次完成以下步骤。只询问需要本人决定的事项，避免让用户转录命令、路径和分区 ID。仅请求查看或评估仓库时不要安装。以下以 Windows 命令为例，WSL 用 `python3`，每次只处理当前个人桌面主机。

### 1. 检查环境并获取固定版本

- 核实当前个人配置目录（`CODEX_HOME` 或 `~/.codex`）、目标主机和桌面工具。需要 `codex_app.list_threads`、`set_thread_title`、`move_thread_to_sidebar_section`。只有补建分区时才需要 `create_sidebar_section`。独立 CLI 不能完成桌面初始化。
- 检查 Git、Python 3.10+ 和公开仓库的 HTTPS 连接。若无法读取，先核对地址与网络连接。不要索取凭据。不要改动其他账户、受管配置、业务项目或其他主机。
- **只保留一份源码，安装固定使用 v0.3.1。** 如果为阅读 README 已经克隆了本仓库，直接复用那一份，跳过下面的 clone。先读完并记住本页后续步骤，切到标签后本地 README 会变成旧版。需要重读时可用切换前记下的默认分支提交执行 `git show <提交>:README.md`。
- 仅当通过网页等方式读取本页且没有本地副本时，在业务项目外的空闲个人工具目录执行一次：

```sh
git clone --branch v0.3.1 --single-branch https://github.com/waynesjj/codex-session-manager.git codex-session-manager
```

进入刚才选定的唯一仓库根目录。核对 origin 属于本页仓库，工作区干净，记录当前提交，再检查标签：

```sh
git remote get-url origin
git status --porcelain
git rev-parse HEAD
git rev-parse --verify "refs/tags/v0.3.1^{commit}"
```

标签缺失时只在原目录运行 `git fetch origin tag v0.3.1` 并重新核验，不再克隆。标签必须指向 `bd639d3b203074f051e3fea76bc59df7d3739644`。如 HEAD 已是该提交，跳过切换。否则仅对本轮新克隆且干净的专用副本执行：

```sh
git switch --detach refs/tags/v0.3.1
```

再次核对 HEAD 与上述提交完全一致、工作区干净且 `VERSION` 为 `0.3.1` 后，再从此目录安装。遇到用户原有仓库需要切换版本时先征得同意。来源、标签或工作区异常时停止，不重置、清理、强制切换或另建副本。保留这份仓库供维护；下方安装的 Skill 运行文件应与源码分开。

### 2. 安装或续做

先检查 `~/.agents/skills`、`~/.codex/skills`、当前配置目录的 `skills` 和已启用插件中是否存在同名项。仅全新安装时在仓库根目录执行预览，确认目标正确后应用。

```sh
python -X utf8 -B install.py
python -X utf8 -B install.py --apply
```

安装位置为 `~/.agents/skills/codex-session-manager`。在已核验的仓库根目录执行下列只读检查，输出应为 True。已安装时先做该检查，只有确认为同版独立副本才能跳过安装并继续。

```sh
python -X utf8 -B -c "import install,json; from pathlib import Path; p=Path.home()/'.agents'/'skills'/install.NAME; print(json.loads(Path('releases.json').read_text())[install.fingerprint(p)]=='0.3.1')"
```

遇到重复安装、链接、手改、旧版或指纹不符，停止覆盖并报告冲突。需要升级时参阅[版本维护](docs/operations.md#版本维护)。成功后直接读取已安装目录的 `SKILL.md`，从该目录执行后续脚本，技能列表尚未刷新也可继续。

### 3. 诊断和统一确认

运行 `python -X utf8 -B scripts/doctor.py` 和 `python -X utf8 -B scripts/initialize.py`。首次出现 `policy: initialize` 和 `not initialized` 属于预期。核对 hostId、工具以及诊断状态，异常时停止。只通过桌面接口获取自定义分区元数据，不读取聊天正文或调整任何聊天。

将 `list_threads` 中全部自定义分区精简为仅含 `sectionId` 和 `name` 的 JSON 数组，以 UTF-8 标准输入传给 `python -X utf8 -B scripts/initialize.py --plan`。保留真实 ID 和完整名称（含图标），不要猜测、按序号推算或保存完整聊天列表。

汇总展示 reuse 和 missing。如尚未获得明确许可，把需要的决定合并为一次确认，已授权或已完成的部分不重复询问。例如：

> 将复用已有分区，补建以下缺失分区（列出实际名称），并在当前个人 CODEX_HOME 的 AGENTS.md 追加本工具的专属指令块，让新聊天自动命名和分区。保留其他指令和历史聊天。是否同意初始化并开启自动模式？

没有缺失时省略补建请求。用户只同意部分操作时按授权范围执行。README 中的示例不代表用户已经同意。已有策略时先查 `scripts/mode.py`，保留原有项目映射和基准，已就绪且为 auto 时直接验收。

### 4. 初始化九分区

按[分区模板](plugins/codex-session-manager/skills/codex-session-manager/templates/sections.json)复用完全同名项。在授权范围内，对每个缺失项先重新列取确认，再用 `create_sidebar_section` 逐个创建。保留其他分区和已有顺序。发现重名、近似名称可能重复、映射漂移或工具回查不一致时停止相关写入，说明冲突。

重新获取实际列表并复跑 `--plan`。仅当九项全部匹配且 missing 为空时，将九项真实 `sectionId`、`name` 数组经 UTF-8 标准输入传给 `python -X utf8 -B scripts/initialize.py --apply`。首次默认跳过可选项目映射；已初始化且映射一致时跳过写入。不要重建策略、重置保护起点或手改数据库。

### 5. 开启自动模式并回查

先预览，确认本轮用户已同意专属指令块变更且预览无冲突，再执行带 `--apply` 的命令。只用脚本维护指令块，遇到链接、覆盖文件或现有指令冲突时保留原件。

```sh
python -X utf8 -B scripts/mode.py auto
python -X utf8 -B scripts/mode.py auto --apply
```

最后分别执行以下只读命令，并重新核对桌面分区。不要为验收自动创建新聊天。

```sh
python -X utf8 -B scripts/initialize.py
python -X utf8 -B scripts/mode.py
python -X utf8 -B scripts/doctor.py
```

简要报告安装版本、复用和新增数量、九项映射、`ready`、`auto` 及 `automatic_instructions: ok` 是否逐项成立。告知新聊天试用和关闭方式。配置检查通过不等于模型已实际触发。若中断，说明已完成步骤、未完成项和最小恢复动作。再次收到安装请求时从检查现状开始，不重复补建或丢弃用户配置。

## 日常使用

首次安装默认 manual。经用户同意开启 auto 后，新聊天生效。详见[三种模式与回退](docs/operations.md#模式切换)。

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

[版本记录](CHANGELOG.md) · 未经许可请勿再分发。
