"""
作者：yuanl
日期：2025年7月24日
"""
import ctypes
# 设置进程为DPI敏感
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from collections import deque
from PyQt5.QtGui import QCloseEvent, QIcon
from PyQt5.QtCore import QThread, QSize, Qt, QTimer
from PyQt5.QtWidgets import QApplication, QLabel, QMainWindow, QMessageBox, QSpinBox
from qfluentwidgets import FluentIcon, Theme, setFont, setTheme, setThemeColor
import os
import cv2
from paddleocr import PaddleOCR
import time
import sys
import win32con
import win32gui

from common.stop_controller import ScriptStopped, checkStop, sleep, stop_event
from common.log import logger
from common.update import checkUpdate
from common.utils import WindowCapture, clickText, resourcePath, zoomOut
from day_world import templates as day_templates
from day_world import script as day_script
from night_world import templates as night_templates
from night_world import script as night_script
from troop_dialog import TroopDialog, TroopManager
import ui


class ScreenshotThread(QThread):
    def __init__(self, cap: WindowCapture, interval: float = 1 / 30) -> None:
        """初始化录制线程，设置截图间隔（秒）并创建帧队列。"""
        super().__init__()
        self.cap = cap
        self.interval = interval
        self.frames = deque()

    def run(self) -> None:
        """定时截图并压缩为 JPEG，仅保留最近 60 秒的帧及其时间戳。"""
        try:
            while True:
                start = time.monotonic()
                frame = self.cap.grab()
                timestamp = time.monotonic()
                ok, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if not ok:
                    raise RuntimeError("截图压缩失败")
                self.frames.append((timestamp, encoded))
                # 只保留最近 60 秒的压缩帧。
                while timestamp - self.frames[0][0] > 60:
                    self.frames.popleft()
                elapsed = time.monotonic() - start
                sleep(max(0, self.interval - elapsed))
        except ScriptStopped:
            pass
        except Exception:
            logger.exception("录制中断")


def saveVideo(frames: deque, output_path: str) -> None:
    """根据时间戳估算帧率，从队列依次取出并解码 JPEG 帧，写入 MP4 视频。"""
    try:
        logger.warning(f"正在保存视频...")
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        total_time = frames[-1][0] - frames[0][0]
        fps = (len(frames) - 1) / total_time if total_time > 0 else 1
        first = cv2.imdecode(frames.popleft()[1], cv2.IMREAD_COLOR)
        height, width = first.shape[:2]
        writer = cv2.VideoWriter(output_path, cv2.VideoWriter_fourcc(*'mp4v'), fps, (width, height))
        try:
            if not writer.isOpened():
                raise RuntimeError("无法打开视频编码器")
            writer.write(first)
            while frames:
                _, encoded = frames.popleft()
                frame = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
                writer.write(frame)
        finally:
            writer.release()
        logger.success(f"已保存视频：{output_path}")
    except Exception:
        logger.exception(f"保存视频失败：{output_path}")


class ScriptThread(QThread):
    def run(self) -> None:
        """执行脚本并处理停止请求和异常，退出时通知录制线程停止。"""
        try:
            checkStop()
            self.execute()
        except ScriptStopped:
            logger.success("用户主动停止脚本")
        except Exception:
            logger.exception("脚本执行中断")
        finally:
            # 正常或异常退出都需要结束录制。
            stop_event.set()

    def execute(self) -> None:
        """由子类实现具体的战斗循环。"""
        raise NotImplementedError


