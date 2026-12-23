"""
作者：yuanl
日期：2024年12月24日
"""
import ctypes
from ctypes import wintypes
import win32con
import win32gui
import win32api
import time
import cv2
import numpy as np
import os
import sys
from paddleocr import PaddleOCR
import win32ui

from common.stop_controller import checkStop, sleep


_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_print_window = ctypes.windll.user32.PrintWindow
_print_window.argtypes = (wintypes.HWND, wintypes.HDC, wintypes.UINT)
_print_window.restype = wintypes.BOOL


def loadImage(path: str) -> np.ndarray:
    """以 BGR 格式读取模板，与 WindowCapture.grab() 保持一致。"""
    # 在 Windows 上支持中文文件名，如“女巫@8.png”。
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise OSError(f"无法解码图片：{path}")
    return img


class WindowCapture:
    def __init__(self, hwnd: int) -> None:
        """获取目标窗口的尺寸，创建可重复用于截图的设备上下文和位图。"""
        self.hwnd = hwnd
        self.hwndDC = None
        self.mfcDC = None
        self.saveDC = None
        self.saveBitMap = None
        self.oldBitMap = None
        self.w, self.h = getWindowSize(self.hwnd)
        try:
            self.hwndDC = win32gui.GetWindowDC(self.hwnd)
            self.mfcDC = win32ui.CreateDCFromHandle(self.hwndDC)
            self.saveDC = self.mfcDC.CreateCompatibleDC()

            # 创建成功后再交给 release() 管理，避免删除未分配的位图。
            bitmap = win32ui.CreateBitmap()
            bitmap.CreateCompatibleBitmap(self.mfcDC, self.w, self.h)
            self.saveBitMap = bitmap
            self.oldBitMap = self.saveDC.SelectObject(self.saveBitMap)
        except Exception:
            self.release()
            raise

    def grab(self, *, interruptible: bool = True) -> np.ndarray:
        """返回 BGR 后台截图。PrintWindow 失败时每隔 0.2 秒重试，最多重试 3 次。"""
        if self.saveDC is None:
            raise RuntimeError("WindowCapture resources have been released")
        max_retries = 3
        wait = sleep if interruptible else time.sleep
        for attempt in range(max_retries + 1):
            if attempt:
                wait(0.2)
            if _print_window(self.hwnd, self.saveDC.GetSafeHdc(), 2):
                break
        else:
            raise RuntimeError("PrintWindow failed")
        bmpstr = self.saveBitMap.GetBitmapBits(True)
        img = np.frombuffer(bmpstr, dtype=np.uint8).reshape(self.h, self.w, 4)
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

    def release(self) -> None:
        """恢复原位图并释放截图占用的 GDI 资源，可重复调用。"""
        # 位图必须先从内存 DC 中选出，才能删除。
        if self.oldBitMap is not None:
            self.saveDC.SelectObject(self.oldBitMap)
            self.oldBitMap = None
        if self.saveBitMap is not None:
            win32gui.DeleteObject(self.saveBitMap.GetHandle())
            self.saveBitMap = None
        if self.saveDC is not None:
            self.saveDC.DeleteDC()
            self.saveDC = None
        # mfcDC 仅包装 GetWindowDC 返回的句柄，不应调用 DeleteDC。
        self.mfcDC = None
        if self.hwndDC is not None:
            win32gui.ReleaseDC(self.hwnd, self.hwndDC)
            self.hwndDC = None


def getWindowSize(
    hwnd: int
) -> tuple:
    """按宽、高的顺序返回窗口外框的像素尺寸。"""
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    w = right - left
    h = bottom - top
    return w, h


def zoomOut(
    hwnd: int,
    times: int = 20,
) -> None:
    """在窗口中心向下滚动鼠标滚轮，缩小游戏视野。"""
    w, h = getWindowSize(hwnd)
    x, y = w // 2, h // 2
    # 转换为屏幕坐标
    screen_point = win32gui.ClientToScreen(hwnd, (x, y))
    lparam = win32api.MAKELONG(screen_point[0], screen_point[1])
    wparam = win32api.MAKELONG(0, -win32con.WHEEL_DELTA)
    for _ in range(times):
        checkStop()
        win32gui.PostMessage(hwnd, win32con.WM_MOUSEWHEEL, wparam, lparam)
        sleep(0.05)


