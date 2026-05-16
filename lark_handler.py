# === 飞书股票机器人 - 飞书消息处理 ===
import os
import json
import re
import requests
from datetime import datetime

# 从环境变量读取飞书凭证
APP_ID = os.environ.get("FEISHU_APP_ID", "")
APP_SECRET = os.environ.get("FEISHU_APP_SECRET", "")
LARK_HOST = "https://open.feishu.cn/open-apis"

# ===== 获取 Tenant Access Token =====
_token_cache = {"token": None, "expire": 0}

def get_tenant_access_token() -> str:
    """获取 tenant_access_token，带简单内存缓存"""
    now = int(datetime.now().timestamp())
    if _token_cache["token"] and _token_cache["expire"] > now + 300:
        return _token_cache["token"]
    url = f"{LARK_HOST}/auth/v3/tenant_access_token/internal"
    payload = {"app_id": APP_ID, "app_secret": APP_SECRET}
    r = requests.post(url, json=payload, timeout=10)
    d = r.json()
    if d.get("code") != 0:
        raise RuntimeError(f"获取token失败: {d}")
    _token_cache["token"] = d["tenant_access_token"]
    _token_cache["expire"] = now + int(d.get("expire", 7200))
    return _token_cache["token"]


# ===== 回复消息 =====
def reply_text(message_id: str, content: str) -> bool:
    """
    通过飞书 API 回复文本消息。
    message_id: 收到的消息ID（用于回复）
    content: 纯文本消息内容（自动截断至4000字）
    """
    token = get_tenant_access_token()
    url = f"{LARK_HOST}/im/v1/messages/{message_id}/reply"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=utf-8",
    }
    # 飞书单条文本消息限制 4000 字符，截断
    safe = content[:3997] + "…" if len(content) > 4000 else content
    payload = {
        "msg_type": "text",
        "content": json.dumps({"text": safe}, ensure_ascii=False),
    }
    r = requests.post(url, headers=headers, json=payload, timeout=15)
    d = r.json()
    if d.get("code") != 0:
        print(f"[飞书回复失败] code={d.get('code')} msg={d.get('msg')}")
        return False
    return True


def reply_text_split(message_id: str, content: str, max_len: int = 3900) -> bool:
    """
    超长消息自动拆成多条发送。
    """
    if len(content) <= max_len:
        return reply_text(message_id, content)
    parts = []
    while content:
        # 尝试在换行符处截断
        if len(content) <= max_len:
            parts.append(content)
            break
        cut = content[:max_len].rfind("\n")
        if cut < 100:
            cut = max_len
        parts.append(content[:cut])
        content = content[cut:].lstrip("\n")
    ok = True
    for p in parts[:3]:  # 最多发3条
        ok = reply_text(message_id, p) and ok
    return ok


# ===== 解析飞书事件 =====
def parse_feishu_event(body: dict) -> dict:
    """
    解析飞书回调事件，返回 {need_reply, message_id, text, chat_type, sender_id}
    """
    # Challenge 验证（首次配置事件订阅URL时触发）
    if body.get("type") == "url_verification":
        return {
            "type": "challenge",
            "challenge": body.get("challenge", ""),
        }
    header = body.get("header", {})
    event_type = header.get("event_type", "")
    if event_type != "im.message.receive_v1":
        return {"type": "ignore", "reason": f"非消息事件: {event_type}"}
    event = body.get("event", {})
    sender = event.get("sender", {})
    sender_type = sender.get("sender_type", "")
    # 忽略机器人自己发的消息，防止死循环
    if sender_type == "bot":
        return {"type": "ignore", "reason": "机器人自身消息"}
    message = event.get("message", {})
    message_id = message.get("message_id", "")
    chat_type = message.get("chat_type", "p2p")
    # 解析消息内容
    content_str = message.get("content", "")
    text = ""
    msg_type = message.get("message_type", "text")
    try:
        if msg_type == "text":
            content_json = json.loads(content_str)
            text = content_json.get("text", "")
        elif msg_type == "post":
            content_json = json.loads(content_str)
            # 提取 post 消息中的纯文本
            for block in content_json.get("zh_cn", {}).get("content", []):
                if block.get("tag") == "text":
                    text += block.get("text", "")
        else:
            return {"type": "ignore", "reason": f"不支持的消息类型: {msg_type}"}
    except Exception as e:
        return {"type": "error", "reason": f"解析消息内容失败: {e}"}
    # 去掉 @机器人 的部分
    text = re.sub(r"@[^\s]+\s*", "", text).strip()
    if not text:
        return {"type": "ignore", "reason": "空消息"}
    return {
        "type": "message",
        "message_id": message_id,
        "text": text,
        "chat_type": chat_type,
        "sender_id": sender.get("sender_id", {}).get("user_id", ""),
    }


# ===== 需要在文件顶部加 re 导入（上面用到了 re.sub）=====
import re  # noqa: E402（放在文件末尾也可以，但最好放顶部）

# 修正：在文件开头的 import 区域加上 re
# （实际部署时请确保 import re 在文件顶部）
