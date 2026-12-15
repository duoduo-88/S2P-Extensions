"""Traditional Chinese source strings with English translations."""

EN = {
    "連線": "Connection",
    "等待 S2P-XInput-Lite…": "Waiting for S2P-XInput-Lite…",
    "已連接 S2P": "Connected to S2P",
    "S2P 拒絕連線：{reason}": "S2P refused the connection: {reason}",
    "未授權（請先把此工具加入 S2P 的擴充工具清單）": (
        "not authorized (add this tool to S2P's Extensions list first)"
    ),
    "未允許「實體鍵鼠輸出」權限，請在 S2P 擴充工具視窗勾選": (
        "allow \"hardware keyboard/mouse output\" in S2P's Extensions window"
    ),
    "已在 S2P 中手動中斷": "disconnected by hand in S2P",
    "此工具已有另一份在執行": "another copy of this tool is running",
    "協定版本不相容": "incompatible protocol version",
    "實體輸出": "Hardware output",
    "使用實體鍵鼠輸出": "Use hardware keyboard/mouse output",
    "實體輸出中：映射的按鍵從 ESP32 的 USB 鍵盤與滑鼠送出": (
        "Active: mapped keys leave the ESP32's USB keyboard and mouse"
    ),
    "軟體模擬中": "Injected output",
    "軟體模擬中：{reason}": "Injected output: {reason}",
    "傳送到 ESP32 失敗，已改回軟體模擬；重新勾選「使用實體鍵鼠輸出」即可再試": (
        "sending to the ESP32 failed, so S2P switched back to injected output; "
        "tick \"Use hardware keyboard/mouse output\" again to retry"
    ),
    "目前不是 ESP32 橋接連線": "S2P is not connected through the ESP32 Bridge",
    "ESP32 韌體需要更新：請在 S2P 主視窗更新到 S2P-FW 1.0.10 以上": (
        "the ESP32 firmware needs an update: update it to S2P-FW 1.0.10 or later "
        "in S2P's main window"
    ),
    "ESP32 的鍵鼠介面已被關閉（bridge_hid off）": (
        "the ESP32 keyboard/mouse was turned off (bridge_hid off)"
    ),
    "請重新插拔 ESP32 並在 S2P 重啟連線": "replug the ESP32 and click Restart in S2P",
    "另一個擴充工具正在使用實體輸出": "another extension tool is using the hardware output",
    "傳送到 ESP32 失敗，已改回軟體模擬": "sending to the ESP32 failed; back to injected output",
    "ESP32 連線中斷，已改回軟體模擬": "the ESP32 link was lost; back to injected output",
    "按鍵映射": "Keyboard and mouse mappings",
    "來源": "Source",
    "左搖桿": "Left stick",
    "右搖桿": "Right stick",
    "類型": "Type",
    "目標": "Target",
    "輸出": "Output",
    "鍵盤": "Keyboard",
    "滑鼠": "Mouse",
    "實體": "Hardware",
    "軟體模擬": "Injected",
    "部分軟體模擬": "Partly injected",
    "目前方案沒有映射到鍵盤或滑鼠的按鍵或搖桿方向。": (
        "The active profile maps no button or stick direction to the keyboard or mouse."
    ),
    "媒體鍵與音量鍵沒有 USB 鍵盤代碼，仍由 S2P 軟體模擬。": (
        "Media and volume keys have no USB keyboard code, so S2P still injects them."
    ),
    "實體輸出未啟用，所有映射都由 S2P 軟體模擬。": (
        "Hardware output is not active, so S2P injects every mapping."
    ),
    "ESP32 逾時自動放開按鍵：{count} 次": "Keys the ESP32 released after a timeout: {count}",
    (
        "S2P 會在按住映射按鍵時持續通知 ESP32；超過 0.5 秒沒收到時，ESP32 會自己放開按住的按鍵，避免卡鍵。"
        "這裡是 ESP32 插上後發生的次數。\n\n"
        "電腦短暫卡頓、切換設定或重啟連線都可能造成，偶爾幾次無妨。"
        "如果玩遊戲時它一直增加，表示按住的鍵會提早鬆開，請回報。"
    ): (
        "While you hold a mapped key, S2P keeps telling the ESP32. If nothing arrives "
        "for 0.5 s, the ESP32 releases the held keys itself so none can get stuck. "
        "This counts how often that happened since the ESP32 was plugged in.\n\n"
        "A short PC stall, a settings change or a restarted connection can cause one, "
        "so an occasional count is harmless. If it keeps rising while you play, held "
        "keys are being let go early; please report it."
    ),
    "確定": "OK",
    "取消": "Cancel",
    "顯示": "Show",
    "結束": "Exit",
    (
        "視窗已關閉，S2P-Sim-Hardware 仍在背景執行，實體輸出維持有效。\n"
        "要再開啟，請在 S2P 系統匣選單點工具名稱，或在擴充工具視窗按「開啟」；在擴充工具停用它就會結束。"
    ): (
        "The window is closed, but S2P-Sim-Hardware keeps running in the background "
        "and the hardware output stays on.\nTo show it again, click its name in S2P's tray menu or choose Open in S2P's Extensions window. Disable it there to quit."
    ),
    "使用聲明": "Notice",
    "我已了解": "I understand",
}

NOTICE = {
    "zh": {
        "intro": (
            "S2P-Sim-Hardware 是 S2P-XInput-Lite 的獨立擴充工具。",
            (
                "它讓 S2P 映射到鍵盤或滑鼠的按鍵，改由 ESP32 的 USB 鍵盤與滑鼠送出，"
                "不再使用 Windows 的軟體模擬。"
            ),
        ),
        "heading": "使用前請確認：",
        "items": (
            "需要 ESP32 橋接連線，以及 S2P-FW 1.0.10 以上版本（在 S2P 主視窗更新韌體即可）。",
            "ESP32 仍以 S2P 的名稱與 Espressif 的 USB 識別碼出現，本工具不偽裝成其他廠商的裝置。",
            "本工具不包含任何規避反作弊系統的功能；部分遊戲或線上服務禁止外部輸入裝置，請先確認規範。",
            "使用本工具產生的操作與結果，由使用者自行負責。",
            "本工具關閉、當機或 ESP32 斷線時，S2P 會改回軟體模擬，ESP32 也會放開所有按鍵。",
        ),
    },
    "en": {
        "intro": (
            "S2P-Sim-Hardware is an independent extension tool for S2P-XInput-Lite.",
            (
                "It makes S2P send buttons mapped to the keyboard or mouse through the "
                "ESP32's USB keyboard and mouse instead of Windows' injected input."
            ),
        ),
        "heading": "Before you use it:",
        "items": (
            (
                "It needs the ESP32 Bridge connection and S2P-FW 1.0.10 or later "
                "(update the firmware in S2P's main window)."
            ),
            (
                "The ESP32 still appears with S2P's name and Espressif's USB IDs; this tool "
                "does not pose as another vendor's device."
            ),
            (
                "This tool contains no feature to bypass any anti-cheat system. Some games and "
                "online services prohibit external input devices; check their rules first."
            ),
            "You are responsible for how you use this tool and for the results.",
            (
                "When this tool closes or crashes, or the ESP32 disconnects, S2P returns to "
                "injected output and the ESP32 releases every key."
            ),
        ),
    },
}


class Translator:
    def __init__(self, language="zh"):
        self.language = language

    def __call__(self, text):
        if self.language == "en":
            return EN.get(text, text)
        return text
