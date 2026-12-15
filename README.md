# Short Drama Agent Harness

一个面向中文竖屏短剧的、可以停下和继续的 Agent 工作流：**简报 → 分集 → 正文 → 交稿包**。每段只看需要的材料，先检查输出，再由编辑批准。写坏一场不必重跑整季。

> 新娘挤不进婚纱，经理开价两千。改衣摊的陶师傅只拨了三声暗扣。新娘终于坐下，水杯打翻。姐姐掀起裙摆，看见自己的名字。

[前三集正文](example/script.md) · [十集接力表](example/beats.json) · [这场戏怎么改](example/rewrite.md) · [编剧执行手册](docs/workflow.md)

## 两分钟走一轮

需要 Python 3.10+，只用标准库。Windows 若只有启动器，用 `py -3` 替代 `python`。在能看到 `harness.py` 的目录执行：

```sh
python -I -B -X utf8 harness.py start demo-run --adapter fixture
python -I -B -X utf8 harness.py step demo-run
```

打开输出中指向的 `demo-run/attempts/…` 文件，查看内容和人工检查项。**读完再批准**，把命令里的 `SHA256_FROM_STATUS` 换成该产物显示的完整 SHA256：

```sh
python -I -B -X utf8 harness.py approve demo-run --sha256 SHA256_FROM_STATUS
python -I -B -X utf8 harness.py step demo-run
```

第二阶段是十集集纲，第三阶段是前三集正文。同样分别读稿、批准，全部批准后导出：

```sh
python -I -B -X utf8 harness.py export demo-run --out demo-delivery
```

这是固定示例模式，不会调用模型，也不需要账号或网络。预期导出《今天我穿白衬衫》：集纲 10、正文 3、4 场、38 句对白，对应 `outline.md`、`script.md` 与 `review.md`。任何时候都可以关掉终端；重开后用 `harness.py status demo-run` 看下一步。运行目录和输出目录首次创建时须不存在。

只有剧本、不需要生成？用单独的 `drama.py` 做检查：

```sh
python -I -B -X utf8 drama.py init my-story
python -I -B -X utf8 drama.py check my-story
```

填满模板再检查。比如把示例正文第三集最后一句的“林喜（收紧”改成“陌生人（收紧”，程序会定位到第 3 集、第 2 场的对应行。

## 用自己的 Agent 和题材

[配置可信外部 Agent 命令](docs/agents.md)，把自己的委托放进 UTF-8 文本。Harness 根据阶段生成提示，调用你指定的进程，再验收返回的 JSON。本项目不捆绑模型、账号、私稿、原始 Obsidian 数据或 Hermes Studio 安装器。

| 阶段 | 送给 Agent 的创作材料 | 生成后要过的关 |
|---|---|---|
| 简报 | 你的委托 | 人物、地点、主线及限制齐全，编辑检查“一句话能否听懂” |
| 分集 | 已批准简报 | 集数和编号连续，检查重复尾钩，每集有人审 |
| 正文 | 已批准简报、要写的集纲及最多一集接续 | 集标题、可拍动作、角色、台词格式；编辑补盲读、表演和道具检查 |

产物无效不推进。每个有效产物带独立 SHA256，编辑可批准具体版本，或者给当前阶段写修改意见。机器标记不等于行业合规、市场验证或过稿。

## 验证与参与

```sh
python -I -B -X utf8 -m unittest discover -s tests -v
```

首版已在 Windows Python 3.14.7 跑过命令、洁净解包和回归测试。外部命令接口用本地测试适配器验证过；Codex CLI 示例采用官方文档语法，未用真实账号联调。没有宣称已支持宿主插件安装或托管 CI。

[贡献方式](CONTRIBUTING.md) · [安全边界](SECURITY.md) · [输入格式](docs/format.md) · [版本记录](CHANGELOG.md) · [许可](LICENSE)

Independent community project, not an official Hermes, DeepSeek, or OpenAI integration. Script templates, source and fictional examples included here are licensed under Apache-2.0. This does not cover any external service, model, brand or private production material.
