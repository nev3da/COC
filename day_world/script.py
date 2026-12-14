"""
作者：Yuanl
日期：2025年7月25日
"""
from paddleocr import PaddleOCR
from tqdm import tqdm
import time
import threading

from day_world.key_words import *
from common.utils import *


def buildArmy(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    number: int = 16
):
    if not matchOcrThenClick(hwnd, cap, ocr, "战斗", (2 / 3, 1, 0, 1 / 3)):
        logThenExit("未找到战斗按钮", fail_type='ocr')
    if not matchTemplateThenClick(hwnd, cap, TEMPLATES["build_army"]):
        logThenExit("未找到编辑军队按钮")
    time.sleep(1)
    # 删除所有部队
    click(hwnd, (1543, 208))
    waitUntilMatchThenClick(hwnd, cap, TEMPLATES["delete_confirm"], timeout=3)
    time.sleep(1)
    # 建造部队
    click(hwnd, (1000, 300))
    time.sleep(1)
    build_dragon_pos = getTemplatePos(hwnd, cap, TEMPLATES["build_dragon"])
    if not build_dragon_pos:
        drag(hwnd, (750, 650), (450, 650))
        time.sleep(1)
        build_dragon_pos = getTemplatePos(hwnd, cap, TEMPLATES["build_dragon"])
        if not build_dragon_pos:
            logThenExit("未找到建造龙按钮")
    for _ in range(number):
        click(hwnd, build_dragon_pos)
        time.sleep(0.1)
    time.sleep(1)
    # 返回
    click(hwnd, (1000, 300))
    time.sleep(1)
    # 删除所有法术
    click(hwnd, (1222, 430))
    waitUntilMatchThenClick(hwnd, cap, TEMPLATES["delete_confirm"], timeout=3)
    time.sleep(1)
    # 建造法术
    click(hwnd, (1000, 520))
    time.sleep(1)
    build_bat_pos = getTemplatePos(hwnd, cap, TEMPLATES["build_bat"])
    if not build_bat_pos:
        logThenExit("未找到建造蝙蝠法术按钮")
    for _ in range(11):
        click(hwnd, build_bat_pos)
        time.sleep(0.1)
    time.sleep(1)
    # 返回
    click(hwnd, (1000, 300))
    time.sleep(1)
    # 删除所有攻城武器
    click(hwnd, (1543, 430))
    waitUntilMatchThenClick(hwnd, cap, TEMPLATES["delete_confirm"], timeout=3)
    time.sleep(1)
    # 建造攻城武器
    click(hwnd, (1427, 520))
    time.sleep(1)
    build_airship_pos = getTemplatePos(hwnd, cap, TEMPLATES["build_airship"])
    if build_airship_pos:
        for _ in range(3):
            click(hwnd, build_airship_pos)
            time.sleep(0.1)
    else:
        logThenExit("未找到建造攻城气球按钮", quit=False)
    time.sleep(1)
    # 返回
    click(hwnd, (1000, 300))
    time.sleep(1)
    # 结束建造
    if not waitUntilMatchThenClick(hwnd, cap, TEMPLATES["build_end"], timeout=3):
        logThenExit("未找到结束建造按钮")
    time.sleep(1)
    click(hwnd, (1500, 500))
    time.sleep(2)


def matchOpponent(
    hwnd: int,
    cap: WindowCapture,
    time_limit: float = 10.0
):
    time.sleep(1)
    start_time = time.time()
    while True:
        if time.time() - start_time >= time_limit:
            return False
        logger.info(f"正在匹配对手：[{time.time() - start_time:.2f}/{time_limit:.2f}]")
        if getTemplatePos(hwnd, cap, TEMPLATES['next'], crop=(1 / 2, 1.0, 2 / 3, 1.0)):
            return True
        time.sleep(1)


