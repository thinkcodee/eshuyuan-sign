#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
E书园 (eshuyuan.me) 每日签到脚本 —— 青龙面板专用
适配 Discuz! DSU 每日签到插件 (dsu_paulsign)

青龙环境变量：
  ESHUYUAN_COOKIE   【必填】浏览器登录后的完整 Cookie
  ESHUYUAN_QDXQ     【可选】签到心情，默认 kx（开心）；可选：kx/xx/nu/...
  ESHUYUAN_BASE_URL 【可选】站点地址，默认 https://eshuyuan.me
  ESHUYUAN_DEBUG    【可选】设为 1 开启详细日志

通知：自动调用青龙面板的 notify 模块（青龙后台配置通知渠道后生效），
      非青龙环境运行时降级为控制台打印。
"""

import html
import os
import re
import sys
import time
from datetime import datetime

import requests
from requests.utils import add_dict_to_cookiejar

BASE_URL = os.getenv("ESHUYUAN_BASE_URL", "https://eshuyuan.me").rstrip("/")
SIGN_URL = f"{BASE_URL}/plugin.php?id=dsu_paulsign:sign"
COOKIE = os.getenv("ESHUYUAN_COOKIE", "").strip()
QDXQ = os.getenv("ESHUYUAN_QDXQ", "kx").strip() or "kx"
DEBUG = os.getenv("ESHUYUAN_DEBUG", "0") == "1"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
TIMEOUT = 20


def log(message: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", flush=True)


def debug(message: str) -> None:
    if DEBUG:
        log(f"DEBUG: {message}")


# --------------------------------------------------------------------------
# 青龙通知：多版本兼容，找不到 notify 模块时降级打印
# --------------------------------------------------------------------------
def send_notify(title: str, content: str) -> None:
    for loader in (
        lambda: __import__("notify").send(title, content),
        lambda: __import__("notify").send_notify(title, content),
    ):
        try:
            loader()
            log("通知已通过青龙面板发送")
            return
        except (ImportError, AttributeError, TypeError):
            continue
        except Exception as exc:  # 通知渠道本身异常不应影响签到结果输出
            log(f"青龙通知发送失败: {exc}")
            break
    log(f"【{title}】\n{content}")


def clean_text(raw: str) -> str:
    """清洗 XML/CDATA/HTML 为纯文本"""
    if not raw:
        return ""
    text = re.sub(r"<!\[CDATA\[|\]\]>", "", raw)
    text = re.sub(r"<br\s*/?>|</p>|</div>|</li>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\u3000]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def parse_stats(page_text: str) -> dict:
    """从签到页提取账号统计信息（字段缺失时留空，不影响签到）"""
    text = clean_text(page_text)
    patterns = {
        "total_days": r"累计已签到[:：]\s*(\d+)\s*天",
        "month_days": r"本月(?:已)?累计签到[:：]\s*(\d+)\s*天",
        "last_time": r"上次签到时间[:：]\s*([\d\-: ]+)",
        "total_reward": r"总奖励为[:：]?\s*刀币\s*(\d+)",
        "last_reward": r"上次获得的奖励为[:：]?\s*刀币\s*(\d+)",
        "level": r"目前的等级[:：]\s*(\[LV\.\d+\][^，,\s]*)",
        "tip": r"(Tips:\s*[^。\n]+)",
    }
    stats = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, text)
        stats[key] = match.group(1).strip() if match else ""
    return stats


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": SIGN_URL,
        }
    )
    if COOKIE:
        cookie_items = {}
        for item in COOKIE.split(";"):
            item = item.strip()
            if "=" in item:
                key, value = item.split("=", 1)
                cookie_items[key.strip()] = value.strip()
        add_dict_to_cookiejar(session.cookies, cookie_items)
        # Discuz 部分场景直接读 Cookie 头，双保险
        session.headers["Cookie"] = COOKIE
    return session


def fetch_sign_page(session: requests.Session) -> tuple:
    """获取签到页，返回 (html, formhash)"""
    response = session.get(SIGN_URL, timeout=TIMEOUT)
    response.encoding = "utf-8"
    if "mod=logging" in response.url or re.search(r"<title>登录\s*-", response.text):
        raise RuntimeError("Cookie 缺失或已失效：站点跳转到了登录页")
    match = (
        re.search(r'name="formhash"\s+value="([0-9a-fA-F]{8})"', response.text)
        or re.search(r'value="([0-9a-fA-F]{8})"\s+name="formhash"', response.text)
        or re.search(r'formhash["\']?\s*[:=]\s*["\']([0-9a-fA-F]{8})', response.text)
    )
    if not match:
        raise RuntimeError("页面未找到 formhash，签到页面结构可能已变更")
    return response.text, match.group(1)


def do_sign(session: requests.Session, formhash: str) -> str:
    """提交签到请求，返回结果描述"""
    params = {
        "id": "dsu_paulsign:sign",
        "operation": "qiandao",
        "infloat": "1",
        "inajax": "1",
    }
    data = {
        "formhash": formhash,
        "qdxq": QDXQ,
        "qdmode": "1",
        "todaysay": "",
        "fastreply": "1",
    }
    response = session.post(
        f"{BASE_URL}/plugin.php",
        params=params,
        data=data,
        timeout=TIMEOUT,
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    response.encoding = "utf-8"
    return clean_text(response.text)


def build_message(result: str, stats: dict) -> str:
    lines = [f"站点：E书园（eshuyuan.me）", f"签到结果：{result}"]
    if stats.get("total_days"):
        lines.append(f"累计签到：{stats['total_days']} 天")
    if stats.get("month_days"):
        lines.append(f"本月签到：{stats['month_days']} 天")
    if stats.get("last_reward"):
        lines.append(f"上次奖励：刀币 {stats['last_reward']}")
    if stats.get("total_reward"):
        lines.append(f"总奖励：刀币 {stats['total_reward']}")
    if stats.get("level"):
        lines.append(f"当前等级：{stats['level']}")
    if stats.get("last_time"):
        lines.append(f"上次签到：{stats['last_time']}")
    if stats.get("tip"):
        lines.append(f"升级提示：{stats['tip']}")
    lines.append(f"时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    return "\n".join(lines)


def main() -> None:
    if not COOKIE:
        msg = (
            "未配置环境变量 ESHUYUAN_COOKIE，无法签到。\n"
            "获取方式：浏览器登录 eshuyuan.me → F12 打开开发者工具 → "
            "Network → 刷新签到页 → 任选请求 → Headers → "
            "复制 Cookie 完整值，填入青龙面板环境变量。"
        )
        log(msg)
        send_notify("E书园签到失败", msg)
        sys.exit(1)

    session = make_session()
    last_error = ""
    for attempt in range(1, 3):
        try:
            log(f"第 {attempt} 次尝试获取签到页面...")
            page_html, formhash = fetch_sign_page(session)
            debug(f"formhash = {formhash}")
            stats = parse_stats(page_html)

            # 页面直接提示已签到，无需重复提交
            if "您今天已经签到过了或者签到时间还未开始" in clean_text(page_html):
                result = "今日已签到（签到时间未到或已完成）"
                log(result)
                send_notify("E书园签到完成", build_message(result, stats))
                return

            log("提交签到请求...")
            response_text = do_sign(session, formhash)
            debug(f"签到响应: {response_text[:500]}")

            if "签到成功" in response_text or "奖励" in response_text:
                result = re.sub(r"\s+", " ", response_text)[:120] or "签到成功"
                # 重新读取页面拿到最新统计
                try:
                    fresh_html, _ = fetch_sign_page(session)
                    stats = parse_stats(fresh_html)
                except Exception as exc:
                    debug(f"刷新统计失败: {exc}")
            elif "已经签到" in response_text or "签到时间还未开始" in response_text:
                result = "今日已签到（重复提交）"
            else:
                raise RuntimeError(f"未识别的签到响应: {response_text[:200]}")

            log(result)
            send_notify("E书园签到完成", build_message(result, stats))
            return

        except (requests.RequestException, RuntimeError) as exc:
            last_error = str(exc)
            log(f"第 {attempt} 次失败: {last_error}")
            if attempt < 2:
                time.sleep(3)

    msg = f"签到失败（已重试 2 次）：{last_error}"
    log(msg)
    send_notify("E书园签到失败", msg)
    sys.exit(1)


if __name__ == "__main__":
    main()
