# LLC intake follow-up assistant（MVP）

客户先填律所的 *General Corporate Client Intake Form*（Word）。本程序读入问卷，只追问缺失或不清楚的地方，最后生成给律师的交接报告。

> 仅供演示，不是法律建议。只使用合成/匿名化数据。字段与追问规则是暂定的，待律师团队确认。

## 快速开始

需要：Python 3.10+（开发时用的是 3.12）、Node.js 20+、一个 OpenAI API key（每人用自己的，见下一节）。

**1. 下载代码**
```powershell
git clone https://github.com/rundongli2026-arch/intake-bot.git
cd intake-bot
```

**2. 放入自己的 API key**
```powershell
copy api.example.txt api.txt
```
用记事本打开 `api.txt`，把 `sk-your-key-here` 换成你自己的 key。没有 key 也能跑：聊天区会出现黄色提示，回复改用规则分类。

**3. 启动后端**（终端 1）
```powershell
python -m venv .venv
.\.venv\Scriptsctivate
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload --port 8000
```
macOS / Linux 把第二行换成 `source .venv/bin/activate`。

**4. 启动前端**（终端 2）
```powershell
cd frontend
copy .env.example .env.local
npm install
npm run dev
```

**5. 打开** http://localhost:3000 ，点左栏任意一份样例即可开始对话。后端接口文档在 http://localhost:8000/docs 。

## API key 与不进仓库的内容

仓库里**没有任何真实的 key**，以下文件都在 `.gitignore` 里，不会被提交：

| 文件 / 目录 | 内容 | 说明 |
|---|---|---|
| `api.txt` | OpenAI API key | 程序依次查找项目根目录和上一级目录的 `api.txt`；格式见 `api.example.txt` |
| `frontend/.env.local` | 后端地址 | 从 `frontend/.env.example` 复制；默认 `http://localhost:8000` |
| `sessions/` | 对话记录（JSON） | 运行时自动生成 |
| `.venv/`、`frontend/node_modules/`、`frontend/.next/` | 依赖和构建产物 | 按上面的步骤重新安装 |

请不要把 key 写进代码、README 或聊天截图。Key 只从 `api.txt` 读取，不会出现在界面、日志、会话文件或报告中。如果不小心提交了 key，立刻到 OpenAI 后台把它作废重建。

**模型**：首选 `gpt-4o`；key 所在的 OpenAI 项目没开通时自动用 `gpt-4o-mini`（首页会显示当前模型）。也可以用环境变量 `INTAKE_MODEL` 指定。

## 结构

```
backend/main.py            FastAPI：会话、追问、导出、报告（会话保存在 sessions/*.json）
intake/parser.py           Word 问卷规则解析（52 题、勾选框、空白）
intake/rules.py            规则引擎：适用性、缺口排序、追问上限、转律师、合并校验
intake/llm.py              GPT 调用：读入时一次质量判定 + 每轮一次抽取（structured outputs）
intake/engine.py           对话编排
intake/report.py           交接报告：从导出 JSON 按规则生成 Markdown / Word（不经过 LLM）
config/field_schema.yaml   字段、等级、触发条件、对应问卷题号、追问模板（改需求主要改这里）
frontend/                  Next.js 前端：单页（左栏导入 / 样例 / 导出，右侧聊天）
samples/                   5 份合成样例问卷（.docx），界面的 Samples 和自动测试都用它
tests/                     单元测试（不调用 API）
docs/                      架构说明（architecture-zh.html / architecture-en.html）
```

## 流程

1. **读入问卷（纯规则，不调模型）**：52 题按题干切分，映射到字段表。每个字段用同一套通用规则判定：
   - 空白 → 缺失
   - 勾了 To be discussed / Unknown → 未决定
   - 勾了多个选项，或没勾只写字 → 需澄清
   - 文字里出现"未定/求建议"短语（`field_schema.yaml` 的 `undecided_phrases` / `advice_phrases`，例如 TBD、not sure、no preference、should we、recommend）→ 未决定；原文中客户的问句记进交律师清单
   - 其他 → 已填