def detectOpponentResources(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    gold: int = 0,
    elixir: int = 0,
    oil: int = 0
):
    if gold + elixir + oil == 0:
        return True
    time.sleep(1)
    w, h = getWindowSize(hwnd)
    scr = cap.grab()[round(h * 1 / 7) - 10:round(h * 1 / 3) - 30, :round(1 / 7 * w), :]
    # cv2.imwrite("debug_opponent_resources.png", cv2.cvtColor(scr, cv2.COLOR_RGB2BGR))
    # 识别资源
    idx = 0
    result = ocr.predict(scr)
    try:
        op_gold, op_elixir, op_oil = 0, 0, 0
        for line in result[0]['rec_texts']:
            idx += 1
            if idx == 1:
                op_gold = int(''.join(c for c in line if c.isdigit()))
                if gold > op_gold:
                    logger.info(f"对手金币不足：{formatInt(op_gold)} < {formatInt(gold)}")
                    return False
            elif idx == 2:
                op_elixir = int(''.join(c for c in line if c.isdigit()))
                if elixir > op_elixir:
                    logger.info(f"对手圣水不足：{formatInt(op_elixir)} < {formatInt(elixir)}")
                    return False
            elif idx == 3:
                op_oil = int(''.join(c for c in line if c.isdigit()))
                if oil > op_oil:
                    logger.info(f"对手黑油不足：{formatInt(op_oil)} < {formatInt(oil)}")
                    return False
            else:
                return False
    except Exception as e:
        logger.error(f"资源检测失败：{e}")
        return False
    logger.info(f"对手资源：金币 {formatInt(op_gold)}, 圣水 {formatInt(op_elixir)}, 黑油 {formatInt(op_oil)}")
    return True


def checkCastleCake(
    hwnd: int,
    cap: WindowCapture,
):
    if waitUntilMatchThenClick(hwnd, cap, TEMPLATES["castle_cake"], threshold=0.95, timeout=1, crop=(0.5, 1, 2 / 3, 1)):
        if waitUntilMatchThenClick(hwnd, cap, TEMPLATES["castle_confirm"], timeout=2):
            time.sleep(1)
            # 可能没有设置援军
            if matchTemplateThenClick(hwnd, cap, TEMPLATES["castle_cancel"]):
                logger.warning("未设置援军")
            else:
                logger.info("设置援军成功")
        else:
            logThenExit("未找到援军确认按钮")


