"""Persian (Farsi) translations for the TAKVPS UI.

Translations sourced from common Persian tech websites (liara.ir, saba.host,
taksanit.com, ramtiin.ir, faraasat.com, parsvds.com) using the most commonly
used terms in the Iranian tech community.
"""
from __future__ import annotations

TRANSLATIONS = {
    # Navigation / page titles
    "Overview": "نمای کلی",
    "Monitor": "نظارت",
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
    "Processes": "فرایندها",
    "Network": "شبکه",
    "Users & keys": "کاربران و کلیدها",
    "Quick actions": "اقدامات سریع",
    "Activity": "فعالیت‌ها",
    "All servers": "همه سرورها",
    "Backups": "بکاپ‌ها",
    "Alerts": "هشدارها",
    "Health score": "امتیاز سلامت",
    "Disk usage": "فضای دیسک",
    "Databases": "پایگاه داده",
    "SSH tunnels": "تونل‌های SSH",
    ".env editor": "ویرایشگر .env",
    "WireGuard": "وایرگارد",
    "Kubernetes": "کوبرنتیز",
    "Reverse Proxy": "پراکسی معکوس",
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
    "Monitoring": "نظارت",
    "AI assistant": "دستیار هوش مصنوعی",
    "Startup": "شروع برنامه",
    "Security": "امنیت",
    "Backup & restore": "بکاپ و بازیابی",
    "About": "درباره",

    # Settings labels
    "Theme": "پوسته",
    "Accent color": "رنگ تاکیدی",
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
    "Fleet concurrency (1–16)": "همزمانی عملیات گروهی (۱-۱۶)",

    # AI assistant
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
    "Open terminal here": "باز کردن ترمینال در اینجا",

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
    "Download (files & folders)": "دانلود (فایل‌ها و پوشه‌ها)",

    # Myket
    "Check for updates": "بررسی به‌روزرسانی",
    "Rate on Myket": "امتیاز در مایکت",
    "App page": "صفحه برنامه",
    "Open Myket": "باز کردن مایکت",
    "Export bundle…": "خروجی بسته…",
    "Import bundle…": "وارد کردن بسته…",
    "Passphrase": "رمز عبور",

    # Server / connection
    "Name": "نام",
    "Host or IP": "میزبان یا IP",
    "Port": "پورت",
    "Username": "نام کاربری",
    "Password": "رمز عبور",
    "Private key (paste PEM)": "کلید خصوصی (PEM را جای‌گذاری کنید)",
    "Tags (comma separated)": "برچسب‌ها (با کاما جدا کنید)",

    # Monitor
    "CPU": "پردازنده",
    "RAM": "رم",
    "Swap": "Swap",
    "CPU history": "تاریخچه پردازنده",
    "RAM history": "تاریخچه رم",
    "Network ↓ download": "شبکه ↓ دانلود",
    "Network ↑ upload": "شبکه ↑ آپلود",
    "Per-core CPU": "پردازنده به تفکیک هسته",
    "Disks": "دیسک‌ها",
    "Network & disk I/O": "شبکه و I/O دیسک",
    "System": "سیستم",
    "Top processes": "فرایندهای پر مصرف",
    "Uptime": "زمان روشن بودن",
    "Load 1 / 5 / 15": "بار ۱ / ۵ / ۱۵",
    "Processes": "فرایندها",
    "Logged-in users": "کاربران وارد شده",
    "Temperature": "دما",
    "Healthy": "سالم",
    "Warning": "هشدار",
    "Critical": "بحرانی",

    # Docker
    "Containers": "کانتینرها",
    "Images": "ایمیج‌ها",
    "Volumes": "ولوم‌ها",
    "Networks": "شبکه‌ها",

    # Common messages
    "Loading…": "در حال بارگذاری…",
    "No data.": "داده‌ای موجود نیست.",
    "Error": "خطا",
    "Saved": "ذخیره شد",
    "Copied": "کپی شد",
    "Deleted": "حذف شد",
    "Not connected.": "متصل نیست.",
    "This page is not available.": "این صفحه در دسترس نیست.",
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
