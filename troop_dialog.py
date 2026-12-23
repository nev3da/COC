"""主世界自定义兵种的截图和管理窗口。"""
from pathlib import Path

import cv2
import numpy as np
from PyQt5.QtCore import QFile, QPoint, QRect, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                             QMessageBox, QVBoxLayout, QWidget)
from qfluentwidgets import LineEdit, PrimaryPushButton, PushButton, setFont

from common.log import logger
from day_world import templates


class TroopCrop(QWidget):
    selected = pyqtSignal()

    def __init__(self, frame: np.ndarray, parent: QWidget) -> None:
        super().__init__(parent)
        self.frame = frame
        h, w = frame.shape[:2]
        self.image = QImage(frame.data, w, h, frame.strides[0], QImage.Format_BGR888)
        self.start = None
        self.selection = QRect()
        self.setCursor(Qt.CrossCursor)
        self.setMinimumSize(320, 180)

    def imageRect(self) -> QRect:
        """返回等比例缩放后画面的实际位置，排除预览留白。"""
        size = self.image.size().scaled(self.size(), Qt.KeepAspectRatio)
        rect = QRect(QPoint(), size.expandedTo(QSize(1, 1)))
        rect.moveCenter(self.rect().center())
        return rect

    def imagePoint(self, point: QPoint) -> QPoint:
        """将鼠标位置还原到原图坐标，拖出画面时截到边缘。"""
        rect = self.imageRect()
        x = round((point.x() - rect.x()) * self.image.width() / rect.width())
        y = round((point.y() - rect.y()) * self.image.height() / rect.height())
        return QPoint(max(0, min(x, self.image.width())), max(0, min(y, self.image.height())))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        rect = self.imageRect()
        painter.translate(rect.topLeft())
        painter.scale(rect.width() / self.image.width(), rect.height() / self.image.height())
        painter.drawImage(0, 0, self.image)
        if not self.selection.isEmpty():
            # 深色描边衬亮青色实线，画笔宽度不随预览缩放。
            for color, width in (("#10202b", 4), ("#00f5ff", 2)):
                pen = QPen(QColor(color), width)
                pen.setCosmetic(True)
                painter.setPen(pen)
                painter.drawRect(self.selection)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self.imageRect().contains(event.pos()):
            self.start = self.imagePoint(event.pos())
            self.selection = QRect()
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.start is not None:
            end = self.imagePoint(event.pos())
            x1, x2 = sorted((self.start.x(), end.x()))
            y1, y2 = sorted((self.start.y(), end.y()))
            self.selection = QRect(x1, y1, x2 - x1, y2 - y1)
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self.start is not None:
            self.mouseMoveEvent(event)
            self.start = None
            self.selected.emit()

    def crop(self) -> np.ndarray:
        x, y, w, h = self.selection.getRect()
        return self.frame[y:y + h, x:x + w]