def attack(
    hwnd: int,
    cap: WindowCapture,
    ocr: PaddleOCR,
    number: int,
    resource: tuple[int, int, int] = (0, 0, 0),
    event: threading.Event = None
):
    gold, elixir, oil = resource
    w, h = getWindowSize(hwnd)
    mid_pos = (w // 2, h // 2)
    while True:
        find = False
        if not matchOcrThenClick(hwnd, cap, ocr, "战斗", (2 / 3, 1, 0, 1 / 3)):
            logThenExit("未找到战斗按钮", fail_type='ocr')
        if not waitUntilMatchThenClick(hwnd, cap, TEMPLATES["search"], timeout=2, crop=(0, 1, 0, 1 / 3)):
            logThenExit("未找到搜索按钮")
        # 如果吃了部落城堡免费增援的蛋糕
        checkCastleCake(hwnd, cap)
        if not waitUntilMatchThenClick(hwnd, cap, TEMPLATES["attack"], timeout=2, crop=(2 / 3, 1, 2 / 3, 1)):
            logThenExit("未找到战斗按钮")
        # 寻找对手
        while matchOpponent(hwnd, cap):
            if event and event.is_set():
                return
            # 检测对手资源
            if detectOpponentResources(hwnd, cap, ocr, gold, elixir, oil):
                logger.info("找到资源足够的对手")
                find = True
                break
            else:
                logger.info('搜索下一个对手')
                if not matchTemplateThenClick(hwnd, cap, TEMPLATES["next"]):
                    logThenExit("未找到搜索下一个对手按钮")
        # 规定时间内未找到对手（也可能是刚到时间就搜索到了）
        if not find:
            if not matchTemplateThenClick(hwnd, cap, TEMPLATES["backhome"]):
                # 没找到回营按钮，说明应该找到了对手
                time.sleep(5)
                if getTemplatePos(hwnd, cap, TEMPLATES["next"]):
                    # 确实找到了对手，继续战斗
                    logger.info("开始战斗")
                    break
                else:
                    # 没找到对手，也没找到回营按钮，说明界面异常了
                    logThenExit("未找到回营按钮")
            time.sleep(15)
        else:
            logger.info("开始战斗")
            break
    # 开打
    zoomOut(hwnd)
    shiftScreen(hwnd, mid_pos, -3)
    queen_pos = (870, 700)
    bbrking_pos = (1425, 275)
    warden_pos = ((queen_pos[0] + bbrking_pos[0]) // 2, (queen_pos[1] + bbrking_pos[1]) // 2)
    siege_weapon = True
    # 选攻城武器
    if not getTemplatePos(hwnd, cap, TEMPLATES["airship"]):
        if matchTemplateThenClick(hwnd, cap, TEMPLATES["switch"]):
            if not waitUntilMatchThenClick(hwnd, cap, TEMPLATES["switch_airship"], timeout=3):
                logThenExit("切换时未找到攻城气球", quit=False)
                siege_weapon = False
                click(hwnd, mid_pos)
        else:
            logThenExit("未找到切换按钮，无法切换到攻城气球", quit=False)
            siege_weapon = False

    # 放蛮王
    bbrking = getTemplatePos(hwnd, cap, TEMPLATES["bbrking"])
    if bbrking:
        click(hwnd, bbrking)
        time.sleep(0.5)
        click(hwnd, bbrking_pos)
    # 放飞龙公爵
    dragon_duke = getTemplatePos(hwnd, cap, TEMPLATES["dragon_duke"])
    if dragon_duke:
        click(hwnd, dragon_duke)
        time.sleep(0.5)
        click(hwnd, bbrking_pos)
    # 放龙，先放最右上角的
    dragons_pos = generateGaussianPoints(*queen_pos, *bbrking_pos, num_points=number)
    top_right_index = min(range(len(dragons_pos)), key=lambda i: dragons_pos[i][1])
    dragons_pos[0], dragons_pos[top_right_index] = dragons_pos[top_right_index], dragons_pos[0]
    dragon = getTemplatePos(hwnd, cap, TEMPLATES["dragon"])
    if dragon:
        click(hwnd, dragon)
        time.sleep(0.5)
        for pos in dragons_pos:
            click(hwnd, pos)
            time.sleep(0.1)
    # 放女王
        queen = getTemplatePos(hwnd, cap, TEMPLATES["archer_queen"])
        if queen:
            click(hwnd, queen)
            time.sleep(0.5)
            click(hwnd, queen_pos)
            # 放技能（穿云箭）
            time.sleep(0.5)
            click(hwnd, queen)
    # 放自定义兵种
    for (arm_name, count) in CUSTOM_TROOPS:
        arm_pos = generateGaussianPoints(*queen_pos, *bbrking_pos, num_points=count)
        arm = getTemplatePos(hwnd, cap, TEMPLATES[arm_name])
        if not arm:
            logThenExit(f"未识别到自定义兵种：{arm_name}", quit=False)
            continue
        click(hwnd, arm)
        time.sleep(0.5)
        for pos in arm_pos:
            click(hwnd, pos)
            time.sleep(0.1)
    # 放大守护者
    grand_warden = getTemplatePos(hwnd, cap, TEMPLATES["grand_warden"])
    if grand_warden:
        click(hwnd, grand_warden)
        time.sleep(0.5)
        click(hwnd, warden_pos)
    # 放亡灵王子
    minion_prince = getTemplatePos(hwnd, cap, TEMPLATES["minion_prince"])
    if minion_prince:
        click(hwnd, minion_prince)
        time.sleep(0.5)
        click(hwnd, warden_pos)
    # 放飞盾战神
    royal_champion = getTemplatePos(hwnd, cap, TEMPLATES["royal_champion"])
    if royal_champion:
        click(hwnd, royal_champion)
        time.sleep(0.5)
        click(hwnd, bbrking_pos)
    # 放飞艇
    if siege_weapon:
        airship = getTemplatePos(hwnd, cap, TEMPLATES["airship"])
        if airship:
            click(hwnd, airship)
            time.sleep(0.5)
            click(hwnd, warden_pos)
    # 放蝙蝠法术（14 = 11 + 3部落城堡）
    bats_pos = generateGaussianPoints(*queen_pos, *bbrking_pos, num_points=14)
    bat = getTemplatePos(hwnd, cap, TEMPLATES["bat"])
    if bat:
        click(hwnd, bat)
        time.sleep(0.5)
        for pos in bats_pos:
            click(hwnd, pos)
            time.sleep(0.1)

    # 等待几秒
    time.sleep(2)
    # 飞龙公爵放技能
    if dragon_duke:
        click(hwnd, dragon_duke)
    time.sleep(2)
    # 大守护者放技能（金身）
    if grand_warden:
        click(hwnd, grand_warden)
    time.sleep(0.5)
    # 飞盾战神放技能（火箭长矛）
    if royal_champion:
        click(hwnd, royal_champion)
    # 再等待几秒
    time.sleep(1)
    # 蛮王放技能（足球）
    if bbrking:
        click(hwnd, bbrking)
    time.sleep(0.5)
    # 亡灵王子放技能（减速法球）
    if minion_prince:
        click(hwnd, minion_prince)
    time.sleep(0.5)
    matchTemplateThenClick(hwnd, cap, TEMPLATES["speed_up"], crop=(0.0, 1, 2 / 3, 1.0))
    with tqdm(total=BATTLE_TIME, unit="秒") as pbar:
        start_time = time.time()
        last_time = time.time()
        destruction_time = time.time()
        destruction_rate = 0
        fail_msg = None
        while True:
            if getOcrPos(hwnd, cap, ocr, "选择一项奖励", crop=(0, 1 / 3, 1 / 3, 2 / 3)):
                click(hwnd, (485, 440))
                time.sleep(0.2)
                click(hwnd, (800, 440))
                time.sleep(0.2)
                click(hwnd, (1100, 440))
                destruction_time += 5
            if event and event.is_set():
                pbar.close()
                return
            limit_time = 5
            try:
                rate = int(destruction_rate)
                if rate > 97:
                    limit_time = 20
            except ValueError:
                pass
            # 如果摧毁率超过limit_time秒没有变化，结束战斗
            if time.time() - destruction_time > limit_time:
                if matchTemplateThenClick(hwnd, cap, TEMPLATES["giveup"]) or matchTemplateThenClick(hwnd, cap, TEMPLATES["end_fight"]):
                    if not waitUntilMatchThenClick(hwnd, cap, TEMPLATES["end_fight_confirm"], timeout=1):
                        fail_msg = last_match_fail.get()
                else:
                    fail_msg = last_match_fail.get()
            time.sleep(1)
            # 屏幕上出现了回营的按钮，可能是战斗自动结束，也可能是上述代码点击了“放弃战斗/结束战斗”，并确认后才出现的
            if matchTemplateThenClick(hwnd, cap, TEMPLATES["victory_back"]) or matchTemplateThenClick(hwnd, cap, TEMPLATES["receive"]):
                pbar.close()
                logger.info("战斗结束，回营")
                return
            else:
                if fail_msg:
                    logThenExit(f"未找到相应按钮", fail_msg=fail_msg)
            scr_shot = cap.grab()[round(h * 1 / 2):, round(w * 2 / 3):, :]
            result = ocr.predict(scr_shot)
            if result[0] and result[0]['rec_texts']:
                for text in result[0]['rec_texts']:
                    if '%' in text and destruction_rate != text.split('%')[0]:
                        destruction_rate = text.split('%')[0]
                        destruction_time = time.time()
            pbar.update(round(time.time() - last_time, 1))
            last_time = time.time()
            pbar.set_description(f"战斗中：{(time.time() - start_time):.1f}/{BATTLE_TIME}秒， 当前摧毁率：{destruction_rate}%")

def receiveVictoryStar(
    hwnd: int,
    cap: WindowCapture,
):
    bar_pos = getTemplatePos(hwnd, cap, TEMPLATES["victory_star_bar"])
    if bar_pos:
        for _ in range(4):
            click(hwnd, bar_pos)
            time.sleep(0.5)
        time.sleep(1)
        if waitUntilMatchThenClick(hwnd, cap, TEMPLATES["victory_star_continue"], timeout=5):
            logger.info("胜利之星已领取并关闭")
            time.sleep(5)
        else:
            logThenExit("未找到领取胜利之星继续按钮")

def receiveChest(
    hwnd: int,
    cap: WindowCapture,
):
    hammer_pos = getTemplatePos(hwnd, cap, TEMPLATES["chest"])
    if hammer_pos:
        for _ in range(4):
            click(hwnd, hammer_pos)
            time.sleep(0.5)
        time.sleep(1)
        if waitUntilMatchThenClick(hwnd, cap, TEMPLATES["chest_continue"], timeout=5):
            logger.info("宝箱已领取并关闭")
            time.sleep(5)
        else:
            logThenExit("未找到领取宝箱继续按钮")

def receiveTicket(
    hwnd: int,
    cap: WindowCapture,
):
    sword_pos = getTemplatePos(hwnd, cap, TEMPLATES["ticket"])
    if sword_pos:
        for _ in range(3):
            click(hwnd, sword_pos)
            time.sleep(0.5)
        time.sleep(1)
        if waitUntilMatchThenClick(hwnd, cap, TEMPLATES["ticket_continue"], timeout=5):
            logger.info("卡包已领取并关闭")
            time.sleep(5)
        else:
            logThenExit("未找到领取卡包继续按钮")


if __name__ == "__main__":
    pass