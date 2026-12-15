# 接入外部 Agent

**先用虚构素材测试。** `command` 适配器会把阶段提示写到你选择的命令的标准输入。在线服务可能接收你的委托和生成内容，同时产生费用。只有你提供可信程序及配置后才会启动；Harness 不会替你登录、安装依赖或定位真实文件。已验证命令协议和模拟进程，未实测任何在线账号。

## 接口约定

- 运行一个全新进程，工作目录为空的临时目录。约定输入为 UTF-8，读取到 EOF。开头是阶段指令，后有“阶段数据（JSON）：”和对象，其中包含 `stage`、`outline_episodes`、`script_episodes`、`editor_feedback`、`input`。
- 标准输出只返回一个完整 JSON，不要代码围栏或前后解说。简报按 [brief.json](../example/brief.json) 返回对象；集纲返回 `{"beats":[…]}`；正文返回 `{"script":"# 剧名\\n…"}`，即把 Markdown 字符串编码成 JSON。日志写标准错误，不被保存；上限 2,000,000 字节，超时或非零退出均不推进。
- 程序和参数由操作者固定，工作材料**不插入参数**。进程没有 shell，Windows 的程序须为原生 `.exe`，不执行 `.cmd` 或 `.bat`。在工具授权和数据输出方面，这不是 OS 沙箱：程序可以做什么取决于你的配置和运行权限。
- 环境只转交 PATH 和系统、临时目录所需变量，以及 `env` 明确列出的变量名。不要把凭证写进 JSON、命令行、剧本或 `state.json`。仅在确认用途后传递所需变量。

例如把以下配置另存为 **仓库之外**的 `agent.json`，再替换路径：

```json
{
  "argv": ["/absolute/path/to/agent-adapter"],
  "env": [],
  "timeout_seconds": 300
}
```

使用 [Codex CLI 非交互模式](https://learn.chatgpt.com/docs/non-interactive-mode) 时，可尝试让 `argv` 使用 `["/absolute/path/to/codex", "exec", "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral", "-"]`；按实际平台替换为真实可执行文件路径，并检查本机 `codex exec --help`。已登录 CLI 如需访问自己的认证目录，可按官方要求显式转交 `HOME`（Windows 对应 `USERPROFILE`，若自行设定 `CODEX_HOME` 也按需转交）。请检查该 CLI 的用户配置、工具与网络权限；不要使用会绕开安全限制的参数。若服务返回额外格式，先让自己的适配器只输出约定 JSON 后再接入。

## 运行一部新剧

```sh
python -I -B -X utf8 harness.py start my-run --adapter command --request brief-request.txt --command-file agent.json
python -I -B -X utf8 harness.py step my-run --command-file agent.json
python -I -B -X utf8 harness.py status my-run
```

通过的产物才写入 `attempts` 并进入待审。批准需当前产物 SHA256，下一阶段从已批准内容装配上下文，不从原目录搜材料。如果稿子不好：

```sh
python -I -B -X utf8 harness.py revise my-run --feedback "让姐姐翻到裙摆有动作理由"
python -I -B -X utf8 harness.py step my-run --command-file agent.json
```

修改意见只用于下一次同阶段生成；历史草稿留档，不传给下一阶段。若真要改已批准的上游内容，请建立一个新运行。需要改变规则或更换执行命令时也新建运行，避免来源混淆。 `state.json` 和 `attempts` 都不是发布文件；哈希发现意外改动，不表示能防住能修改整个运行目录的本地进程。若机器在运行时异常退出，先确认没有子命令在运行，再移除该运行目录的 `step.lock`，用 `status` 继续。
