"""LLM 分析解读模块
将统计结果发送给 Claude API，生成自然语言分析解读。
需要环境变量 ANTHROPIC_API_KEY。
"""
import os, json, logging
from pathlib import Path

logger = logging.getLogger(__name__)

API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
BASE_URL = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5")

# 尝试从 .env 文件读取
if not API_KEY:
    env_files = [
        Path(__file__).parent.parent / ".env",
        Path(__file__).parent.parent.parent / "server" / ".env",
    ]
    for env_file in env_files:
        if env_file.exists():
            try:
                with open(env_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("ANTHROPIC_API_KEY="):
                            API_KEY = line.split("=", 1)[1].strip().strip('"').strip("'")
                            if API_KEY and not API_KEY.startswith("sk-ant-把你的"):
                                break
            except IOError:
                pass
            if API_KEY and not API_KEY.startswith("sk-ant-把你的"):
                break


def build_prompt(method_label, stats, text, tables, sample_size):
    """根据分析结果构建 LLM prompt。"""
    parts = [
        "你是一位资深数据分析师。请根据以下统计分析结果，用中文撰写一段简洁的分析解读（200-400字），",
        "帮助非技术背景的读者理解数据中发现的模式和结论。",
        "",
        "【分析方法】" + method_label,
        "【样本量】" + str(sample_size),
    ]

    if stats:
        parts.append("【关键统计指标】")
        for k, v in stats.items():
            if isinstance(v, (int, float)):
                if abs(v) < 0.001 and v != 0:
                    parts.append("  " + k + ": " + format(v, ".4e"))
                elif isinstance(v, float):
                    parts.append("  " + k + ": " + format(v, ".4f"))
                else:
                    parts.append("  " + k + ": " + str(v))

    if text:
        text_preview = text[:1200] if len(text) > 1200 else text
        parts.append("")
        parts.append("【原始分析输出】")
        parts.append(text_preview)

    if tables:
        for t in tables[:2]:
            if t.get("headers") and t.get("rows"):
                parts.append("")
                parts.append("【" + str(t.get('title', '表格')) + "】")
                parts.append(" | ".join(str(h) for h in t["headers"]))
                for row in t["rows"][:10]:
                    parts.append(" | ".join(str(c) for c in row))

    parts.append("")
    parts.append("请直接输出分析解读文字，不要加任何前缀或标记。要求：语言自然流畅，突出关键发现，适当解释统计指标的含义，给出业务层面的启示。")

    return "\n".join(parts)


def get_interpretation(method_label, stats, text, tables, sample_size):
    """调用 Claude API 生成分析解读。返回 (text, error)。"""
    if not API_KEY:
        return None, "未配置 ANTHROPIC_API_KEY。请在 data-analysis-tool/.env 中设置"
    if "把你的key" in API_KEY:
        return None, "请将 .env 中的 API Key 替换为真实密钥"

    prompt = build_prompt(method_label, stats, text, tables, sample_size)

    try:
        import http.client
        from urllib.parse import urlparse

        parsed = urlparse(BASE_URL)
        host = parsed.hostname or "api.anthropic.com"
        port = parsed.port or 443

        payload = json.dumps({
            "model": MODEL,
            "max_tokens": 800,
            "messages": [{"role": "user", "content": prompt}],
        })

        conn = http.client.HTTPSConnection(host, port, timeout=30)
        conn.request(
            "POST", "/v1/messages",
            body=payload.encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": API_KEY,
                "anthropic-version": "2023-06-01",
            }
        )

        resp = conn.getresponse()
        resp_body = resp.read().decode("utf-8")

        if resp.status != 200:
            logger.error("LLM API error: %d %s", resp.status, resp_body[:300])
            if resp.status == 401:
                return None, "API Key 无效，请检查 ANTHROPIC_API_KEY"
            elif resp.status == 429:
                return None, "API 请求频率超限，请稍后重试"
            else:
                return None, "API 错误 (" + str(resp.status) + ")"

        result = json.loads(resp_body)
        content = result.get("content", [])
        if isinstance(content, list) and len(content) > 0:
            interpretation = content[0].get("text", "")
        else:
            interpretation = str(content)

        return interpretation.strip(), None

    except Exception as e:
        logger.error("LLM request failed: %s", e)
        return None, "请求失败: " + str(e)[:200]


def is_available():
    """检查 LLM 功能是否可用（已配置有效 Key）。"""
    return bool(API_KEY) and "把你的key" not in API_KEY