def drag(
    hwnd: int,
    start_pos: tuple,
    end_pos: tuple,
    duration: float = 0.5,
) -> None:
    """按住左键从起点拖到终点，中途停止时在当前位置松开。"""
    x1, y1 = start_pos
    x2, y2 = end_pos
    steps = 30
    current_pos = start_pos

    # 移动到起点
    win32gui.PostMessage(hwnd, win32con.WM_MOUSEMOVE, 0, win32api.MAKELONG(x1, y1))
    sleep(0.02)
    # 按下左键
    win32gui.PostMessage(hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, win32api.MAKELONG(x1, y1))
    try:
        sleep(0.02)
        # 按住左键，逐步移动到终点
        for i in range(1, steps + 1):
            x = round(x1 + (x2 - x1) * i / steps)
            y = round(y1 + (y2 - y1) * i / steps)
            current_pos = (x, y)
            win32gui.PostMessage(hwnd, win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, win32api.MAKELONG(x, y))
            sleep(max(duration, 0) / steps)
    finally:
        # 松开左键
        win32gui.PostMessage(hwnd, win32con.WM_LBUTTONUP, 0, win32api.MAKELONG(*current_pos))


def panView(
    hwnd: int,
    mid_pos: tuple,
    times: int = 4,
) -> None:
    """从指定位置重复竖直拖动，每次 100 像素，正数向下，负数向上。"""
    sleep(0.5)
    x, y = mid_pos
    distance = 100 if times > 0 else -100

    for _ in range(abs(times)):
        drag(hwnd, start_pos=(x, y), end_pos=(x, y + distance))
        sleep(0.5)


def click(
    hwnd: int,
    pos: tuple
) -> None:
    """在窗口客户区的指定坐标单击鼠标左键。"""
    checkStop()
    lparam = win32api.MAKELONG(*pos)
    win32gui.PostMessage(hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lparam)
    try:
        sleep(0.05)
    finally:
        win32gui.PostMessage(hwnd, win32con.WM_LBUTTONUP, 0, lparam)


def findTemplate(
    hwnd: int,
    cap: WindowCapture,
    template: np.ndarray,
    screenshot: np.ndarray | None = None,
    threshold: float = 0.90,
    offset: str = "mid",
    crop: tuple = (0.0, 1.0, 0.0, 1.0),
) -> tuple | None:
    """返回最佳模板匹配的点击坐标，匹配度低于阈值时返回 None。

    crop 按上、下、左、右指定窗口比例。传入的截图应已按该区域裁剪。
    offset 选取模板的上边缘、中点或下边缘往下 30 像素处。
    """
    w, h = getWindowSize(hwnd)
    if screenshot is None:
        screenshot = cap.grab()
        screenshot = screenshot[round(h * crop[0]):round(h * crop[1]), round(w * crop[2]):round(w * crop[3]), :]
    checkStop()
    res = cv2.matchTemplate(screenshot, template, cv2.TM_CCOEFF_NORMED)
    checkStop()

    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    if max_val < threshold:
        return None

    x, y = max_loc
    x += round(w * crop[2]) + template.shape[1] // 2
    y += round(h * crop[0])

    if offset == "mid":
        y += template.shape[0] // 2
    elif offset == "bottom":
        y += template.shape[0] + 30
    elif offset != "top":
        return None

    return x, y


def findText(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    target_text: str,
    screenshot: np.ndarray | None = None,
    crop: tuple = (0.0, 1.0, 0.0, 1.0)
) -> tuple | None:
    """返回首个包含目标文字的文本框中心坐标，未找到时返回 None。

    crop 按上、下、左、右指定窗口比例。传入的截图应已按该区域裁剪。
    """
    w, h = getWindowSize(hwnd)
    if screenshot is None:
        screenshot = cap.grab()
        screenshot = screenshot[round(h * crop[0]):round(h * crop[1]), round(w * crop[2]):round(w * crop[3]), :]
    result = ocr.predict(screenshot)
    checkStop()
    if not result[0]:
        return None
    for idx, line in enumerate(result[0]['rec_texts']):
        if target_text in line:
            box_corners = result[0]['rec_polys'][idx]
            mid_point = (
                round((box_corners[0][0] + box_corners[1][0]) / 2),
                round((box_corners[0][1] + box_corners[3][1]) / 2),
            )
            pos = (round(w * crop[2]) + mid_point[0], round(h * crop[0]) + mid_point[1])
            return pos
    return None


