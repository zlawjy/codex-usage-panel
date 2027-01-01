# Codex Usage Panel

> Unofficial, lightweight Windows desktop companion for Codex. This is a separate floating window, not an official plugin, app modification, or OpenAI product.

![Popover – synthetic example](images/local-dark.png)

By default the entire overlay is hidden. When Codex is in the foreground, click its native circular Usage button normally. Once the original Usage menu is open, the companion popover appears above that menu, with a small 6px gap; it stays outside the native menu and button. Move between the native button, native menu and companion freely. Leaving all areas closes the companion after a brief gap-crossing grace; closing the native menu itself hides the companion immediately on the next observed UI Automation state update, even if pinned. Hovering a closed native button does not open the companion. A reusable local Windows UI Automation helper is warmed once and only queries the exact target while Codex is active or the menu/hotspot needs observation; no repeated PowerShell startups per poll, global input hooks, or persistent chat reads. The popup uses a non-activating Windows window style in native-menu mode to avoid stealing focus from Codex; the native control is not intercepted, modified or clicked by the companion. Mouse controls remain usable. If keyboard focus is needed for typed custom dates, the independent chip mode supports normal window activation. The application locates a uniquely matching accessible Usage button by exact UI Automation name/control type, verifies the center with a point hit-test and reads the exact named native Menu and its ExpandCollapse state/geometry. It does not read unrelated text, invoke any native controls, or synthesize clicks. If either the native button or open menu cannot be identified, the default mode stays hidden rather than guessing or covering native controls. To opt into manual calibration, use the optional independent chip mode after exiting the app (launch `py -3.14 panel.py --trigger-mode chip_hover`), or choose calibration from the popup title menu; move the pointer to the desired native location within three seconds (no click needed). Click **Pin / 固定** in the popup header to hold it open, or choose one of the optional independent chip modes in the right-click menu. Drag the title to move and any edge or corner to resize. The expanded size, trigger mode and optional relative hotspot calibration are saved locally. If Codex cannot be identified, the default hidden mode remains inactive.

Optional independent chip (not visible by default):

![Optional chip – synthetic example](images/compact-dark.png)

## Install and run

1. Windows 10/11, Python 3.14 with Tkinter (standard library only).
2. Download this repository. Double-click `Launch.cmd` (or run `py -3.14 panel.py`).
3. For **account totals** only: install the official Codex CLI and sign in through its normal setup. The application uses the documented official CLI app-server stdio JSON-RPC `account/usage/read` and `account/rateLimits/read` methods; the account usage request has no threadId. CLI 0.180.0 was tested. A CLI from PATH or a standard Windows npm installation is supported; different distributions may require PATH configuration. No API key entry is needed for this app.

## Two distinct data scopes

- **Local:** reads numeric metadata from retained Codex rollout logs under the current user profile, including active and archived sessions, with a local incremental SQLite index. Shows input, cached input, output, reasoning (already included in output), and cache hit ratio (cached input / total input). Logs may be incomplete or unavailable; totals are the observed local data, not necessarily account totals. Quota usage percentages are not inferred from token counts.
- **Account-wide:** official account activity lifetime tokens and dated server buckets, plus quota snapshots when available. This is the official server's scope and refresh cadence. Missing days are not zero; account-level model, input/output/cache/reasoning breakdown is not returned by this read and is not fabricated. Local totals and account totals are never added together.
- Quota snapshot shows official reported use, remaining percentage and reset. The plan label appears only if the official rate-limit response explicitly contains a recognized planType. Only the weekly quota is shown by default; if a real 5-hour window is returned, right-click to opt in. Missing/expired weekly windows show unknown; stale time is marked. Quota week is derived from the server's reset and known duration, not a calendar week. Local calendar week, today, seven days and date ranges are available separately.
- No network access is performed by the log scanner. When expanded, the installed official CLI may contact its own service to read the account data; no model calls, no credential reading, no app configuration changes. Account results are kept in memory. Automatic account refresh is at most every 5 minutes while expanded; manual refresh is throttled at 30 seconds.

