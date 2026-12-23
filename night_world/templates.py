"""
作者：Yuanl
日期：2024年12月22日
"""
import os
import pickle
from functools import cache

from common.utils import resourcePath, loadImage

BATTLE_TIMEOUT = 120   # 战斗时间
DIR = 'night_world'
TROOP_DIR = f'{DIR}/troop_imgs'
CONTROL_DIR = f'{DIR}/control_imgs'
RESOURCE_DIR = f'{DIR}/resource_imgs'

TROOPS = {
    '龙': 'dragon',
    '女巫': 'witch',
    '变异亡灵': 'fly',
}

TEMPLATES = {}


@cache
def getAxeTemplates() -> list:
    """首次识别圣水车上的斧子时加载模板，后续调用直接返回缓存。"""
    directory = TEMPLATES["axe"]
    axes = []
    for filename in os.listdir(directory):
        if not filename.endswith(".pkl"):
            continue
        with open(os.path.join(directory, filename), "rb") as f:
            axes.append(pickle.load(f))
    return axes


def loadTemplates() -> None:
    """加载夜世界模板并清空斧子模板缓存，供下次识别时重新读取。"""
    templates = {
        'victory_star': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'victory_star.png'))),
        'speed_up': loadImage(resourcePath(os.path.join(CONTROL_DIR, 'speed_up.png'))),

        'war_machine': loadImage(resourcePath(os.path.join(TROOP_DIR, 'battle_machine.png'))),
        'helicopter': loadImage(resourcePath(os.path.join(TROOP_DIR, 'helicopter.png'))),
        'dragon': loadImage(resourcePath(os.path.join(TROOP_DIR, 'dragon.png'))),
        'witch': loadImage(resourcePath(os.path.join(TROOP_DIR, 'witch.png'))),
        'fly': loadImage(resourcePath(os.path.join(TROOP_DIR, 'fly.png'))),
        'skill': loadImage(resourcePath(os.path.join(TROOP_DIR, 'skill.png'))),
        'machine_skill': loadImage(resourcePath(os.path.join(TROOP_DIR, 'machine_skill.png'))),

        'elixir_white': loadImage(resourcePath(os.path.join(RESOURCE_DIR, 'elixir_white.png'))),
        'elixir_red': loadImage(resourcePath(os.path.join(RESOURCE_DIR, 'elixir_red.png'))),
        'close': loadImage(resourcePath(os.path.join(RESOURCE_DIR, 'close.png'))),
        'axe': resourcePath(os.path.join(RESOURCE_DIR, 'axe'))
    }

    TEMPLATES.clear()
    TEMPLATES.update(templates)
    getAxeTemplates.cache_clear()


loadTemplates()

if __name__ == '__main__':
    for name in os.listdir(TEMPLATES['axe']):
        print(os.path.join(TEMPLATES['axe'], name))
