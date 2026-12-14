# AI Deal Hunter — Agentverse Hosted 部署手册（Fan 操作版）

部署方式：Agentverse **Hosted Agent**（云端常开，评审期 12-20~23 不用开电脑守着）。
代码文件在本目录：`agent.py`、`deals.py`、`matcher.py`、`nebius.py`（已本地验证可运行）。

## 第 0 步：注册 Agentverse（约 2 分钟）
1. 打开 https://agentverse.ai ，点 **Sign up**，用 Google 登录（fcj1501636782@gmail.com）。
2. 登录后停在 Agents 页面即可。

## 第 1 步：创建 Hosted Agent（约 5 分钟）
1. 左侧菜单点 **Agents** → 右上角 **+ Launch an Agent**。
2. 选择 **Hosted Agent**（不要选 Mailbox / Connect）。
3. 名字填：`AI Deal Hunter`，创建。

## 第 2 步：粘贴代码（约 5 分钟）
进入 agent 的 **Build** 标签页（代码编辑器）：
1. 编辑器里默认有一个 `agent.py`：全选删掉，把本目录 `agent.py` 的全部内容粘贴进去。
2. 点 **+ New File**，文件名 `deals.py`，粘贴本目录 `deals.py` 全部内容。
3. 同样新建 `matcher.py`、`nebius.py` 并粘贴对应内容。
4. 点 **Save**（或等自动保存提示）。

## 第 3 步：设置环境变量（约 2 分钟）
在 Build 页的 **Agent Settings** 面板里加：
- `DEALS_FEED_URL` = `https://raw.githubusercontent.com/Cheen99/ai-deal-hunter/main/deals.json`
  （仓库推送后生效；仓库还没推时 agent 会自动用内置种子数据，不影响先跑通。）
- `NEBIUS_API_KEY` / `NEBIUS_MODEL_ID`：Nebius 注册验证通过后再加（见下方 Nebius 说明），现在先不填。

## 第 4 步：启动并看日志
1. 点 **Start**。
2. 看编辑器下方终端日志：出现 agent 启动、无红色报错即可。有报错把日志截图发 Muse。
3. 确认 agent 状态为运行中（Active/Started）。

## 第 5 步：填写 Marketplace 资料（约 3 分钟）
在 agent 的 **Profile / Overview** 页：
- Handle：`@ai-deal-hunter`
- Overview（直接粘贴）：
  > AI Deal Hunter finds current deals, free trials and promo credits for mainstream AI tools (ChatGPT, Gemini, Claude, Cursor, Kiro, GLM…) and tells you which ones are actually worth claiming. Tell it which tools you use, your budget and your risk tolerance; it searches a twice-daily-verified dataset, cross-checks official terms against community reports, risk-tags every offer (low/medium/high with reasons), ranks them for your profile, and generates step-by-step claim checklists with deadlines and cancel-renewal reminders.
- Use-case examples（粘贴）：
  > 1. "I use Gemini and ChatGPT, free only, medium risk" → ranked, risk-tagged deals
  > 2. "checklist 1" → step-by-step claim instructions for the top deal
  > 3. "I pay for Cursor, up to $5, low risk" → only low-risk deals within budget
- Keywords：`AI deals, free trials, promo credits, ChatGPT, Gemini, Claude, Cursor, discounts, subscriptions`
- README 里加徽章行：
  `![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)` `![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)`

## 第 6 步：在 ASI:One 实测（约 3 分钟）
1. 回 Agentverse 该 agent 页，点 **Chat with Agent**（会打开 ASI:One）。
2. 依次发送 demo_script.md 里的 3 段对话，确认回复正常、checklist 能出。
3. 把 agent 地址（agent1q...）和实测截图发 Muse。

## Nebius 说明（Power-Up，待验证后再开）
- Nebius Power-Up 要求真实调用 Token Factory 并在回复里显示真实徽章（模型名/延迟/tok/s），代码已接好（nebius.py），填上 `NEBIUS_API_KEY` 和控制台确认的 active 模型 ID `NEBIUS_MODEL_ID` 后自动生效；不填则走规则引擎，照常可用。
- 前置风险：Token Factory 注册强制绑银行卡，且有报告称中国/香港不在账单国家列表。先注册验证能绑卡建 Key，验证不过就放弃 Nebius Power-Up（主赛道不受影响），不要伪造徽章。
- 费用：比赛周用量约 $1 量级，自付；赛后记得在 Nebius 后台解绑或调低自动扣费阈值。

## 出问题怎么办
- 启动报错：截图日志发 Muse，多半是文件粘贴漏了或文件名不对。
- ASI:One 搜不到：确认 agent 是 Started 状态、Profile 已保存、handle 已填；等几分钟再试。
- 兜底方案：同一套代码可改走 Mailbox 模式跑在云服务器上（Muse 负责），Hosted 实在跑不通时启用。
