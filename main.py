# === 飞书股票机器人 - FastAPI 主入口 ===
# 支持本地运行（uvicorn）和腾讯云 SCF 部署
import os
import json
import logging
from fastapi import FastAPI, Request, Response

# 配置日志
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("feishu-bot")

app = FastAPI(title="Feishu Stock Bot")

# 导入各模块
from lark_handler import parse_feishu_event, reply_text_split, get_tenant_access_token
from message_parser import handle_command


@app.get("/")
async def root():
    return {"status": "ok", "service": "feishu-stock-bot"}


@app.post("/webhook")
async def webhook(request: Request):
    """
    飞书事件订阅 Webhook 入口。
    处理：
      1. URL 验证（type=url_verification）
      2. 消息接收（im.message.receive_v1）
    """
    body = await request.json()
    log.info(f"收到事件: {json.dumps(body, ensure_ascii=False)[:200]}")

    # ---- URL 验证（首次配置事件订阅时）----
    if body.get("type") == "url_verification":
        challenge = body.get("challenge", "")
        log.info(f"URL 验证 challenge: {challenge[:20]}")
        return {"challenge": challenge}

    # ---- 解析事件 ----
    parsed = parse_feishu_event(body)
    ptype = parsed.get("type")

    if ptype == "challenge":
        return {"challenge": parsed["challenge"]}
    if ptype == "ignore":
        log.info(f"忽略事件: {parsed.get('reason')}")
        return {"status": "ignored"}
    if ptype == "error":
        log.error(f"事件解析错误: {parsed.get('reason')}")
        return {"status": "error", "msg": parsed.get("reason")}
    if ptype != "message":
        return {"status": "ignored"}

    text = parsed.get("text", "")
    message_id = parsed.get("message_id", "")
    log.info(f"收到消息: '{text}' (msg_id={message_id[:10]}...)")

    if not text or not message_id:
        return {"status": "ignored"}

    # ---- 生成回复 ----
    reply_text = handle_command(text)
    log.info(f"回复内容({len(reply_text)}字): {reply_text[:80]}...")

    # ---- 发送回复 ----
    ok = reply_text_split(message_id, reply_text)
    if ok:
        log.info("回复成功")
    else:
        log.error("回复失败")

    return {"status": "ok"}


# ===== SCF 云函数入口（兼容腾讯云 SCF）=====
def main_handler(event, context):
    """
    腾讯云 SCF 入口函数。
    event 格式（API 网关触发器）:
    {
      "httpMethod": "POST",
      "path": "/webhook",
      "headers": {...},
      "body": "{...}"
    }
    """
    import io, sys
    from starlette.testclient import TestClient
    client = TestClient(app)

    method = event.get("httpMethod", "GET")
    path = event.get("path", "/")
    headers = event.get("headers", {})
    body = event.get("body", "")

    # 重构为 HTTP 请求
    if isinstance(body, str):
        body_bytes = body.encode("utf-8")
    else:
        body_bytes = json.dumps(body).encode("utf-8")

    # 用 TestClient 转发给 FastAPI
    response = client.request(
        method=method,
        url=path,
        headers=headers,
        content=body_bytes,
    )
    return {
        "isBase64Encoded": False,
        "statusCode": response.status_code,
        "headers": dict(response.headers),
        "body": response.text,
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    log.info(f"启动服务: http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)
