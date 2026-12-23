"""
作者：Yuanl
日期：2025年7月25日
"""
import os
import re
import secrets
import string
from pathlib import Path

import cv2
import numpy as np

from common.utils import resourcePath, loadImage
from common.log import logger

BATTLE_TIMEOUT = 300  # 主世界仅用作进度条总秒数，实际结束时机由战斗状态和摧毁率决定。
DIR = 'day_world'
TROOP_DIR = f'{DIR}/troop_imgs'
CONTROL_DIR = f'{DIR}/control_imgs'
CUSTOM_TROOP_DIR = Path(resourcePath(os.path.join(DIR, 'custom_troops')))

TEMPLATES = {}
CUSTOM_TROOPS: list = []


def customTroopFiles(directory: Path) -> list[Path]:
    """管理窗口与出兵使用相同的文件顺序，保留格式有误的图片供用户修正。"""
    files = (p for p in directory.glob('*') if p.suffix.lower() == '.png' and '@' in p.stem and p.is_file())
    return sorted(files, key=lambda p: p.name.casefold())


def _usedTroopNames(current: Path | None = None) -> set[str]:
    """自定义名称以磁盘为准，编辑时只排除当前文件，仍检查内置模板。"""
    builtin = TEMPLATES.keys() - {name for name, _ in CUSTOM_TROOPS}
    names = {key.casefold() for key in builtin}
    for path in CUSTOM_TROOP_DIR.glob('*.png'):
        if path != current and path.is_file():
            names.add(path.stem.partition('@')[0].strip().casefold())
    return names


def newTroopName() -> str:
    """生成未占用的英文和数字组合。"""
    used = _usedTroopNames()
    while True:
        name = ''.join(secrets.choice(string.ascii_letters) for _ in range(6))
        name += ''.join(secrets.choice(string.digits) for _ in range(4))
        if name.casefold() not in used:
            return name


def customTroopPath(name: str, count: str, current: Path | None = None) -> Path:
    """新增和修改兵种时统一校验名称、数量和目标文件名。"""
    name = name.strip()
    if not name or re.search(r'[@<>:"/\\|?*\x00-\x1f]', name):
        raise ValueError('请填写兵种名称，不能包含 @ 或文件名非法字符')
    if not re.fullmatch(r'0*[1-9][0-9]*', count):
        raise ValueError('兵种数量必须是正整数')
    if name.casefold() in _usedTroopNames(current):
        raise ValueError('名称已被占用，请换一个名称')
    path = CUSTOM_TROOP_DIR / f'{name}@{int(count)}.png'
    if path.is_reserved():
        raise ValueError('请避开 Windows 保留文件名')
    return path


def saveCustomTroop(name: str, count: str, image: np.ndarray) -> Path:
    """按加载器的命名规则保存原始 BGR 选区，不覆盖已有图片。"""
    path = customTroopPath(name, count)
    if not image.size or not np.any(image != image[0, 0]):
        raise ValueError('选区没有图像细节，请重新框选兵种图标')
    ok, png = cv2.imencode('.png', image)
    if not ok:
        raise OSError('PNG 编码失败')
    CUSTOM_TROOP_DIR.mkdir(parents=True, exist_ok=True)
    # 只有独占创建成功后，写入失败时才能清理这个文件。
    file = path.open('xb')
    try:
        with file:
            file.write(png)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return path


def _loadCustomTroops(directory: Path, templates: dict) -> list:
    """按文件名顺序加载“名称@数量.png”到模板字典，返回兵种名称和数量列表。"""
    troops = []
    for path in customTroopFiles(directory):
        match = re.fullmatch(r'([^@]+)@(0*[1-9][0-9]*)', path.stem)
        if not match or not match[1].strip():
            logger.warning(f"[custom_troops] 请使用 名称@正整数.png，已跳过：{path.name}")
            continue
        key, count = match[1].strip(), int(match[2])
        if key in templates:
            logger.warning(f"[custom_troops] 模板名称重复，已跳过：{path.name}")
            continue
        try:
            templates[key] = loadImage(str(path))
        except (OSError, cv2.error):
            logger.warning(f"[custom_troops] 图片读取失败，已跳过：{path.name}")
            continue
        troops.append((key, count))
    return troops


def loadTemplates() -> None:
    """加载主世界模板和自定义兵种，原地更新字典和列表以保留已有引用。"""
    templates = {
        'build_dragon': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'build_dragon.png'))),
        'build_bat': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'build_bat.png'))),
        'build_airship': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'build_airship.png'))),
        'build_end': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'build_end.png'))),
        'return_home': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'return_home.png'))),
        'victory_star_bar': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'victory_star_bar.png'))),
        'victory_star_continue': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'victory_star_continue.png'))),
        'victory_star_receive': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'victory_star_receive.png'))),
        'receive': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'receive.png'))),
        'chest': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'chest.png'))),
        'chest_continue': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'chest_continue.png'))),
        'castle_cake': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'castle_cake.png'))),
        'castle_confirm': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'castle_confirm.png'))),
        'castle_cancel': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'castle_cancel.png'))),
        'ticket': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'ticket.png'))),
        'ticket_continue': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'ticket_continue.png'))),
        'speed_up': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'speed_up.png'))),
        'close_layout_editor': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'close_layout_editor.png'))),

        'archer_queen': loadImage(resourcePath(os.path.join(TROOP_DIR, 'archer_queen.png'))),
        'bbrking': loadImage(resourcePath(os.path.join(TROOP_DIR, 'bbrking.png'))),
        'grand_warden': loadImage(resourcePath(os.path.join(TROOP_DIR, 'grand_warden.png'))),
        'royal_champion': loadImage(resourcePath(os.path.join(TROOP_DIR, 'royal_champion.png'))),
        'minion_prince': loadImage(resourcePath(os.path.join(TROOP_DIR, 'minion_prince.png'))),
        'dragon_duke': loadImage(resourcePath(os.path.join(TROOP_DIR, 'dragon_duke.png'))),
        'dragon': loadImage(resourcePath(os.path.join(TROOP_DIR, 'dragon.png'))),
        'bat': loadImage(resourcePath(os.path.join(TROOP_DIR, 'bat.png'))),
        'airship': loadImage(resourcePath(os.path.join(TROOP_DIR, 'airship.png'))),
        'switch': loadImage(resourcePath(os.path.join(TROOP_DIR, 'switch.png'))),
        'switch_airship': loadImage(resourcePath(os.path.join(TROOP_DIR, 'switch_airship.png'))),
    }
    troops = _loadCustomTroops(CUSTOM_TROOP_DIR, templates)

    TEMPLATES.clear()
    TEMPLATES.update(templates)
    CUSTOM_TROOPS[:] = troops


loadTemplates()
