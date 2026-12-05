# E书园签到 · 青龙面板版

**仓库**：[thinkcodee/eshuyuan-sign](https://github.com/thinkcodee/eshuyuan-sign)

E书园（eshuyuan.me）每日签到脚本，适配 Discuz! 的 DSU 每日签到插件（`dsu_paulsign`），单文件丢进青龙 `/ql/scripts/` 即可运行，签到结果通过青龙通知渠道推送。

## 签到接口

站点未登录访问签到页会跳转到 `member.php?mod=logging`，所以必须先带登录 Cookie 拿到 `formhash`，再提交签到。流程：

```http
# 1. 取 formhash（每次登录会话都不同，不能写死）
GET https://eshuyuan.me/plugin.php?id=dsu_paulsign:sign
→ 页面 <input name="formhash" value="8位十六进制">

# 2. 提交签到
POST https://eshuyuan.me/plugin.php?id=dsu_paulsign:sign&operation=qiandao&infloat=1&inajax=1
X-Requested-With: XMLHttpRequest

formhash={上一步提取的值}&qdxq=kx&qdmode=1&todaysay=&fastreply=1
```

- `qdxq` 是签到心情，`kx` = 开心（脚本默认值），其它心情可自行替换。
- 响应可能是 XML/CDATA 包裹的 HTML，脚本会清洗后识别「签到成功 / 今日已签到 / 未识别响应」三种结果。
- 页面若直接显示「您今天已经签到过了或者签到时间还未开始」，脚本不会再重复提交，直接从页面提取统计数据并通知。
- 站点签到通常在凌晨 03:00 后开放，已签到状态下重复运行不会出错。

## 文件

```
eshuyuan_sign.py          主脚本（单文件，放到青龙 scripts 目录即可）
```

## 青龙配置

### 1. 环境变量

青龙 → 配置管理 → 环境变量，新增：

| 变量名 | 必填 | 说明 |
| --- | --- | --- |
| `ESHUYUAN_COOKIE` | 是 | 浏览器登录后的完整 Cookie，获取方式见下 |
| `ESHUYUAN_QDXQ` | 否 | 签到心情，默认 `kx`（开心） |
| `ESHUYUAN_BASE_URL` | 否 | 站点地址，默认 `https://eshuyuan.me` |
| `ESHUYUAN_DEBUG` | 否 | 设为 `1` 开启详细日志 |

### 2. 获取 Cookie

1. 浏览器登录 [eshuyuan.me](https://eshuyuan.me)
2. F12 打开开发者工具 → Network（网络）面板
3. 刷新签到页 `https://eshuyuan.me/plugin.php?id=dsu_paulsign:sign`
4. 任选一个请求 → Headers（标头）→ 找到 `Cookie` → 复制完整值
5. 粘贴到青龙环境变量 `ESHUYUAN_COOKIE`

> Cookie 等同于账号凭据，切勿提交到仓库或发给他人。日志和通知里不会出现 Cookie。

### 3. 通知渠道

青龙 → 系统设置 → 通知设置 → 配置任一渠道（企业微信 / 钉钉 / Telegram / Server酱 等）。脚本自动调用青龙的 `notify.send` / `send_notify`；非青龙环境运行时降级为控制台打印。

### 4. 定时任务

青龙 → 定时任务 → 新建：

- **名称**：E书园签到
- **命令**：`python3 /ql/scripts/eshuyuan_sign.py`
- **定时**：`30 3 * * *`（站点重置后半小时；若不想太早，可改 `0 8 * * *`）

## 通知示例

```
【E书园签到完成】
站点：E书园（eshuyuan.me）
签到结果：签到成功 获得随机奖励 刀币 2
累计签到：659 天
本月签到：5 天
上次奖励：刀币 2
总奖励：刀币 1366
当前等级：[LV.9]以坛为家II
升级提示：Tips: 您只需再签到 91 天就可以提升到下一个等级
时间：2026-12-05 08:00:00
```

失败时标题变为「E书园签到失败」，内容区分：未配置 Cookie / Cookie 失效跳转登录页 / 未找到 formhash / 网络异常（重试 2 次后仍失败）。

## 运行验证

```bash
python3 -m py_compile eshuyuan_sign.py   # 语法检查
python3 eshuyuan_sign.py                 # 未配置 Cookie 时应给出友好提示并退出
```

## 安全说明

- Cookie 只通过青龙环境变量传入，脚本不写入任何凭据。
- 连续失败 2 次后退出并通知，不做无限重试。
- 页面结构变化导致 formhash 提取失败时，会明确报错而不是静默跳过。
