"""
作者：Yuanl
日期：2025年7月25日
"""
from paddleocr import PaddleOCR
from tqdm import tqdm
import time

from day_world.templates import BATTLE_TIMEOUT, CUSTOM_TROOPS, TEMPLATES
from common.stop_controller import sleep
from common.log import logger
from common.utils import (
    WindowCapture,
    click,
    drag,
    formatNumber,
    generateGaussianPoints,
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


def buildArmy(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    dragon_count: int = 16
) -> None:
    """重新配置飞龙和蝙蝠法术，并在可用时训练攻城气球。"""
    if not clickText(hwnd, cap, ocr, "战斗", (2 / 3, 1, 0, 1 / 3)):
        raise RuntimeError("未找到战斗按钮")
    if not clickText(hwnd, cap, ocr, "编辑军队", (10 / 11, 34 / 35, 1 / 16, 1 / 8)):
        raise RuntimeError("未找到编辑军队按钮")
    sleep(1)
    # 删除所有部队
    click(hwnd, (1543, 208))
    waitAndClickText(hwnd, cap, ocr, "确定", crop=(8 / 13, 19 / 28, 11 / 20, 29 / 44), timeout=3)
    sleep(1)
    # 建造部队
    click(hwnd, (1000, 300))
    sleep(1)
    build_dragon_pos = findTemplate(hwnd, cap, TEMPLATES["build_dragon"])
    if not build_dragon_pos:
        drag(hwnd, (750, 650), (450, 650))
        sleep(1)
        build_dragon_pos = findTemplate(hwnd, cap, TEMPLATES["build_dragon"])
        if not build_dragon_pos:
            raise RuntimeError("未找到建造龙按钮")
    for _ in range(dragon_count):
        click(hwnd, build_dragon_pos)
        sleep(0.1)
    sleep(1)
    # 返回
    click(hwnd, (1000, 300))
    sleep(1)
    # 删除所有法术
    click(hwnd, (1222, 430))
    waitAndClickText(hwnd, cap, ocr, "确定", crop=(8 / 13, 19 / 28, 11 / 20, 29 / 44), timeout=3)
    sleep(1)
    # 建造法术
    click(hwnd, (1000, 520))
    sleep(1)
    build_bat_pos = findTemplate(hwnd, cap, TEMPLATES["build_bat"])
    if not build_bat_pos:
        raise RuntimeError("未找到建造蝙蝠法术按钮")
    for _ in range(11):
        click(hwnd, build_bat_pos)
        sleep(0.1)
    sleep(1)
    # 返回
    click(hwnd, (1000, 300))
    sleep(1)
    # 删除所有攻城武器
    click(hwnd, (1543, 430))
    waitAndClickText(hwnd, cap, ocr, "确定", crop=(8 / 13, 19 / 28, 11 / 20, 29 / 44), timeout=3)
    sleep(1)
    # 建造攻城武器
    click(hwnd, (1427, 520))
    sleep(1)
    build_airship_pos = findTemplate(hwnd, cap, TEMPLATES["build_airship"])
    if build_airship_pos:
        for _ in range(3):
            click(hwnd, build_airship_pos)
            sleep(0.1)
    else:
        logger.warning("未找到建造攻城气球按钮")
    sleep(1)
    # 返回
    click(hwnd, (1000, 300))
    sleep(1)
    # 结束建造
    if not waitAndClickTemplate(hwnd, cap, TEMPLATES["build_end"], timeout=3):
        raise RuntimeError("未找到结束建造按钮")
    sleep(1)
    click(hwnd, (1500, 500))
    sleep(2)


def waitForOpponent(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    time_limit: float = 10.0
) -> bool:
    """等待“下一个”按钮出现，据此判断是否在限时内匹配到对手。"""
    sleep(1)
    start_time = time.time()
    logger.info("正在匹配对手")
    while True:
        if time.time() - start_time >= time_limit:
            return False
        if findText(hwnd, cap, ocr, "下一个", crop=(2 / 3, 28 / 39, 31 / 35, 27 / 28)):
            return True
        sleep(1)


def detectOpponentResources(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    gold: int = 0,
    elixir: int = 0,
    oil: int = 0
) -> bool:
    """用 OCR 读取对手资源并判断是否通过筛选，门槛全为零时跳过识别。"""
    if gold + elixir + oil == 0:
        return True
    sleep(1)
    w, h = getWindowSize(hwnd)
    screenshot = cap.grab()[round(h * 2 / 17):round(h * 7 / 25), round(w * 3 / 59):round(w * 1 / 7), :]
    # cv2.imwrite("debug_opponent_resources.png", screenshot)
    # 识别资源
    idx = 0
    result = ocr.predict(screenshot)
    try:
        opponent_gold, opponent_elixir, opponent_oil = 0, 0, 0
        for line in result[0]['rec_texts']:
            idx += 1
            if idx == 1:
                opponent_gold = int(''.join(c for c in line if c.isdigit()))
                if gold > opponent_gold:
                    logger.info(f"对手金币不足：{formatNumber(opponent_gold)} < {formatNumber(gold)}")
                    return False
            elif idx == 2:
                opponent_elixir = int(''.join(c for c in line if c.isdigit()))
                if elixir > opponent_elixir:
                    logger.info(f"对手圣水不足：{formatNumber(opponent_elixir)} < {formatNumber(elixir)}")
                    return False
            elif idx == 3:
                opponent_oil = int(''.join(c for c in line if c.isdigit()))
                if oil > opponent_oil:
                    logger.info(f"对手黑油不足：{formatNumber(opponent_oil)} < {formatNumber(oil)}")
                    return False
            else:
                # return False
                break
    except Exception as e:
        logger.error(f"资源检测失败：{e}，跳过当前对手")
        return False
    logger.info(f"对手资源：金币 {formatNumber(opponent_gold)}, 圣水 {formatNumber(opponent_elixir)}, "
                f"黑油 {formatNumber(opponent_oil)}")
    return True


def checkCastleCake(hwnd: int, cap: WindowCapture) -> None:
    """检测城堡蛋糕入口，出现时尝试设置并确认援军。"""
    if not waitAndClickTemplate(hwnd, cap, TEMPLATES["castle_cake"], threshold=0.95, timeout=1, crop=(0.5, 1, 2 / 3, 1)):
        return
    if not waitAndClickTemplate(hwnd, cap, TEMPLATES["castle_confirm"], timeout=2):
        raise RuntimeError("未找到援军确认按钮")

    sleep(1)
    if clickTemplate(hwnd, cap, TEMPLATES["castle_cancel"]):
        logger.warning("未设置援军")
    else:
        logger.info("设置援军成功")


def _findOpponent(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    resource_thresholds: tuple,
) -> None:
    """按金币、圣水和黑油门槛搜索对手，匹配超时后尝试回营重搜。"""
    gold, elixir, oil = resource_thresholds
    while True:
        if not clickText(hwnd, cap, ocr, "战斗", (2 / 3, 1, 0, 1 / 3)):
            raise RuntimeError("未找到战斗按钮")
        if not waitAndClickText(hwnd, cap, ocr, "搜索对手", timeout=2, crop=(7 / 10, 37 / 50, 1 / 10, 3 / 16)):
            raise RuntimeError("未找到搜索按钮")
        # 现在如果吃了蛋糕，似乎会自动增援
        # checkCastleCake(hwnd, cap)
        if not waitAndClickText(hwnd, cap, ocr, "进攻", timeout=2, crop=(46 / 53, 56 / 61, 49 / 57, 14 / 15)):
            raise RuntimeError("未找到战斗按钮")

        while waitForOpponent(hwnd, cap, ocr):
            if detectOpponentResources(hwnd, cap, ocr, gold, elixir, oil):
                logger.info("找到资源足够的对手")
                return
            logger.info("搜索下一个对手")
            if not clickText(hwnd, cap, ocr, "下一个", crop=(2 / 3, 28 / 39, 31 / 35, 27 / 28)):
                raise RuntimeError("未找到搜索下一个对手按钮")

        # 匹配超时，回营后重新搜索。
        if clickTemplate(hwnd, cap, TEMPLATES["return_home"]):
            sleep(5)
            continue

        # 可能刚好在超时时匹配成功，沿用原逻辑直接开战。
        sleep(2)
        if findText(hwnd, cap, ocr, "下一个", crop=(2 / 3, 28 / 39, 31 / 35, 27 / 28)):
            return
        raise RuntimeError("未找到回营按钮")


def _switchAirship(hwnd: int, cap: WindowCapture, mid_pos: tuple) -> bool:
    """检查当前攻城机器，已选中或成功切换到攻城气球时返回 True。"""
    if findTemplate(hwnd, cap, TEMPLATES["airship"]):
        return True
    if not clickTemplate(hwnd, cap, TEMPLATES["switch"]):
        logger.warning("未找到切换按钮，无法切换到攻城气球")
        return False
    if not waitAndClickTemplate(hwnd, cap, TEMPLATES["switch_airship"], timeout=3):
        logger.warning("切换时未找到攻城气球")
        click(hwnd, mid_pos)
        return False
    return True


def _placeTroops(hwnd: int, cap: WindowCapture, dragon_count: int, siege_weapon: bool,
                 custom_troops_enabled: bool = True) -> dict:
    """按顺序出兵，返回释放技能所需的英雄按钮坐标，未找到的按钮记为 None。"""
    queen_pos = (870, 700)
    bbrking_pos = (1425, 275)
    warden_pos = ((queen_pos[0] + bbrking_pos[0]) // 2, (queen_pos[1] + bbrking_pos[1]) // 2)

    def placeSingle(name: str, pos: tuple) -> tuple | None:
        """选择单个单位并在指定位置部署，返回按钮坐标或 None。"""
        button = findTemplate(hwnd, cap, TEMPLATES[name])
        if button:
            click(hwnd, button)
            sleep(0.5)
            click(hwnd, pos)
        return button

    def placeGroup(name: str, positions: list) -> bool:
        """选中兵种或法术后依次点击各投放点，未找到按钮时返回 False。"""
        button = findTemplate(hwnd, cap, TEMPLATES[name])
        if not button:
            return False
        click(hwnd, button)
        sleep(0.5)
        for pos in positions:
            click(hwnd, pos)
            sleep(0.1)
        return True

    bbrking = placeSingle("bbrking", bbrking_pos)
    dragon_duke = placeSingle("dragon_duke", bbrking_pos)

    # 先放最右上角的龙。
    dragons_pos = generateGaussianPoints(*queen_pos, *bbrking_pos, num_points=dragon_count)

    def dragonY(i: int) -> int:
        """返回第 i 个投放点的纵坐标，用于选出最靠上的飞龙投放点。"""
        return dragons_pos[i][1]

    top_right_index = min(range(len(dragons_pos)), key=dragonY)
    dragons_pos[0], dragons_pos[top_right_index] = dragons_pos[top_right_index], dragons_pos[0]
    placeGroup("dragon", dragons_pos)
    queen = placeSingle("archer_queen", queen_pos)
    if queen:
        sleep(0.5)
        click(hwnd, queen)

    if custom_troops_enabled:
        for troop_name, count in CUSTOM_TROOPS:
            troop_positions = generateGaussianPoints(*queen_pos, *bbrking_pos, num_points=count)
            if not placeGroup(troop_name, troop_positions):
                logger.warning(f"未识别到自定义兵种：{troop_name}")

    grand_warden = placeSingle("grand_warden", warden_pos)
    minion_prince = placeSingle("minion_prince", warden_pos)
    royal_champion = placeSingle("royal_champion", bbrking_pos)
    if siege_weapon:
        placeSingle("airship", warden_pos)

    # 蝙蝠法术共 14 个，含部落城堡的 3 个。
    bats_pos = generateGaussianPoints(*queen_pos, *bbrking_pos, num_points=14)
    placeGroup("bat", bats_pos)
    return {
        "bbrking": bbrking,
        "dragon_duke": dragon_duke,
        "grand_warden": grand_warden,
        "minion_prince": minion_prince,
        "royal_champion": royal_champion,
    }


def _activateAbilities(hwnd: int, heroes: dict) -> None:
    """按预设顺序和时间间隔点击已识别的英雄按钮释放技能。"""
    for name, delay in (
        ("dragon_duke", 2),       # 飞龙公爵
        ("grand_warden", 2),      # 大守护者
        ("royal_champion", 0.5),  # 飞盾战神
        ("bbrking", 1),           # 蛮王
        ("minion_prince", 0.5),   # 亡灵王子
    ):
        sleep(delay)
        if heroes[name]:
            click(hwnd, heroes[name])


def _waitForBattleEnd(hwnd: int, cap: WindowCapture, ocr: PaddleOCR, w: int, h: int, heroes: dict) -> None:
    """监测摧毁率并处理奖励选择，进度停滞时尝试结束战斗并回营。"""
    with tqdm(total=BATTLE_TIMEOUT, unit="秒") as pbar:
        start_time = time.time()
        last_time = time.time()
        last_progress_time = time.time()
        destruction_rate = 0
        end_battle_failed = False
        while True:
            if findText(hwnd, cap, ocr, "选择一项奖励", crop=(0, 1 / 3, 1 / 3, 2 / 3)):
                sleep(0.5)
                click(hwnd, (485, 440))
                sleep(0.2)
                click(hwnd, (800, 440))
                sleep(0.2)
                click(hwnd, (1100, 440))
                last_progress_time += 5
                if destruction_rate == 0:
                    # 摧毁率是0说明第一次循环就出现了奖励，英雄技能可能被奖励挡住了，要再放一遍
                    _activateAbilities(hwnd, heroes)

            try:
                stall_timeout = 20 if int(destruction_rate) > 97 else 5
            except ValueError:
                stall_timeout = 5
            if time.time() - last_progress_time > stall_timeout:
                end_battle_clicked = (
                    clickText(hwnd, cap, ocr, "放弃", crop=(31 / 43, 41 / 53, 1 / 43, 6 / 49))
                    or clickText(hwnd, cap, ocr, "结束战斗", crop=(31 / 43, 41 / 53, 1 / 43, 6 / 49))
                )
                end_battle_failed = not end_battle_clicked or not waitAndClickText(
                    hwnd, cap, ocr, "确定", crop=(3 / 5, 21 / 31, 4 / 7, 17 / 26), timeout=1
                )
            sleep(1)

            # 屏幕上出现了回营的按钮，可能是战斗自动结束，也可能是上述代码点击了“放弃战斗/结束战斗”，并确认后才出现的
            if (
                clickText(hwnd, cap, ocr, "回营", crop=(5 / 6, 17 / 19, 7 / 15, 11 / 20))
                or clickText(hwnd, cap, ocr, "领取奖励", crop=(68 / 83, 9 / 10, 19 / 42, 25 / 46))
                # clickTemplate(hwnd, cap, TEMPLATES["receive"])
            ):
                pbar.close()
                logger.info("战斗结束，回营")
                return
            if end_battle_failed:
                raise RuntimeError("无法结束战斗，也未找到回营或领取按钮")
            screenshot = cap.grab()[round(h * 1 / 2):, round(w * 2 / 3):, :]
            result = ocr.predict(screenshot)
            if result[0] and result[0]['rec_texts']:
                for text in result[0]['rec_texts']:
                    rate, separator, _ = text.partition("%")
                    if separator and destruction_rate != rate:
                        destruction_rate = rate
                        last_progress_time = time.time()
            pbar.update(round(time.time() - last_time, 1))
            last_time = time.time()
            pbar.set_description(f"战斗中：{(time.time() - start_time):.1f}/{BATTLE_TIMEOUT}秒， 当前摧毁率：{destruction_rate}%")


def attack(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    dragon_count: int,
    resource_thresholds: tuple = (0, 0, 0),
    custom_troops_enabled: bool = True,
) -> None:
    """执行一场主世界战斗，包括搜索对手、部署部队、释放技能和回营。"""
    w, h = getWindowSize(hwnd)
    mid_pos = (w // 2, h // 2)
    _findOpponent(hwnd, cap, ocr, resource_thresholds)

    logger.info("开始战斗")
    zoomOut(hwnd)
    panView(hwnd, mid_pos, -3)
    siege_weapon = _switchAirship(hwnd, cap, mid_pos)
    heroes = _placeTroops(hwnd, cap, dragon_count, siege_weapon, custom_troops_enabled)
    _activateAbilities(hwnd, heroes)

    sleep(0.5)
    clickTemplate(hwnd, cap, TEMPLATES["speed_up"], crop=(0.0, 1, 2 / 3, 1.0))
    _waitForBattleEnd(hwnd, cap, ocr, w, h, heroes)


def claimRewards(hwnd: int, cap: WindowCapture, ocr: PaddleOCR) -> None:
    """战斗回营后依次检查宝箱、卡包和胜利之星。"""
    if findText(hwnd, cap, ocr, "阵形编辑器", crop=(1 / 31, 7 / 52, 38 / 93, 7 / 12)):
        sleep(1)
        clickTemplate(hwnd, cap, TEMPLATES["close_layout_editor"], crop=(0, 1 / 8, 7 / 8, 1))
        sleep(3)

    def _claimReward(name: str, template: str, continue_template: str, clicks: int) -> None:
        """找到奖励后按指定次数点击，再等待并点击对应的继续按钮。"""
        pos = findTemplate(hwnd, cap, TEMPLATES[template])
        if not pos:
            return

        for _ in range(clicks):
            click(hwnd, pos)
            sleep(0.5)
        sleep(1)
        if not waitAndClickTemplate(hwnd, cap, TEMPLATES[continue_template], timeout=5):
            raise RuntimeError(f"未找到领取{name}继续按钮")
        logger.info(f"{name}已领取并关闭")
        sleep(5)

    _claimReward("宝箱", "chest", "chest_continue", clicks=4)
    _claimReward("卡包", "ticket", "ticket_continue", clicks=3)

    # 胜利之星需要先检查领取按钮。
    clickText(hwnd, cap, ocr, "领取", crop=(3 / 4, 23 / 28, 19 / 40, 14 / 25))
    sleep(4)
    _claimReward("胜利之星", "victory_star_bar", "victory_star_continue", clicks=4)
    # victory_star_continue / chest_continue (9 / 11, 19 / 21, 31 / 70, 39 / 70)


if __name__ == "__main__":
    pass
