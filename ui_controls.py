from PyQt5.QtCore import QEvent, QPoint, Qt
from PyQt5.QtGui import QColor, QKeyEvent, QPainter, QPen, QValidator
from PyQt5.QtWidgets import QMenu, QToolButton, QWidget
from qfluentwidgets import ComboBox, SpinBox


class DigitSpinBox(SpinBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        """初始化数字输入框，设置步进按钮的尺寸、光标和绘制事件过滤器。"""
        super().__init__(parent)
        for button in (self.upButton, self.downButton):
            button.setFixedSize(38, 36)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(self.lineEdit().deselect)
            button.installEventFilter(self)

    def eventFilter(self, button: QToolButton, event: QEvent) -> bool:
        """绘制上下步进按钮并返回 True，其他事件交给父类处理。"""
        # Fluent 默认箭头的绘制尺寸固定，保留原按钮的点击和步进逻辑。
        if event.type() == QEvent.Paint and button in (self.upButton, self.downButton):
            painter = QPainter(button)
            painter.setRenderHint(QPainter.Antialiasing)
            if not button.isEnabled():
                painter.setOpacity(0.4)
            background = "#a8cef9" if button.isDown() else "#cce4ff" if button.underMouse() else "#e7f1ff"
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(background))
            painter.drawRoundedRect(button.rect(), 6, 6)
            painter.translate(button.width() / 2, button.height() / 2)
            painter.setPen(QPen(QColor("#145ab0"), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            y = 3 if button is self.upButton else -3
            painter.drawPolyline(QPoint(-6, y), QPoint(0, -y), QPoint(6, y))
            painter.end()
            return True
        return super().eventFilter(button, event)

    def validate(self, text: str, pos: int) -> tuple:
        """限制输入为 ASCII 数字，返回校验状态、文本和光标位置。"""
        if text and not (text.isascii() and text.isdigit()):
            return QValidator.Invalid, text, pos
        return super().validate(text, pos)


class ResourceSpinBox(DigitSpinBox):
    def textFromValue(self, value: int) -> str:
        """将资源数量转换为用空格分隔千位的显示文本。"""
        return f"{value:,}".replace(",", " ")

    def valueFromText(self, text: str) -> int:
        """去掉千位分隔空格并解析资源数量，空文本按零处理。"""
        return int(text.replace(" ", "") or 0)

    def validate(self, text: str, pos: int) -> tuple:
        """校验资源数量，返回校验状态、分组后的文本和调整后的光标位置。"""
        digits = text.replace(" ", "")
        if not digits:
            return QValidator.Intermediate, "", 0
        if not digits.isascii() or not digits.isdigit() or len(digits) > 10 or int(digits) > self.maximum():
            return QValidator.Invalid, text, pos
        formatted = self.textFromValue(int(digits))
        # 按光标右侧数字个数定位，避免补空格时跳到末尾。
        right = len(text[pos:].replace(" ", ""))
        cursor = max(0, len(formatted) - right - right // 3)
        return QValidator.Acceptable, formatted, cursor

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """按退格键或删除键时跳过千位分隔空格，以便直接删除数字。"""
        edit = self.lineEdit()
        if not edit.hasSelectedText() and not event.modifiers():
            pos = edit.cursorPosition()
            if event.key() == Qt.Key_Backspace and pos and edit.text()[pos - 1] == " ":
                edit.setCursorPosition(pos - 1)
            elif event.key() == Qt.Key_Delete and edit.text()[pos:pos + 1] == " ":
                edit.setCursorPosition(pos + 1)
        super().keyPressEvent(event)


class TroopComboBox(ComboBox):
    def _createComboMenu(self) -> QMenu:
        """创建兵种下拉菜单，按输入框的高度和字号设置菜单项。"""
        menu = super()._createComboMenu()
        # Fluent弹出菜单有独立的字号和行高
        menu.setItemHeight(self.height() - 6)
        menu.view.setStyleSheet(f"MenuActionListWidget {{ font-size: {self.font().pixelSize()}px; }}")
        return menu
