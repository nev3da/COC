"""
作者：yuanl
日期：2024年12月22日
"""
from paddleocr import PaddleOCR
from tqdm import tqdm
import time

from night_world.templates import BATTLE_TIMEOUT, TEMPLATES, TROOPS, getAxeTemplates
from common.stop_controller import sleep
from common.log import logger
from common.utils import (
    WindowCapture,
    click,
    findText,
    findTemplate,
    getWindowSize,
    clickText,
    clickTemplate,
    panView,
    waitAndClickTemplate,
    waitAndClickText,
    zoomOut,
)


def _findElixirCart(hwnd: int, cap: WindowCapture) -> tuple | None:
    """在同一帧中依次匹配白底圣水、红底圣水和斧子，返回坐标或 None。"""
    screenshot = cap.grab()
    for key in ("elixir_white", "elixir_red"):
        pos = findTemplate(hwnd, cap, TEMPLATES[key], screenshot, threshold=0.8)
        if pos:
            return pos

    for axe in getAxeTemplates():
        pos = findTemplate(hwnd, cap, axe, screenshot, threshold=0.75)
        if pos:
            return pos
    return None


def collectElixir(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR
) -> None:
    """定位圣水车，尝试收集圣水并关闭收集窗口。"""
    w, h = getWindowSize(hwnd)
    mid_pos = (w // 2, h // 2)
    zoomOut(hwnd)
    panView(hwnd, mid_pos, 3)
    sleep(1)
    logger.info("识别圣水车")
    while True:
        cart_pos = _findElixirCart(hwnd, cap)
        if not cart_pos:
            logger.warning("未找到圣水车")
            return

        click(hwnd, cart_pos)
        sleep(1)
        logger.info("识别收集和关闭按钮")
        close_pos = findTemplate(hwnd, cap, TEMPLATES["close"])
        if close_pos:
            break
        logger.info("识别到了圣水瓶，重新识别圣水车")

    # 如果找到收集按钮就点一下，没找到可能是因为圣水满了，收集按钮变灰，识别不到，所以直接点关闭
    collect_pos = findText(hwnd, cap, ocr, "收集", crop=(30 / 37, 7 / 8, 12 / 17, 19 / 25))
    if collect_pos:
        logger.info("收集圣水")
        click(hwnd, collect_pos)
        sleep(1)
    logger.info("关闭")
    click(hwnd, close_pos)


def waitForOpponent(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    time_limit: float = 15.0,
) -> bool:
    """通过 OCR 检查限时内是否出现开战倒计时。"""
    sleep(1)
    start_time = time.time()
    logger.info("正在匹配对手")
    while True:
        if time.time() - start_time >= time_limit:
            return False
        if findText(hwnd, cap, ocr, "开战倒计时", crop=(0.0, 1 / 3, 1 / 3, 2 / 3)):
            return True
        sleep(1)


def findOpponent(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    max_attempts: int = 5,
) -> None:
    """反复搜索直到匹配到对手，每轮连续失败后等待 30 秒再试。"""
    while True:
        for _ in range(max_attempts):
            if not clickText(hwnd, cap, ocr, "战斗", crop=(0.5, 1.0, 0.0, 0.5)):
                raise RuntimeError("未找到战斗按钮")
            if not waitAndClickText(hwnd, cap, ocr, "立即寻找", crop=(3 / 5, 7 / 10, 2 / 3, 5 / 6), timeout=2):
                raise RuntimeError("未找到搜索按钮")

            if not waitForOpponent(hwnd, cap, ocr):
                # 规定时间内未找到对手，取消后继续尝试
                clickText(hwnd, cap, ocr, "取消", crop=(40 / 47, 35 / 39, 9 / 19, 17 / 32))
                sleep(3)
                # 可能刚好在超时时匹配到了对手，或者刚好在（识别cancel，点击cancel）之间匹到了
                if not findText(hwnd, cap, ocr, "开战倒计时", crop=(0.0, 1 / 3, 1 / 3, 2 / 3)):
                    continue

            logger.info("开始战斗")
            return

        logger.warning(f"连续{max_attempts}次未找到对手，等半分钟再搜")
        sleep(30)


def attack(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    troop: str,
    troop_count: int,
) -> None:
    """搜索夜世界对手并执行第一阶段战斗，通关后继续第二阶段。"""
    w, h = getWindowSize(hwnd)
    mid_pos = (w // 2, h // 2)
    findOpponent(hwnd, cap, ocr)
    # 开打
    place_troops_pos = (870, 680)
    zoomOut(hwnd)

    def placeTroops() -> None:
        """调整视野，部署可用的英雄和指定兵种，并在使用女巫时释放技能。"""
        panView(hwnd, mid_pos, -3)
        # 如果第一阶段战争机器挂了，第二阶段直升机图像会自动高亮。因此先点一下
        sleep(0.5)
        click(hwnd, place_troops_pos)
        sleep(0.5)
        # 同一帧截屏复用
        screenshot = cap.grab()
        war_machine_pos = findTemplate(hwnd, cap, TEMPLATES["war_machine"], screenshot, threshold=0.9)
        if war_machine_pos:
            logger.info("放战争机器")
            click(hwnd, war_machine_pos)
            sleep(0.2)
            click(hwnd, place_troops_pos)
            sleep(0.2)
        else:
            helicopter_pos = findTemplate(hwnd, cap, TEMPLATES["helicopter"], screenshot, threshold=0.9)
            if helicopter_pos:
                logger.info("放直升机")
                click(hwnd, helicopter_pos)
                sleep(0.2)
                click(hwnd, place_troops_pos)
                sleep(0.2)

        troop_pos = findTemplate(hwnd, cap, TEMPLATES[TROOPS[troop]], screenshot, offset="top")
        if troop_pos:
            logger.info(f"放{troop}")
            click(hwnd, troop_pos)
            sleep(0.2)
            click(hwnd, place_troops_pos)
            sleep(0.2)
            for _ in range(troop_count):
                click(hwnd, place_troops_pos)
                sleep(0.2)
        if troop == "女巫":
            logger.info("女巫放技能")
            for _ in range(troop_count):
                clickTemplate(hwnd, cap, TEMPLATES["skill"], offset='bottom')
                sleep(0.5)

    def runPhase(phase: int) -> bool:
        """执行当前阶段的战斗，进入下一阶段时返回 True，回营时返回 False。"""
        placeTroops()
        phase_start = time.time()
        last_time = phase_start
        with tqdm(total=BATTLE_TIMEOUT, unit="秒") as pbar:
            while True:
                if time.time() - phase_start >= BATTLE_TIMEOUT:
                    raise RuntimeError(f"超过战斗时间上限（{BATTLE_TIMEOUT}秒），可能界面出了问题")
                if clickText(hwnd, cap, ocr, "回营", crop=(17 / 21, 7 / 8, 11 / 24, 5 / 9)):
                    pbar.close()
                    logger.info(f"第{phase}阶段战斗结束，用时：{time.time() - phase_start:.1f}秒")
                    logger.info("回营")
                    return False
                if (phase == 1) and findText(hwnd, cap, ocr, "开战倒计时", crop=(0.0, 1 / 3, 1 / 3, 2 / 3)):
                    pbar.close()
                    logger.info(f"第{phase}阶段战斗结束，用时：{time.time() - phase_start:.1f}秒")
                    return True
                clickTemplate(hwnd, cap, TEMPLATES["machine_skill"], offset='bottom')
                sleep(1)
                clickTemplate(hwnd, cap, TEMPLATES["speed_up"], crop=(0.0, 1, 2 / 3, 1.0))
                sleep(1)
                now = time.time()
                pbar.update(round(now - last_time, 1))
                last_time = now
                pbar.set_description(f"第{phase}阶段战斗中：{now - phase_start:.1f}/{BATTLE_TIMEOUT}秒")

    if not runPhase(1):
        return
    logger.info("进入二阶段")
    sleep(2)
    runPhase(2)


def attackThenRetreat(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    troop: str,
) -> None:
    """匹配对手后尝试投放一个指定兵种，随后放弃战斗并回营。"""
    w, h = getWindowSize(hwnd)
    mid_pos = (w // 2, h // 2)
    findOpponent(hwnd, cap, ocr)
    # 开打
    place_troops_pos = (mid_pos[0], mid_pos[1] + 230)
    zoomOut(hwnd)
    # 屏幕下移
    panView(hwnd, mid_pos, -3)
    # 放一个兵
    troop_pos = findTemplate(hwnd, cap, TEMPLATES[TROOPS[troop]], offset="top")
    if troop_pos:
        logger.info(f"放{troop}")
        click(hwnd, troop_pos)
        sleep(0.2)
        click(hwnd, place_troops_pos)
        sleep(0.2)

    if not waitAndClickText(hwnd, cap, ocr, "放弃", crop=(17 / 25, 18 / 25, 2 / 49, 4 / 39), timeout=2):
        raise RuntimeError("未找到放弃按钮")
    if not waitAndClickText(hwnd, cap, ocr, "确定", crop=(39 / 64, 7 / 10, 4 / 7, 13 / 20), timeout=2):
        raise RuntimeError("未找到确认按钮")
    if not waitAndClickText(hwnd, cap, ocr, "回营", crop=(17 / 21, 7 / 8, 11 / 24, 5 / 9), timeout=2):
        raise RuntimeError("未找到回营按钮")
    logger.info("回营")


if __name__ == "__main__":
    pass