class NightThread(ScriptThread):
    def __init__(
        self,
        hwnd: int,
        ocr: PaddleOCR,
        cap: WindowCapture,
        attack_count: int = 4,
        retreat_count: int = 0,
        duration_hours: float = 3.0,
        troop: str = "女巫",
        troop_count: int = 8,
    ) -> None:
        """初始化夜世界的战斗、送分和收集参数，将运行时长从小时换算为秒。"""
        super(NightThread, self).__init__()
        self.hwnd = hwnd
        self.ocr = ocr
        self.cap = cap
        self.attack_count = attack_count
        self.retreat_count = retreat_count
        self.duration_seconds = duration_hours * 60 * 60
        self.troop = troop
        self.troop_count = troop_count

    def execute(self) -> None:
        """按配置轮流战斗和送分，每轮收集圣水后检查是否达到运行时长。"""
        start_time = time.time()

        attack_count = self.attack_count
        retreat_count = self.retreat_count
        total_battles = attack_count + retreat_count
        while True:
            # 每轮战斗和送分结束后，收集一次圣水。
            for i in range(total_battles):
                logger.info(f"距离收集圣水还有[{total_battles - i}/{total_battles}]场战斗")
                # 缩小视野至最小
                zoomOut(self.hwnd)
                # 战斗
                if i < attack_count:
                    night_script.attack(self.hwnd, self.cap, self.ocr, self.troop, self.troop_count)
                else:
                    night_script.attackThenRetreat(self.hwnd, self.cap, self.ocr, self.troop)
                sleep(4)
                # 检查是否弹出胜利之星奖励
                logger.info("检查胜利之星")
                clickText(self.hwnd, self.cap, self.ocr, "确定", crop=(3 / 4, 9 / 11, 6 / 13, 5 / 9))
                elapsed_time = time.time() - start_time
                hours, remainder = divmod(elapsed_time, 3600)
                minutes, seconds = divmod(remainder, 60)
                logger.info(f"已执行时间：[{int(hours)}h{int(minutes)}min{int(seconds)}s/{int(self.duration_seconds / 3600)}h]")
            # 收集圣水
            night_script.collectElixir(self.hwnd, self.cap, self.ocr)
            # 判断是否到达执行时间
            if time.time() - start_time >= self.duration_seconds:
                logger.success("已到达执行时间")
                break


class DayThread(ScriptThread):
    def __init__(
        self,
        hwnd: int,
        ocr: PaddleOCR,
        cap: WindowCapture,
        duration_minutes: float,
        army_capacity: int,
        gold: int,
        elixir: int,
        oil: int,
        custom_troops_enabled: bool = True,
    ) -> None:
        """设置资源门槛，按兵营容量计算飞龙数量，并将运行时长从分钟换算为秒。"""
        super(DayThread, self).__init__()
        self.hwnd = hwnd
        self.ocr = ocr
        self.cap = cap
        self.duration_seconds = duration_minutes * 60
        self.dragon_count = army_capacity // 20
        self.gold = gold
        self.elixir = elixir
        self.oil = oil
        self.custom_troops_enabled = custom_troops_enabled

    def execute(self) -> None:
        """循环执行主世界战斗，每场回营领取奖励后检查是否达到运行时长。"""
        start_time = time.time()
        battle_index = 1
        # 练兵
        day_script.buildArmy(self.hwnd, self.cap, self.ocr, self.dragon_count)
        while True:
            logger.info(f'即将开始第{battle_index}场战斗')
            battle_index += 1
            # 战斗
            day_script.attack(self.hwnd, self.cap, self.ocr, self.dragon_count, (self.gold, self.elixir, self.oil),
                              custom_troops_enabled=self.custom_troops_enabled)
            sleep(5)
            # 检查战后弹出的奖励（宝箱、卡包、胜利之星）
            day_script.claimRewards(self.hwnd, self.cap, self.ocr)
            # 判断是否到达执行时间
            if time.time() - start_time >= self.duration_seconds:
                logger.success("已到达执行时间")
                break
            else:
                elapsed_time = time.time() - start_time
                minutes, seconds = divmod(elapsed_time, 60)
                logger.info(f"已执行时间：[{int(minutes)}min{int(seconds)}s/{int(self.duration_seconds / 60)}min]")


def _readConfig() -> dict:
    """读取配置，兼容旧字段名，新旧字段同时存在时优先使用新值。"""
    with open("config.json", "r", encoding="utf-8") as f:
        config = json.load(f)
    legacy_keys = {
        "unit": "troop",
        "collect_interval_1": "attack_count",
        "collect_interval_2": "retreat_count",
        "night_number": "troop_count",
        "day_number": "army_capacity",
        "night_execute_time": "night_duration_hours",
        "day_execute_time": "day_duration_minutes",
    }
    for old, new in legacy_keys.items():
        if old in config:
            config.setdefault(new, config.pop(old))
    return config


