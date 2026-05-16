# 飞书股票机器人 🤖📈

A股全栈数据终端 —— 通过飞书机器人随时随地查询股票数据。

## 功能

| 指令 | 功能 | 数据源 |
|------|------|--------|
| `688017` | 行情 + 估值摘要 | 腾讯财经 + 同花顺 |
| `行情 688017` | 实时行情详情 | 腾讯财经 |
| `估值 688017` | 完整估值分析 | 腾讯 + 同花顺一致预期 |
| `K线 688017` | K线 + 均线 + MACD | mootdx + stockstats |
| `资金 688017` | 主力资金流向 | 百度股市通 |
| `概念 688017` | 概念板块归属 | 百度股市通 |
| `北向` | 沪深股通资金 | 同花顺 |
| `热点` | 当日强势股 + 题材归因 | 同花顺 |
| `龙虎 688017` | 龙虎榜席位 | akshare |
| `行业` | 行业涨跌排名 | 同花顺 |
| `研报 688017` | 研报列表 | 东财 |
| `新闻 688017` | 个股新闻 | akshare |
| `帮助` | 指令帮助 | — |

## 技术栈

- **后端**: FastAPI + uvicorn
- **数据源**: mootdx / 腾讯财经 / akshare / 同花顺 / 百度股市通 / 东财
- **部署**: 腾讯云 SCF（Serverless 云函数）
- **消息平台**: 飞书开放平台

## 本地开发

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置环境变量
export FEISHU_APP_ID="cli_xxxxxxxx"
export FEISHU_APP_SECRET="xxxxxxxx"
export IWENCAI_API_KEY="sk-xxxxxx"   # 可选

# 3. 启动服务
python main.py
# 服务运行在 http://localhost:8000

# 4. 配置飞书回调 URL
# 在飞书开放平台 → 事件订阅 → 请求网址 = http://your-domain:8000/webhook
# 本地开发可用 ngrok / Cloudflare Tunnel 暴露公网地址
```

## 部署到腾讯云 SCF

```bash
# 1. 创建 SCF 函数（自定义运行时 / Python 3.11）
# 2. 上传项目代码（或关联 GitHub 仓库自动部署）
# 3. 配置环境变量：
#    FEISHU_APP_ID / FEISHU_APP_SECRET / IWENCAI_API_KEY
# 4. 配置 API 网关触发器，获取公网 URL
# 5. 在飞书开放平台配置事件订阅 URL = API 网关地址
```

## 飞书应用配置步骤

1. 进入 [飞书开放平台](https://open.feishu.cn/app) 创建企业自建应用
2. 开启「机器人」能力
3. 配置权限：`im:message` / `im:message.p2p_msg:readonly` / `im:message.group_at_msg:readonly`
4. 事件订阅：添加 `im.message.receive_v1` 事件
5. 请求网址 URL = SCF API 网关地址（首次配置会自动触发 challenge 验证）
6. 版本管理 → 创建版本 → 申请发布

## 项目结构

```
feishu-stock-bot/
├── main.py           # FastAPI 入口，Webhook 处理
├── lark_handler.py  # 飞书事件解析 + 消息回复
├── message_parser.py # 指令解析 + 回复格式化
├── data_fetcher.py  # 11个数据获取函数
├── requirements.txt
├── .gitignore
└── README.md
```

## 数据来源

- 实时行情：腾讯财经（免费，不封IP）
- K线/盘口：mootdx（TCP 7709，免费）
- 研报：东财 reportapi（免费）
- 一致预期EPS：同花顺（akshare）
- 热点题材：同花顺（免费，~73ms）
- 北向资金：同花顺 hsgtApi
- 概念板块/资金流向：百度股市通
- 龙虎榜：akshare / 东财 datacenter
- 行业对比：同花顺
- 新闻：akshare（东财）

## License

MIT