class TroopDialog(QDialog):
    def __init__(self, frame: np.ndarray, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("添加自定义兵种")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        area = parent.screen().availableGeometry()
        self.resize(QSize(1640, 1080).boundedTo(area.size() * 0.9))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        self.hint = QLabel(self)
        self.hint.setObjectName("cropHint")
        self.hint.setTextFormat(Qt.PlainText)
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.canvas = TroopCrop(frame, self)
        layout.addWidget(self.canvas, 1)

        row = QHBoxLayout()
        row.setSpacing(10)
        layout.addLayout(row)
        self.preview = QLabel(self)
        self.preview.setFixedSize(100, 72)
        self.preview.setAlignment(Qt.AlignCenter)
        row.addWidget(self.preview)
        row.addWidget(QLabel("名称", self))
        self.name = LineEdit(self)
        self.name.setText(templates.newTroopName())
        row.addWidget(self.name, 1)
        row.addWidget(QLabel("兵种数量", self))
        self.count = LineEdit(self)
        self.count.setFixedWidth(96)
        self.count.setText("1")
        row.addWidget(self.count)
        cancel = PushButton("取消", self)
        self.save = PrimaryPushButton("保存", self)
        for control in (self.name, self.count, cancel, self.save):
            setFont(control, 20)
            control.setFixedHeight(46)
        row.addWidget(cancel)
        row.addWidget(self.save)
        cancel.setAutoDefault(False)
        self.save.setDefault(True)
        cancel.clicked.connect(self.reject)
        self.save.clicked.connect(self.saveTroop)
        self.canvas.selected.connect(self.updatePreview)
        self.updatePreview()

    def updatePreview(self) -> None:
        """框选后展示预览，可以在同一张截图上反复重选。"""
        rect = self.canvas.selection
        for control in (self.name, self.count, self.save):
            control.setEnabled(not rect.isEmpty())
        self.hint.setStyleSheet("")
        if rect.isEmpty():
            self.preview.clear()
            self.hint.setText("拖动鼠标框选出兵栏中的兵种头像，避开数量、等级和周围背景。")
            return
        pixmap = QPixmap.fromImage(self.canvas.image.copy(rect))
        self.preview.setPixmap(pixmap.scaled(self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.hint.setText(f"已选 {rect.width()} × {rect.height()} 像素，可重新框选。确认兵种数量后保存。")
        self.count.setFocus()
        self.count.selectAll()

    def saveTroop(self) -> None:
        """保存失败时保留选区和输入，允许直接更正。"""
        try:
            self.path = templates.saveCustomTroop(self.name.text(), self.count.text(), self.canvas.crop())
        except (ValueError, OSError, cv2.error) as e:
            logger.warning(f"添加自定义兵种失败：{e}")
            self.hint.setStyleSheet("color: #bd2727;")
            self.hint.setText(str(e))
            return
        self.accept()


class TroopManager(QDialog):
    """按磁盘文件显示兵种，改名只移动文件，不重新编码图片。"""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("管理自定义兵种")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.resize(720, 440)
        self.changed = False
        self.path: Path | None = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(24)
        self.files = QListWidget(self)
        self.files.setObjectName("troopFiles")
        self.files.setIconSize(QSize(76, 56))
        self.files.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self.files, 1)

        editor = QVBoxLayout()
        editor.setSpacing(10)
        layout.addLayout(editor, 1)
        self.preview = QLabel(self)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedHeight(110)
        editor.addWidget(self.preview)
        self.name = LineEdit(self)
        self.count = LineEdit(self)
        for label, edit in (("名称", self.name), ("兵种数量", self.count)):
            editor.addWidget(QLabel(label, self))
            editor.addWidget(edit)
        self.hint = QLabel(self)
        self.hint.setObjectName("troopHint")
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.PlainText)
        editor.addWidget(self.hint, 1)
        buttons = QHBoxLayout()
        buttons.setSpacing(14)
        self.delete = PushButton("删除图片", self)
        self.delete.setAutoDefault(False)
        self.save = PrimaryPushButton("保存修改", self)
        self.save.setDefault(True)
        for control in (self.name, self.count, self.delete, self.save):
            setFont(control, 20)
            control.setFixedHeight(46)
        buttons.addWidget(self.delete)
        buttons.addWidget(self.save)
        editor.addLayout(buttons)

        self.files.currentItemChanged.connect(self.selectTroop)
        self.name.textEdited.connect(self.showUnsaved)
        self.count.textEdited.connect(self.showUnsaved)
        self.save.clicked.connect(self.saveTroop)
        self.delete.clicked.connect(self.deleteTroop)
        self.refresh()

    def refresh(self, selected: Path | None = None) -> None:
        """改名后跟随新文件，删除后选中相邻项。"""
        paths = templates.customTroopFiles(templates.CUSTOM_TROOP_DIR)
        row = max(0, self.files.currentRow())
        self.files.clear()
        for index, path in enumerate(paths):
            item = QListWidgetItem(QIcon(str(path)), path.stem, self.files)
            item.setData(Qt.UserRole, path)
            item.setToolTip(path.name)
            if path == selected:
                row = index
        if paths:
            self.files.setCurrentRow(min(row, len(paths) - 1))
        else:
            self.selectTroop(None)

    def selectTroop(self, item: QListWidgetItem | None) -> None:
        """拆分文件名并预览原图，损坏的图片仍可删除。"""
        self.path = item.data(Qt.UserRole) if item is not None else None
        for control in (self.name, self.count, self.save, self.delete):
            control.setEnabled(self.path is not None)
        self.hint.clear()
        if self.path is None:
            self.preview.setText("暂无自定义兵种")
            self.name.clear()
            self.count.clear()
            return
        name, _, count = self.path.stem.rpartition('@')
        self.name.setText(name.strip())
        self.count.setText(count)
        pixmap = QPixmap(str(self.path))
        if pixmap.isNull():
            self.preview.setText("图片无法读取")
            self.save.setEnabled(False)
        else:
            self.preview.setPixmap(pixmap.scaled(220, 110, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def showUnsaved(self) -> None:
        self.hint.setText("切换兵种前请先保存修改")

    def saveTroop(self) -> None:
        if self.path is None:
            return
        try:
            target = templates.customTroopPath(self.name.text(), self.count.text(), self.path)
            if target.name != self.path.name:
                self.path.rename(target)
                self.changed = True
                self.refresh(target)
            else:
                self.selectTroop(self.files.currentItem())
            self.hint.setText("已保存")
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, "无法保存修改", str(e))

    def deleteTroop(self) -> None:
        if self.path is None:
            return
        answer = QMessageBox.question(self, "删除兵种图片", f"将“{self.path.name}”移到回收站？",
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        file = QFile(str(self.path))
        if not file.moveToTrash():
            QMessageBox.warning(self, "无法删除图片", file.errorString())
            return
        self.changed = True
        self.refresh()
