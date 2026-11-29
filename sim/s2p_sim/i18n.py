"""Traditional Chinese source strings with English translations."""

ENABLE_FIRMWARE_PROMPT = (
    "會把設定寫入 ESP32。寫入後請拔下 ESP32 再插回，並在 S2P 主視窗按「重啟連線」，"
    "裝置管理員才會出現它的鍵盤與滑鼠。\n\n要繼續嗎？"
)
DISABLE_FIRMWARE_PROMPT = (
    "會把設定寫入 ESP32。寫入後請拔下 ESP32 再插回，並在 S2P 主視窗按「重啟連線」。\n\n要繼續嗎？"
)

EN = {
    "連線": "Connection",
    "等待 S2P-XInput-Lite…": "Waiting for S2P-XInput-Lite…",
    "已連接 S2P": "Connected to S2P",
    "S2P 拒絕連線：{reason}": "S2P refused the connection: {reason}",
    "未授權（請先把此工具加入 S2P 的擴充工具清單）": (
        "not authorized (add this tool to S2P's Extensions list first)"
    ),
    "S2P 未允許「實體鍵鼠輸出」權限（請在 S2P 擴充工具視窗勾選；需要 S2P-XInput-Lite 0.8.4 以上）": (
        "S2P has not allowed \"hardware keyboard/mouse output\" (tick it in S2P's "
        "Extensions window; S2P-XInput-Lite 0.8.4 or later is needed)"
    ),
    "已在 S2P 中手動中斷": "disconnected by hand in S2P",
    "此工具已有另一份在執行": "another copy of this tool is running",
    "協定版本不相容": "incompatible protocol version",
    "ESP32 鍵鼠介面": "ESP32 keyboard/mouse",
    "已啟用": "On",
    "未啟用": "Off",
    "已設定開啟，請重新插拔 ESP32 並在 S2P 重啟連線": "Turned on; replug the ESP32 and click Restart in S2P",
    "已設定關閉，請重新插拔 ESP32 並在 S2P 重啟連線": "Turned off; replug the ESP32 and click Restart in S2P",
    "在 ESP32 啟用": "Turn on in ESP32",
    "在 ESP32 停用": "Turn off in ESP32",
    "實體輸出": "Hardware output",
    "使用實體鍵鼠輸出": "Use hardware keyboard/mouse output",
    "實體輸出中：映射的按鍵從 ESP32 的 USB 鍵盤與滑鼠送出": (
        "Active: mapped keys leave the ESP32's USB keyboard and mouse"
    ),
    "軟體模擬中": "Injected output",
    "軟體模擬中：{reason}": "Injected output: {reason}",
    "目前不是 ESP32 橋接連線": "S2P is not connected through the ESP32 Bridge",
    "ESP32 韌體不支援（需要 S2P-FW 1.0.10 以上）": (
        "the ESP32 firmware does not support it (S2P-FW 1.0.10 or later is needed)"
    ),
    "ESP32 尚未啟用鍵鼠介面": "the ESP32 keyboard/mouse is off",
    "請重新插拔 ESP32 並在 S2P 重啟連線，讓設定生效": "replug the ESP32 and click Restart in S2P to apply the setting",
    "另一個擴充工具正在使用實體輸出": "another extension tool is using the hardware output",
    "寫入 ESP32 設定失敗": "could not write the ESP32 setting",
    "傳送到 ESP32 失敗，已改回軟體模擬": "sending to the ESP32 failed; back to injected output",
    "ESP32 連線中斷，已改回軟體模擬": "the ESP32 link was lost; back to injected output",
    "已寫入 ESP32 設定": "ESP32 setting saved",
    "按鍵映射": "Keyboard and mouse mappings",
    "按鍵": "Button",
    "類型": "Type",
    "目標": "Target",
    "輸出": "Output",
    "鍵盤": "Keyboard",
    "滑鼠": "Mouse",
    "實體": "Hardware",
    "軟體模擬": "Injected",
    "部分軟體模擬": "Partly injected",
    "目前方案沒有映射到鍵盤或滑鼠的按鍵。": "The active profile maps no button to the keyboard or mouse.",
    "媒體鍵與音量鍵沒有 USB 鍵盤代碼，仍由 S2P 軟體模擬。": (
        "Media and volume keys have no USB keyboard code, so S2P still injects them."
    ),
    "在 ESP32 啟用鍵鼠介面": "Turn on the ESP32 keyboard/mouse",
    ENABLE_FIRMWARE_PROMPT: (
        "This writes the setting to the ESP32. Afterwards unplug and replug the ESP32 and "
        "click Restart in S2P's main window; its keyboard and mouse then appear in "
        "Device Manager.\n\nContinue?"
    ),
    "在 ESP32 停用鍵鼠介面": "Turn off the ESP32 keyboard/mouse",
    DISABLE_FIRMWARE_PROMPT: (
        "This writes the setting to the ESP32. Afterwards unplug and replug the ESP32 and "
        "click Restart in S2P's main window.\n\nContinue?"
    ),
    "顯示": "Show",
    "結束": "Exit",
    (
        "S2P-Sim-Hardware 會在系統匣繼續執行，實體輸出維持有效。\n"
        "在系統匣圖示按右鍵選「結束」才會完全關閉，S2P 隨即改回軟體模擬。"
    ): (
        "S2P-Sim-Hardware keeps running in the notification area, and the hardware "
        "output stays on.\nRight-click the tray icon and choose Exit to quit; S2P then "
        "returns to injected output."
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
            "需要 ESP32 橋接連線，以及支援鍵鼠介面的 S2P-FW 1.0.10 以上版本。",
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
                "It needs the ESP32 Bridge connection and S2P-FW 1.0.10 or later with the "
                "keyboard/mouse feature."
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