def clickTemplate(
    hwnd: int,
    cap: WindowCapture,
    template: np.ndarray,
    threshold: float = 0.90,
    offset: str = 'mid',
    crop: tuple = (0.0, 1.0, 0.0, 1.0),
) -> bool:
    """匹配模板并点击指定位置，返回是否找到并执行了点击。"""
    pos = findTemplate(hwnd, cap, template, threshold=threshold, offset=offset, crop=crop)
    if pos:
        click(hwnd, pos)
        sleep(1)
        return True
    return False


def clickText(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    target_text: str,
    crop: tuple = (0.0, 1.0, 0.0, 1.0)
) -> bool:
    """通过 OCR 查找目标文字，找到并点击后返回 True。"""
    pos = findText(hwnd, cap, ocr, target_text, crop=crop)
    if pos:
        click(hwnd, pos)
        sleep(1)
        return True
    return False


def waitAndClickTemplate(
    hwnd: int,
    cap: WindowCapture,
    template: np.ndarray,
    threshold: float = 0.90,
    interval: float = 0,
    timeout: float = 10.0,
    crop: tuple = (0.0, 1.0, 0.0, 1.0),
) -> bool:
    """按指定间隔尝试匹配并点击模板，超时仍未匹配时返回 False。"""
    start_time = time.time()
    while True:
        if time.time() - start_time > timeout:
            return False
        if clickTemplate(hwnd, cap, template, threshold=threshold, crop=crop):
            return True
        sleep(interval)


def waitAndClickText(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    target_text: str,
    interval: float = 0,
    timeout: float = 10.0,
    crop: tuple = (0.0, 1.0, 0.0, 1.0),
) -> bool:
    """按指定间隔识别并点击目标文字，超时仍未找到时返回 False。"""
    start_time = time.time()
    while True:
        if time.time() - start_time > timeout:
            return False
        if clickText(hwnd, cap, ocr, target_text, crop=crop):
            return True
        sleep(interval)


def resourcePath(relative_path: str) -> str:
    """从 PyInstaller 资源目录或源码项目根目录解析资源的绝对路径。"""
    base_path = getattr(sys, "_MEIPASS", _PROJECT_ROOT)
    return os.path.join(base_path, relative_path)


def generateGaussianPoints(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    num_points: int = 11
) -> list:
    """沿线段以中点为中心做高斯采样，将越界的采样点移回中点。"""
    x_mid, y_mid = (x1 + x2) // 2, (y1 + y2) // 2
    # 向量方向和长度
    vec = np.array([x2 - x1, y2 - y1])
    length = np.linalg.norm(vec)
    if length == 0:
        return [(x_mid, y_mid)] * num_points

    # 单位向量
    unit_vec = vec / length
    # 2σ = length/2，从正态分布采样
    t_values = np.random.normal(loc=0, scale=length / 4, size=num_points)

    # 如果超出 [-length/2, length/2]，则移到中点
    points = []
    for t in t_values:
        if abs(t) > length / 2:
            pt = np.array([x_mid, y_mid])
        else:
            pt = np.array([x_mid, y_mid]) + t * unit_vec
        points.append(tuple(np.round(pt).astype(int)))

    return points


def formatNumber(n: int) -> str:
    """将整数格式化为以空格分隔千位的字符串。"""
    return f"{n:,}".replace(",", " ")


if __name__ == "__main__":
    points = generateGaussianPoints(848, 744, 1367, 355, num_points=11)
    from matplotlib import pyplot as plt
    plt.figure(figsize=(10, 10))
    for pt in points:
        plt.scatter(pt[0], pt[1], color='blue')
    plt.xlim(0, 1920)
    plt.ylim(0, 1080)
    plt.gca().invert_yaxis()  # 反转y轴
    plt.title("Gaussian Points")
    plt.show()