![Local details – synthetic example](images/local-dark.png)
![Account totals – synthetic example](images/account-dark.png)
![Light theme – synthetic example](images/local-light.png)

**All screenshots are synthetic, from a deliberately isolated demo fixture.** Never publish your actual SQLite index, logs, screenshots with account statistics, or credentials. No personal data is included in this repository. The application is read-only toward Codex, maintains its own local numeric index, does not upload telemetry or add autostart, and exits its own process. The persisted preferences are expanded width/height, trigger mode and optional relative hotspot calibration in panel-layout.json; remove the folder after exiting to remove the index, preferences and app. Official service access is subject to normal account permissions and availability.

## Compatibility

The native-menu integration was verified on Windows with the Chinese Codex desktop UI at 150% display scaling. English accessibility labels are recognized by the locator, but the English UI and mixed-DPI/multi-monitor behavior have not been verified end to end. If the button or menu cannot be confidently identified, the companion stays hidden rather than covering the original menu.

## Verification

`py -3.14 -m unittest -v test_usage test_geometry test_account test_resize test_hover`

`py -3.14 ui_anchor_test.py` exercises the real Windows APIs with a disposable synthetic window and never moves the actual Codex window. Run `ui_resize_test.py`, `ui_plan_test.py` `ui_hover_test.py` and `ui_native_hover_test.py` for resize/plan/hover/hidden-popup regression checks; generated evidence uses synthetic data. Run `py -3.14 ui_latency_test.py` for 10 synthetic menu-state-to-real-window-visibility transitions with median/P95 timings; these are not end-to-end measurements of Codex itself.

`py -3.14 panel.py --demo --theme dark --screenshot-dir demo-output` generates synthetic UI screenshots without reading logs or contacting the CLI service. Use `--theme light` for light screenshots. `--ui-smoke` is a private real-data diagnostic, not suitable for publication.

## 中文简述

这是 Windows 独立用量浮窗，不修改 Codex、不注入程序，也不是官方插件。安装 Python 3.14 后双击 Launch.cmd。默认平时完全隐藏浮窗。仅 Codex 前台时，正常点击原生「用量」圆形按钮，原生用量小窗展开之后，详情窗贴在它正上方（保留约6像素间距），不覆盖原生小窗和按钮。鼠标可在原生按钮、原生小窗、自家详情间移动；移开三处后短暂过渡即收起，原生小窗关闭时详情在下次状态检测立即隐藏，即使已固定。原生菜单未开启时，单独悬停不会弹出详情。通过 Windows UI Automation 精确匹配「用量」按钮名称及控件类型、验证按钮中心并按 DPI 缩紧热点，排除原账户名字栏；无法确认为原生用量控件时保持隐藏，不猜测。右键标题仍可选择3秒后记录鼠标位置进行校准。点击标题「固定」保持展开，不拦截原生控件。右键可改回独立额度条悬停或手动模式、切换主题或退出。四边四角缩放，尺寸、模式及相对热点校准本地保存。仅显示官方明确返回的套餐名称，默认只显示周额度；确有5小时限额时可右键选择展示。

本机页面按日志统计模型输入、缓存、输出、推理 Token（推理不重复计入）、缓存命中率与不同日期范围。全端页面调用已登录的官方 Codex CLI 只读接口，显示官方累计 Token、日桶和真实额度；全端接口未提供模型级拆分，缺项保持未知，不与本机数据相加。需安装并正常登录官方 CLI；查询不发起模型任务。自动颜色依据 Codex 窗口 DWM 深浅模式，未取得时跟随 Windows 系统；无法识别任意自定义配色。

截图为虚构数据。MIT 许可。官方协议参考：[Codex App Server](https://learn.chatgpt.com/docs/app-server)。