class MainUi(QMainWindow, ui.Ui_MainWindow):
    def __init__(self) -> None:
        """创建主窗口和视频保存线程池，加载配置与 OCR 模型并绑定界面事件。"""
        super(MainUi, self).__init__()
        self.script_thread: QThread = None
        self.screenshot_thread: ScreenshotThread = None
        self.cap_script: WindowCapture = None
        self.cap_record: WindowCapture = None
        self.video_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="video")
        self.closing = False
        self.setupUi(self)
        self.setupControls()
        self.loadConfig()
        self.initResources()
        self.connectSignals()

    def setupControls(self) -> None:
        """设置控件尺寸、字体和图标，并绑定圣水收集提示的更新事件。"""
        # Fluent 输入框默认锁定为 33px，需同时调整高度与字号。
        for control in (self.window_name_label, self.reload_btn, self.add_troop_btn, self.manage_troop_btn,
                        self.night_duration_hours,
                        self.troop, self.troop_count, self.attack_count, self.retreat_count,
                        self.day_duration_minutes, self.army_capacity, self.gold, self.elixir, self.oil):
            setFont(control, 22)
            control.setFixedHeight(52)
        self.reload_btn.setIcon(FluentIcon.SYNC)
        self.reload_btn.setIconSize(QSize(18, 18))
        self.add_troop_btn.setIcon(FluentIcon.CAMERA)
        self.manage_troop_btn.setIcon(FluentIcon.FOLDER)
        for button in (self.add_troop_btn, self.manage_troop_btn):
            button.setIconSize(QSize(20, 20))
        for radio in (self.custom_troops_on, self.custom_troops_off):
            radio.setStyleSheet(radio.styleSheet() + """
                RadioButton { font: 22px "Microsoft YaHei UI"; min-height: 26px; max-height: 26px; }
            """)
        for button in (self.night_btn, self.day_btn):
            setFont(button, 22)
            button.setFixedSize(232, 60)
            button.setIconSize(QSize(18, 18))
            button.setIcon(FluentIcon.PLAY)
        for label in (self.nightTaskIcon, self.dayTaskIcon):
            label.setPixmap(FluentIcon.SETTING.icon(color="#1666c7").pixmap(28, 28))
        for label in (self.collectIcon, self.resourceIcon):
            label.setPixmap(FluentIcon.FILTER.icon(color="#1666c7").pixmap(28, 28))

        self.attack_count.valueChanged.connect(self.updateCollectHint)
        self.retreat_count.valueChanged.connect(self.updateCollectHint)
        self.updateCollectHint()

    def updateCollectHint(self) -> None:
        """根据战斗和送分场次更新圣水收集频率提示。"""
        battles = self.attack_count.text() or "—"
        retreats = self.retreat_count.text() or "—"
        self.collectHint.setText(f"每 {battles} 场战斗 + {retreats} 场送分后，收集一次圣水。")

    def validateInputs(self, status: QLabel, *fields: QSpinBox) -> bool:
        """依次校验数字输入框，发现无效输入时显示提示、选中该项并返回 False。"""
        for edit in fields:
            if not edit.hasAcceptableInput():
                status.setText("请填写有效的数字")
                edit.setFocus()
                edit.selectAll()
                return False
        return True

    def loadConfig(self) -> None:
        """从配置文件恢复窗口状态、模拟器名称和两个世界的脚本参数。"""
        try:
            config = _readConfig()
            screen_name = config.get("window_screen")
            screen = next((s for s in QApplication.screens() if s.name() == screen_name),
                          QApplication.primaryScreen())
            area = screen.availableGeometry()
            size = config.get("window_size")
            if (isinstance(size, list) and len(size) == 2
                    and all(type(n) is int and 0 < n <= 16777215 for n in size)):
                self.resize(QSize(*size).boundedTo(area.size()))
            # 在最大化之前定位窗口，避免在另一块屏幕上最大化。
            if screen_name:
                self.move(area.center() - self.rect().center())
            if config.get("window_maximized") is True:
                self.setWindowState(self.windowState() | Qt.WindowMaximized)
            self.window_name_label.setText(config.get("window_name_label", ""))
            self.night_duration_hours.setValue(config.get("night_duration_hours", 3))
            self.attack_count.setValue(int(config.get("attack_count") or 0))
            self.retreat_count.setValue(int(config.get("retreat_count") or 0))
            self.troop.setCurrentIndex(config.get("troop", 0))
            self.troop_count.setValue(config.get("troop_count", 8))
            self.day_duration_minutes.setValue(config.get("day_duration_minutes", 2))
            self.army_capacity.setValue(int(config.get("army_capacity") or 0))
            if config.get("custom_troops_enabled", True):
                self.custom_troops_on.setChecked(True)
            else:
                self.custom_troops_off.setChecked(True)
            self.gold.setValue(int(config.get("gold") or 0))
            self.elixir.setValue(int(config.get("elixir") or 0))
            self.oil.setValue(int(config.get("oil") or 0))
        except FileNotFoundError:
            logger.warning("配置文件不存在，使用默认设置")
        except Exception as e:
            logger.exception(f"加载配置出错: {e}")

    def initResources(self) -> None:
        """加载本地文字检测和识别模型，创建供战斗脚本使用的 OCR 实例。"""
        logger.info("加载模型中...")
        self.ocr = PaddleOCR(
            use_textline_orientation=False,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            text_detection_model_name="PP-OCRv6_small_det",
            text_recognition_model_name="PP-OCRv6_small_rec",
            text_detection_model_dir=resourcePath("common/paddlemodels/PP-OCRv6_small_det_infer"),
            text_recognition_model_dir=resourcePath("common/paddlemodels/PP-OCRv6_small_rec_infer"),
            enable_mkldnn=False,    # 防止多线程时交替产生Unknown Exception
        )

    def findEmulatorWindow(self) -> int:
        """让兵种截图和脚本使用同一个模拟器子窗口。"""
        window_name = self.window_name_label.text().strip()
        if not window_name:
            raise RuntimeError("请先填写模拟器窗口名称")
        hwnd_parent = win32gui.FindWindow(None, window_name)
        if not hwnd_parent:
            raise RuntimeError(f"未找到模拟器窗口：{window_name}，请打开模拟器后重试")
        hwnd = win32gui.FindWindowEx(hwnd_parent, None, None, None)
        if not hwnd:
            raise RuntimeError("未找到模拟器操作窗口，请等待模拟器启动完成后重试")
        return hwnd

    def initWindowResources(self) -> bool:
        """查找模拟器子窗口并分别创建脚本和录制截图资源，失败时清理并返回 False。"""
        try:
            hwnd_1st_child = self.findEmulatorWindow()
            for cap in (self.cap_script, self.cap_record):
                if cap is not None:
                    cap.release()
            self.cap_script = self.cap_record = None
            self.hwnd = hwnd_1st_child
            self.cap_script = WindowCapture(hwnd_1st_child)
            self.cap_record = WindowCapture(hwnd_1st_child)
            logger.info(f"模拟器截图分辨率：{self.cap_script.w} × {self.cap_script.h}")
        except Exception as e:
            logger.exception(f"初始化模拟器窗口失败：{e}")
            for cap in (self.cap_script, self.cap_record):
                if cap is not None:
                    cap.release()
            self.cap_script = self.cap_record = None
            return False
        return True

    def connectSignals(self) -> None:
        """绑定两个世界的启停、添加兵种和模板重载按钮。"""
        def toggleNightScript() -> None:
            """处理夜世界的启动或停止请求，并同步更新按钮和运行状态。"""
            if self.night_btn.text() == "开始":
                if not self.validateInputs(self.nightStatus, self.night_duration_hours, self.troop_count,
                                           self.attack_count, self.retreat_count):
                    return
                if self.attack_count.value() + self.retreat_count.value() <= 0:
                    logger.warning("战斗场次与送分场次之和必须大于 0，请重新输入")
                    return
                if not self.initWindowResources():
                    return
                self.night_btn.setText("停止")
                self.night_btn.setIcon(FluentIcon.PAUSE)
                self.nightStatus.setText("●  运行中")
                self.day_btn.setEnabled(False)
                self.tabWidget.tabBar().setEnabled(False)
                self.reload_btn.setEnabled(False)
                self.startNightScript()
            else:
                stop_event.set()
                self.night_btn.setText("等待结束")
                self.nightStatus.setText("●  正在停止")
                self.night_btn.setEnabled(False)

        def toggleDayScript() -> None:
            """处理主世界的启动或停止请求，并同步更新按钮和运行状态。"""
            if self.day_btn.text() == "开始":
                if not self.validateInputs(self.dayStatus, self.day_duration_minutes, self.army_capacity,
                                           self.gold, self.elixir, self.oil):
                    return
                if not self.initWindowResources():
                    return
                self.day_btn.setText("停止")
                self.day_btn.setIcon(FluentIcon.PAUSE)
                self.dayStatus.setText("●  运行中")
                self.night_btn.setEnabled(False)
                self.tabWidget.tabBar().setEnabled(False)
                self.reload_btn.setEnabled(False)
                self.startDayScript()
            else:
                stop_event.set()
                self.day_btn.setText("等待结束")
                self.dayStatus.setText("●  正在停止")
                self.day_btn.setEnabled(False)

        self.night_btn.clicked.connect(toggleNightScript)
        self.day_btn.clicked.connect(toggleDayScript)
        self.add_troop_btn.clicked.connect(self.addCustomTroop)
        self.manage_troop_btn.clicked.connect(self.manageCustomTroops)
        self.reload_btn.clicked.connect(self.reloadTemplates)

    def addCustomTroop(self) -> None:
        """截取一帧供用户框选，保存后立即更新主世界模板。"""
        try:
            cap = WindowCapture(self.findEmulatorWindow())
            try:
                # 手动截图与脚本独立，重试时忽略上次运行留下的停止信号。
                frame = cap.grab(interruptible=False)
            finally:
                cap.release()
            if not frame.any():
                raise RuntimeError("截图为黑屏，请确认模拟器未最小化")
            dialog = TroopDialog(frame, self)
        except Exception as e:
            logger.exception(f"打开兵种截图失败：{e}")
            QMessageBox.warning(self, "无法添加自定义兵种", str(e))
            return

        try:
            if not dialog.exec_():
                return
            path = dialog.path
        finally:
            dialog.deleteLater()

        try:
            day_templates.loadTemplates()
            name, count = path.stem.split("@")
            if (name, int(count)) not in day_templates.CUSTOM_TROOPS:
                raise RuntimeError("未能加载新增的兵种图片")
        except Exception as e:
            logger.exception(f"兵种图片已保存，但加载失败：{e}")
            QMessageBox.warning(self, "图片已保存", f"{path.name} 加载失败，请检查后点击“重新加载图片”。\n{e}")
            return
        logger.success(f"已添加自定义兵种：{path}")
        self.dayStatus.setText("●  已添加自定义兵种")

    def manageCustomTroops(self) -> None:
        """关闭管理窗口后一次性同步全部修改，避免每次改名都重读模板。"""
        try:
            dialog = TroopManager(self)
        except OSError as e:
            QMessageBox.warning(self, "无法读取自定义兵种", str(e))
            return
        dialog.exec_()
        dialog.deleteLater()
        if not dialog.changed:
            return
        try:
            day_templates.loadTemplates()
            self.dayStatus.setText("●  已更新自定义兵种")
        except Exception as e:
            logger.exception(f"更新兵种模板失败：{e}")
            QMessageBox.warning(self, "文件已修改", f"模板加载失败，请点击“重新加载图片”。\n{e}")

    def reloadTemplates(self) -> None:
        """从磁盘重新加载所有模板图片，包括自定义兵种。"""
        try:
            logger.info("正在重载图片...")
            day_templates.loadTemplates()
            night_templates.loadTemplates()
            logger.success("图片重载成功")
        except Exception as e:
            logger.exception(f"图片重载失败：{e}")

    def startNightScript(self) -> None:
        """读取夜世界参数，创建脚本线程并启动脚本与录制。"""
        self.script_thread = NightThread(
            self.hwnd,
            self.ocr,
            self.cap_script,
            self.attack_count.value(),
            self.retreat_count.value(),
            float(self.night_duration_hours.text()),
            self.troop.currentText(),
            int(self.troop_count.text()),
        )
        self.startThreads()

    def startDayScript(self) -> None:
        """读取主世界参数，创建脚本线程并启动脚本与录制。"""
        self.script_thread = DayThread(
            self.hwnd,
            self.ocr,
            self.cap_script,
            float(self.day_duration_minutes.text()),
            self.army_capacity.value(),
            self.gold.value(),
            self.elixir.value(),
            self.oil.value(),
            custom_troops_enabled=self.custom_troops_on.isChecked(),
        )
        self.startThreads()

    def startThreads(self) -> None:
        """清除上一轮运行的停止标记，绑定结束回调，先启动录制再启动脚本。"""
        self.setTroopControlsEnabled(False)
        stop_event.clear()
        self.screenshot_thread = ScreenshotThread(self.cap_record)
        self.screenshot_thread.finished.connect(self.onThreadFinished)
        self.script_thread.finished.connect(self.onThreadFinished)
        self.screenshot_thread.start()
        self.script_thread.start()

    def onThreadFinished(self) -> None:
        """录制结束时提交视频保存任务，两个线程都结束后释放资源并恢复或关闭窗口。"""
        thread = self.sender()
        if thread is self.script_thread:
            self.script_thread = None
        elif thread is self.screenshot_thread:
            frames = thread.frames
            self.screenshot_thread = None
            if frames:
                path = os.path.join("screenshots", f"{datetime.now():%Y-%m-%d_%H-%M-%S}.mp4")
                self.video_executor.submit(saveVideo, frames, path)

        if self.script_thread is not None or self.screenshot_thread is not None:
            return
        
        # 两个线程全部退出后再执行
        self.cap_script.release()
        self.cap_record.release()
        self.cap_script = self.cap_record = None
        if self.closing:
            self.close()
            return

        self.saveConfig()
        self.night_btn.setText("开始")
        self.night_btn.setIcon(FluentIcon.PLAY)
        self.nightStatus.setText("●  就绪")
        self.day_btn.setIcon(FluentIcon.PLAY)
        self.dayStatus.setText("●  就绪")
        self.night_btn.setEnabled(True)
        self.day_btn.setText("开始")
        self.day_btn.setEnabled(True)
        self.tabWidget.tabBar().setEnabled(True)
        self.reload_btn.setEnabled(True)
        self.setTroopControlsEnabled(True)

    def setTroopControlsEnabled(self, enabled: bool) -> None:
        """运行和停止过程中锁定兵种设置，空闲时允许管理已停用的兵种。"""
        for control in (self.add_troop_btn, self.manage_troop_btn, self.custom_troops_on, self.custom_troops_off):
            control.setEnabled(enabled)

    def closeEvent(self, event: QCloseEvent) -> None:
        """脚本或录制仍在运行时请求停止并推迟关闭，否则保存配置并关闭窗口。"""
        if self.script_thread is not None or self.screenshot_thread is not None:
            self.closing = True
            stop_event.set()
            event.ignore()
            return
        self.saveConfig(windowOnly=not self.closing)
        # 已提交的视频会继续保存，解释器退出前会等它们写完。
        self.video_executor.shutdown(wait=False)
        super().closeEvent(event)

    def saveConfig(self, windowOnly: bool = False) -> None:
        """保存窗口状态和脚本参数，windowOnly 为真时只更新窗口状态与自定义兵种开关。"""
        config = {
            "window_name_label": self.window_name_label.text(),
            "night_duration_hours": self.night_duration_hours.value(),
            "attack_count": str(self.attack_count.value()),
            "retreat_count": str(self.retreat_count.value()),
            "troop": self.troop.currentIndex(),
            "troop_count": self.troop_count.value(),
            "day_duration_minutes": self.day_duration_minutes.value(),
            "army_capacity": str(self.army_capacity.value()),
            "gold": str(self.gold.value()),
            "elixir": str(self.elixir.value()),
            "oil": str(self.oil.value()),
        }
        try:
            # 空闲退出时保留上次运行的脚本参数，单独记住兵种开关。
            if windowOnly and os.path.exists("config.json"):
                config = _readConfig()
            config["custom_troops_enabled"] = self.custom_troops_on.isChecked()
            size = self.normalGeometry().size()
            if size.isEmpty():
                size = self.size()
            config["window_size"] = [size.width(), size.height()]
            config["window_maximized"] = self.isMaximized()
            # 跨屏移动后 Qt 可能仍报告旧屏幕，优先按窗口中心判断。
            screen = QApplication.screenAt(self.frameGeometry().center()) or self.screen()
            config["window_screen"] = screen.name()
            with open("config.json", "w", encoding="utf-8") as f:
                json.dump(config, f, indent=4, ensure_ascii=False)
        except (OSError, ValueError, TypeError):
            logger.exception("保存配置失败")


if __name__ == "__main__":
    try:
        ctypes.OleDLL("shell32").SetCurrentProcessExplicitAppUserModelID("cocscript")
    except Exception as e:
        logger.exception(e)
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(resourcePath("avatar.ico")))
    setTheme(Theme.LIGHT)
    setThemeColor("#1265cc")
    with open(resourcePath("style.qss"), "r", encoding="utf-8") as file:
        app.setStyleSheet(file.read())
    window = MainUi()
    window.show()
    QTimer.singleShot(1000, lambda: checkUpdate(window.tabWidget))
    # 启动时置前一次
    hwnd = int(window.winId())
    flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE
    try:
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, flags)
        win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
    except win32gui.error:
        window.raise_()
    window.activateWindow()
    sys.exit(app.exec_())
