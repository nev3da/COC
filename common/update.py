import json
from datetime import datetime
from pathlib import Path

from PyQt5.QtCore import QTimer, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt5.QtWidgets import QTabWidget
from qfluentwidgets import InfoBar, InfoBarIcon, InfoBarPosition, PrimaryPushButton, setFont

from common.utils import resourcePath


def checkUpdate(tabs: QTabWidget) -> None:
    """启动后异步检查 GitHub 最新正式版，源码运行或网络异常时静默跳过。"""
    try:
        tag = Path(resourcePath("version.txt")).read_text(encoding="utf-8").strip()
        current = datetime.strptime(tag, "v%Y.%m.%d")
    except (OSError, ValueError):
        return

    manager = QNetworkAccessManager(tabs)

    def onFinished(reply: QNetworkReply) -> None:
        manager.deleteLater()
        if reply.error() != QNetworkReply.NoError:
            return
        try:
            release = json.loads(bytes(reply.readAll()))
            if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
                return
            latest = release.get("tag_name")
            latest_date = datetime.strptime(latest, "v%Y.%m.%d")
        except (ValueError, TypeError):
            return
        if latest_date > current:
            showUpdateBar(tabs, latest)

    request = QNetworkRequest(QUrl("https://api.github.com/repos/nev3da/COC/releases/latest"))
    request.setRawHeader(b"User-Agent", b"nev3da-COC")
    manager.finished.connect(onFinished)
    reply = manager.get(request)
    QTimer.singleShot(5000, reply.abort)


def showUpdateBar(tabs: QTabWidget, tag: str) -> None:
    """在页签右侧显示新版提示，关闭后本次运行不再显示。"""
    bar = InfoBar(InfoBarIcon.INFORMATION, "发现新版本", tag, duration=-1,
                  position=InfoBarPosition.NONE, parent=tabs)
    bar.setCustomBackgroundColor("#e2f0ff", "#e2f0ff")
    bar.titleLabel.setStyleSheet("font: bold 18px 'Microsoft YaHei UI'; color: #16365a;")
    bar.contentLabel.setStyleSheet("font: 18px 'Microsoft YaHei UI'; color: #385c88;")
    bar.textLayout.setContentsMargins(1, 6, 0, 6)
    bar.widgetLayout.setContentsMargins(12, 0, 0, 0)

    button = PrimaryPushButton("查看更新", bar)
    setFont(button, 16)
    button.setFixedSize(100, 34)
    button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://github.com/nev3da/COC")))
    bar.addWidget(button)

    # InfoBar 关闭时会销毁自身，先清除页签对它的引用。
    bar.closedSignal.connect(lambda: tabs.setCornerWidget(None))
    tabs.setCornerWidget(bar)
    bar.show()
