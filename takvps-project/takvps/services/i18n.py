"""Persian (Farsi) translations for the TAKVPS UI.

Myket requires apps to offer Persian language. This module provides
translations for the most visible UI strings. The app checks the
`language` setting and uses these strings when set to "fa".
"""
from __future__ import annotations

# Translation dictionary: English key → Persian text.
# Covers the most visible UI strings: page titles, buttons, common labels.
TRANSLATIONS = {
    # Navigation / page titles
    "Overview": "نمای کلی",
    "Monitor": "مانیتورینگ",
    "Files": "فایل‌ها",
    "Editor": "ویرایشگر",
    "Terminal": "ترمینال",
    "Commands": "دستورات",
    "Services": "سرویس‌ها",
    "Cron": "کرون",
    "Packages": "بسته‌ها",
    "Docker": "داکر",
    "Nginx": "انجینکس",
    "Logs": "لاگ‌ها",
    "Firewall": "فایروال",
    "Processes": "فرآیندها",
    "Network": "شبکه",
    "Users & keys": "کاربران و کلیدها",
    "Quick actions": "اقدامات سریع",
    "Activity": "فعالیت‌ها",
    "All servers": "همه سرورها",
    "Backups": "پشتیبان‌گیری",
    "Alerts": "هشدارها",
    "Health score": "امتیاز سلامت",
    "Disk usage": "استفاده از دیسک",
    "Databases": "پایگاه داده",
    "SSH tunnels": "تونل‌های SSH",
    ".env editor": "ویرایشگر .env",
    "WireGuard": "وایرگارد",
    "Kubernetes": "کوبرنتیز",
    "Reverse Proxy": "پروکسی معکوس",
    "Tools": "ابزارها",
    "Settings": "تنظیمات",
    "Servers": "سرورها",

    # Common buttons
    "Add": "افزودن",
    "Refresh": "به‌روزرسانی",
    "Save": "ذخیره",
    "Cancel": "انصراف",
    "Close": "بستن",
    "Delete": "حذف",
    "Rename": "تغییر نام",
    "Copy": "کپی",
    "Move": "انتقال",
    "Download": "دانلود",
    "Upload": "آپلود",
    "Search": "جستجو",
    "Help": "راهنما",
    "Run": "اجرا",
    "Clear": "پاک کردن",
    "Continue": "ادامه",
    "Confirm": "تایید",
    "Test": "تست",
    "Connect": "اتصال",
    "Disconnect": "قطع اتصال",
    "Reconnect": "اتصال مجدد",

    # Settings sections
    "Appearance": "ظاهر",
    "Monitoring": "مانیتورینگ",
    "Files": "فایل‌ها",
    "AI assistant": "دستیار هوش مصنوعی",
    "Terminal": "ترمینال",
    "Editor": "ویرایشگر",
    "Startup": "شروع برنامه",
    "Security": "امنیت",
    "Backup & restore": "پشتیبان و بازیابی",
    "About": "درباره",

    # Settings labels
    "Theme": "پوسته",
    "Accent color": "رنگ accent",
    "Font scale": "مقیاس فونت",
    "Refresh interval": "فاصله به‌روزرسانی",
    "Font size": "اندازه فونت",
    "Use line charts": "استفاده از نمودار خطی",
    "Auto-scroll to bottom on new output": "اسکرول خودکار به پایین",
    "Native tool-calling": "فراخوانی ابزار بومی",
    "Show raw tool calls": "نمایش فراخوانی‌های ابزار",
    "Prefer local model": "ترجیح مدل محلی",
    "Safe mode": "حالت امن",
    "App lock (PIN)": "قفل برنامه (پین)",
    "Protect credentials with a passphrase": "محافظت از اعتبارنامه با رمز عبور",
    "Connect to last used server on launch": "اتصال به آخرین سرور در شروع",

    # AI assistant
    "AI assistant": "دستیار هوش مصنوعی",
    "Ask about your server…": "درباره سرور خود بپرسید…",
    "Model profile": "پروفایل مدل",
    "Mode": "حالت",
    "Suggest only": "فقط پیشنهاد",
    "Ask each time": "هر بار بپرس",
    "Agent (read-only auto)": "عامل (خودکار فقط خواندنی)",

    # Terminal
    "Tap to type…": "برای تایپ ضربه بزنید…",
    "Find in output": "جستجو در خروجی",
    "Copy output": "کپی خروجی",
    "Paste": "جای‌گذاری",
    "Command history": "تاریخچه دستورات",
    "Persistent sessions (tmux)": "نشست‌های دائمی (tmux)",
    "Smaller": "کوچکتر",
    "Larger": "بزرگتر",

    # Connection states
    "Not connected": "متصل نیست",
    "Connecting…": "در حال اتصال…",
    "Connected": "متصل",
    "Reconnecting…": "در حال اتصال مجدد…",

    # File manager
    "Filter this folder": "فیلتر این پوشه",
    "Sort": "مرتب‌سازی",
    "New": "جدید",
    "New folder": "پوشه جدید",
    "New file": "فایل جدید",
    "Hidden files": "فایل‌های مخفی",
    "Properties": "خصوصیات",
    "Permissions": "مجوزها",
    "Recycle bin": "سطل بازیافت",
    "Transfers": "انتقال‌ها",
    "Bookmark this folder": "نشانک‌گذاری این پوشه",

    # Myket
    "Check for updates": "بررسی به‌روزرسانی",
    "Rate on Myket": "امتیاز در مایکت",
    "App page": "صفحه برنامه",
    "Open Myket": "باز کردن مایکت",
    "Export bundle…": "خروجی بسته…",
    "Import bundle…": "وارد کردن بسته…",
    "Passphrase": "رمز عبور",
}


def translate(text: str, language: str = "en") -> str:
    """Translate a UI string to the target language.
    Returns the original text if no translation is available."""
    if language == "fa":
        return TRANSLATIONS.get(text, text)
    return text


def is_rtl(language: str) -> bool:
    """True if the language is right-to-left."""
    return language == "fa"