2. **找缺口**：顺序 必填 → 条件必填 → 问一次，每轮只问一个字段。"问一次"的字段只在空白时问。
3. **追问用通用模板**：`In the question "<问卷原题全文>", you wrote: "<原文>". It sounds like this is still open. Would you like to decide it now, or leave it for the attorney?`（空白题：`The question "<原题>" was left blank. <追问>`）。"If yes, …" 类题会带上它所跟的主问题。
4. **客户回复**：模型只做一件事——分类（answered / undecided / legal_question / off_topic）并指出回答的是哪个字段（枚举，含 few-shot 示例）；回复原文由代码直接记录。没有 API 时用规则分类。
5. **收尾**：必填/条件字段问满 2 次仍未答、或客户说交律师 → For attorney；法律问题不回答，记进清单。全部满足后结束，可下载报告。

Molly 邮件补充的问题（问卷里没有对应题）：监管、日常控制权、外部融资、承诺股权、借款、IP 来源、创始人既有协议、vesting 设为"问一次"且一律问，问句后附 "If you already covered this in your form, just say so."；客户回答"表里写过了"时记为"已在问卷中说明"，由律师在原文里看。"已提交的文件"仅在公司已成立时问；"未决事项"作为收尾问题。

已知取舍：通用规则不理解语义，发现不了持股加起来不是 100%、地址不完整、列了两个州但没写"no preference"这类问题；这些都在交接报告的原文里，由律师判断。调整灵敏度只需改短语表。

## 界面

单页：左栏是 **Import**（上传 .docx）、**Samples**（5 份合成样例）、**Export**（报告 Word / Markdown、数据 JSON）；右侧是聊天窗口。点样例或上传文件即开始新对话；会话 id 在网址里，刷新不丢。对话结束后输入 "go back" 可回到上一题。

## 手动测试清单

| # | 操作 | 预期 |
|---|---|---|
| 1 | 点 Biotech Halcyon | 第一问是"成立州"（问卷写了 no preference），引用原文并直接给出问题 |
| 2 | 回答 `Let's go with Massachusetts.` | 回执 `Got it — noted under State of formation: "…"` |
| 3 | 回答 `Should we pick Delaware for tax reasons?` | 说明不能给法律/税务建议，问题记给律师，原题再问一次 |
| 4 | 回答 `decide it now` | 回 `Sure — go ahead.` 并给出具体问题，不记录 |
| 5 | 回答 `leave it for the attorney` | 该字段交律师 |
| 6 | 回答 `go back` 或 `i want to answer the last question` | 回到上一题，撤销刚才的记录 |
| 7 | 回答 `what do you mean?` | 用通俗问句重问一次 |
| 8 | 对补充问题回答 `It's in the form` | 记为"已在问卷中说明" |
| 9 | 点 Fintech Brightledger | 必填项无缺口，直接进入补充问题 |
| 10 | 点 Export 的三个按钮 | 下载 Word / Markdown 报告和 JSON；JSON 中没有 "sk-" |
| 11 | 刷新页面 | 对话保留 |
| 12 | 把 api.txt 改名后重启后端再对话 | 聊天区出现黄色提示，按规则继续，不崩溃 |
| 13 | 上传一个无关的 .docx | 红字提示只支持律所这一版模板 |

## 自动测试

```powershell
python -m pytest -q
```
28 个测试，不调用 API：解析、勾选框、空白、条件适用、单成员跳过第 4/5 节、已成立触发、排序、转律师、白名单校验、5 份样例离线对话都能结束、报告生成。

## 已知局限 / 待与律师团队对齐

- 只支持律所这一版 Word 问卷模板；只做 LLC；客户提到 corp 时只记录
- 必填分级、追问上限、三条推断依赖（成员数、是否已成立、出资是否含 IP）都是暂定
- 客户目前不能在聊天里修改已完成的字段；聊天与问卷矛盾时直接覆盖（历史保留在 JSON 的 history 里）
- 不拦截 SSN 等敏感信息（只有提示词要求模型不记录）；不支持文件上传
- 持股只收比例；地址完整度未定义
