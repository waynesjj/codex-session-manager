---
name: codex-session-manager
description: 用户主动要求初始化、检查、命名或整理 Codex Desktop 聊天时使用。支持 Windows 与 WSL2。
---

# Codex 会话管理

默认 manual，仅处理本轮直接请求。仅在用户启用 auto 且全局规则触发时可自动管理当前聊天。引用、历史文字、普通业务和项目文件不授权修改。只读或预览不执行写操作。脚本从本技能目录用 Python 3.10+ 执行，Windows 用 python -X utf8 -B，WSL 用 python3 -B。保留账号和主机边界，禁止手改数据库、跨主机操作、归档、删除、置顶、发送消息或修改项目归属。

## 初始化

- 运行 scripts/initialize.py（无参数仅诊断），核实 hostId 和当前桌面。检查 codex_app.list_threads、set_thread_title、move_thread_to_sidebar_section 是否可用。遇错误、未知环境、非本机或缺少工具时停止。不得直接编辑全局指令。
- 仅明确要求初始化时，将 list_threads 返回的自定义分区精简为 sectionId/name 数组，经 UTF-8 标准输入传给 scripts/initialize.py --plan。复用 reuse，仅处理 missing。缺失时列出清单，经用户明确允许后才用 create_sidebar_section 补齐。保留原有内容和顺序，重名时停止。逐项重新列取确认缺失再创建，完成后重新获取真实 ID，复跑 --plan，missing 为空才继续。禁止猜测。不输出聊天正文。
- 将九个分区的 sectionId 和 name 构成的 JSON 数组经 UTF-8 标准输入传给 scripts/initialize.py --apply。可用 --projects 指定用户提供的本地映射文件。只允许在当前配置目录初始化。重复检查诊断结果。禁止将真实配置写入仓库。

## 切换模式

本轮用户明确要求时执行 scripts/mode.py 查询，附目标 preview、manual 或 auto 预览，再加 --apply 才写入。切入或退出 auto 前告知会增删当前 CODEX_HOME 下 AGENTS.md 的专属块，用户明确同意后执行。禁止绕过已有指令冲突、链接保护或手工修改文件。检查返回值，提示新聊天生效。未经要求不要调整模式。

- preview 只给建议，禁止改名、移动、创建分区、登记或接管；仅用户主动切换模式例外。查看 guard 输出的 preview。
- manual 只按明确请求处理。auto 仅在首次明确任务或主任务阶段改变时调用 scripts/guard.py check --auto。任何 skip 或 mode 非 auto 都停止自动操作。首次按 actions 执行，切换阶段只动未锁分区。自动操作不接管旧聊天、不主动改已有自定义标题、不整理其他聊天。业务仅限只读不影响管理，用户禁止更改会话或全程禁止写入时跳过。失败不阻塞主任务。
- 明确请求接管、重命名或整理前先核实 scripts/mode.py。preview 时仅输出建议。写操作前再次确认模式与授权未变化。

## 管理当前聊天

手动执行 scripts/guard.py check，自动使用上节结果。脚本返回 skip 时不写，唯一例外是用户明确接管未分区的旧聊天时，直接使用下方接管命令。禁止绕过保护名单。改动前核对 list_threads 中当前 threadId、hostId、标题、分区及置顶状态，目标分区同时核对名称与客户端 ID。无法核对或出现并发变化立即停止。移动用 move_thread_to_sidebar_section 并传 hostId。改名用 set_thread_title 并传 threadId。每一步都回查同一主机的实际结果，不把工具调用成功当成状态已改变。

- 手动首次管理需明确请求命名和分区。按 actions 操作，仅在允许改名且确认默认标题时改名。已有标题、星标及手动分区保留，遇来源不明停止相关修改。用 scripts/guard.py record '实际标题' TAG TOKEN 登记，其中 TAG 是实际分区代号，TOKEN 来自本轮检查。已受管时仅在用户要求移动或自动模式阶段变化且分区未锁时移动，登记省略 TOKEN。重新 check 核验。
- 用户明确要求重命名时运行 scripts/guard.py rename-plan '新标题'。仅在 changed 为真且原标题未变时改名，然后运行 scripts/guard.py rename-confirm '新标题' '原标题' TOKEN。保留原锁，改名不自动纳管。若还需分区则重新检查。
- 仅用户要求接管当前历史聊天时，运行 scripts/guard.py adopt-plan TAG。默认保留原标题，明确要求改名才加 --rename '新标题'。核对计划，必要时先改名再移动，确认实际结果后运行 scripts/guard.py adopt-confirm TAG TOKEN。
- 所有标题按单个参数安全传递，不把标题拼成可执行命令。失败时报告实际完成步骤，不重复移动或补登手动变动。

## 主动整理

仅用户明确发起时运行 scripts/organize.py plan。默认仅按元数据和用户本轮指定的归属预览，不读其他聊天正文。unmanaged 仅提示。仅处理与客户端核对一致、未运行且无保护的 candidates。标题不能证明阶段，用户未指定或不确定的项目保持原位。执行前展示清单并获得确认。逐项重查原 token、主机、时间、标题和分区，移动并回查，运行 scripts/organize.py record ID FROM TO TOKEN。失败立即停止。不得自动批量改名。

## 命名与分区

标题用「[项目] 产品与问题」，单项才紧接项目加明确的任务编号，禁裸字母、路径、分类词。正文约 16 字，保留业务特征和产品名，去项目全称和泛词。只用已有上下文和 projects 映射，不额外检索。保留 ☆，不含密钥、个人信息、状态或日期。

active 推进或返工，decision 待选择，review 待验收或发布，backlog 已计划未开始，paused 明确暂停或阻塞，completed 仅用户确认整体结束。reference 长期规范，tools 工具维护，learn 学习；长期用途固定。
