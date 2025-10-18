# --- 模块: action_strategies.py ---

import logging
import random
import numpy as np
from typing import Dict, Optional

from .state import HumanState


def gaussian_delay(mu: float, sigma: float, min_val: float = 0.05) -> float:
    """
    生成一个符合正态分布的延迟时间。
    mu: 均值 (期望的平均延迟)
    sigma: 标准差 (延迟的波动性)
    min_val: 最小延迟，防止出现负数或过小的值
    """
    # 生成原始延迟值
    raw_delay = np.random.normal(mu, sigma)
    # 确保不低于最小值
    clamped_delay = max(min_val, raw_delay)
    # 对最终结果进行四舍五入，模拟人类行为的“模糊”精度
    # return round(clamped_delay, random.randint(2, 3))
    return clamped_delay


class FollowUpActionProvider:
    """
    根据任务类型 (task_type) 决定后续动作。
    game_context 只作为特定任务下的补充判断依据。
    """

    def get_action(
        self, state: HumanState, task_type: str
    ) -> Optional[Dict]:
        """
        根据唯一的决策路径获取后续动作。
        """
        # 全局噪音：当"冲动值"超过阈值时，触发一个微小的、无意义的动作
        # 冲动值很高时，有30%概率触发
        is_impulsive = state.impulse_value > 0.95 and random.random() < 0.3
        is_not_decision_task = task_type != "attack_decision"

        if is_impulsive and is_not_decision_task:
            return self._handle_idle_noise(state)

        # 决策路径以 task_type 为主
        action_handlers = {
            "clearing_mobs": self._handle_clearing_mobs,
            "move_unit": self._handle_move_unit,
            "select_monster": self._handle_select_monster,
            "target_check": self._handle_target_check,
            "ownership_check": self._handle_ownership_check,
            "backup_alive_check": self._handle_backup_alive_check,
            "first_attack": self._handle_first_attack,
            "target_lost": self._handle_target_lost,
            "health_stuck": self._handle_health_stuck,
            "attack_loop": self._handle_attack_loop,
            "monster_killed": self._handle_monster_killed,
            "attack_decision": self._handle_attack_decision,
        }
        handler = action_handlers.get(task_type, self._handle_generic_mistake)
        return handler(state)

    def _handle_clearing_mobs(self, state: HumanState) -> Optional[Dict]:
        """处理清理小怪任务的后续动作。"""
        # game_context 已被移除，只执行常规的失误判断
        trigger_chance = (1 - state.focus) * 0.5 + state.fatigue * 0.3
        if random.random() < trigger_chance:
            action_type = random.choice(["repeat", "hesitate"])
            if action_type == "repeat":
                result = {
                    'type': 'mistake',
                    'action': 'repeat_last_action',
                    'params': {'reason': 'repeat_last_action'}
                }
                logging.debug(f"FollowUpActionProvider: 返回 {result}")
                return result
            else:
                result = {
                    'type': 'mistake',
                    'action': 'wait',
                    'params': {
                        'duration': gaussian_delay(0.5, 0.15),
                        'reason': 'target_switch_hesitation'
                    }
                }
                logging.debug(f"FollowUpActionProvider: 返回 {result}")
                return result
        logging.debug("FollowUpActionProvider: 未返回动作。")
        return None

    def _handle_move_unit(self, state: HumanState) -> Optional[Dict]:
        """处理移动单位任务的后续动作。"""
        trigger_chance = (1 - state.focus) * 0.4 + state.fatigue * 0.2
        if random.random() < trigger_chance:
            result = {
                'type': 'mistake',
                'action': 'random_click_nearby',
                'params': {'reason': 'random_click_nearby'}
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        logging.debug("FollowUpActionProvider: 未返回动作。")
        return None

    def _handle_generic_mistake(self, state: HumanState) -> Optional[Dict]:
        """处理通用后备失误。"""
        base_chance = 0.05
        focus_penalty = (1 - state.focus)**2 * 0.5
        fatigue_penalty = state.fatigue * 0.3
        emotion_penalty = 0.6 if state.emotion_state == 'frustrated' else 0
        trigger_chance = (
            base_chance + focus_penalty + fatigue_penalty + emotion_penalty
        )

        if random.random() < trigger_chance:
            # 根据新要求，通用后备动作固定为1到10秒的等待
            result = {
                'type': 'mistake',
                'action': 'wait',
                'params': {
                    'duration': gaussian_delay(4.5, 2.5, min_val=1.0),
                    'reason': 'generic_long_pause'
                }
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        logging.debug("FollowUpActionProvider: 未返回动作。")
        return None

    def _handle_select_monster(self, state: HumanState) -> Optional[Dict]:
        """
        对应注释: 选怪前后，实现一个概率性的随机时长度的延迟或者不延迟。
        """
        # 专注度低或疲劳时，有概率产生一个短暂的“思考”延迟
        if random.random() < (1 - state.focus) * 0.2 + state.fatigue * 0.1:
            result = {
                'type': 'habit',
                'action': 'wait',
                'params': {
                    'duration': gaussian_delay(0.3, 0.1),
                    'reason': 'selection_hesitation'
                }
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        logging.debug("FollowUpActionProvider: 未返回动作。")
        return None

    def _handle_target_check(self, state: HumanState) -> Optional[Dict]:
        """
        对应注释: game_context为"not_target"，产生一个可能性事件，进入了攻击循环。
        """
        # 这是一个关键的“失误”模拟：玩家选错了怪，但没反应过来，直接攻击了。
        # 这种失误在疲劳或分心时更容易发生。
        trigger_chance = 0.1 + state.fatigue * 0.2 + (1 - state.focus) * 0.3
        if random.random() < trigger_chance:
            result = {
                'type': 'mistake',
                'action': 'proceed_to_attack',  # 一个新的指令
                'params': {'reason': 'failed_to_notice_wrong_target'}
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        # 如果没有触发失误，则不返回任何指令，让主循环继续`continue`
        logging.debug("FollowUpActionProvider: 未返回动作。")
        return None

    def _handle_ownership_check(self, state: HumanState) -> Optional[Dict]:
        """
        对应注释: game_context为"not_owned"，产生一个可能性事件，进入了攻击循环。
        """
        # 与上面类似，但概率可能稍低，因为归属问题通常更明显
        trigger_chance = 0.05 + state.fatigue * 0.15 + (1 - state.focus) * 0.2
        if random.random() < trigger_chance:
            result = {
                'type': 'mistake',
                'action': 'proceed_to_attack',
                'params': {'reason': 'failed_to_notice_ownership'}
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        logging.debug("FollowUpActionProvider: 未返回动作。")
        return None

    def _handle_backup_alive_check(self, state: HumanState) -> Optional[Dict]:
        """
        对应注释: game_context为"have_died"，产生一个可能性事件，多按了几下攻击键。
        """
        # 发现目标已死，但下意识地多按了几下攻击
        trigger_chance = 0.2 + state.urgency * 0.3
        if random.random() < trigger_chance:
            result = {
                'type': 'mistake',
                'action': 'extra_attack_press',  # 新指令
                'params': {
                    'presses': random.randint(1, 3),
                    'reason': 'instinctive_attack_on_dead_target'
                }
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        logging.debug("FollowUpActionProvider: 未返回动作。")
        return None

    def _handle_first_attack(self, state: HumanState) -> Optional[Dict]:
        """
        对应注释: task_type为"first_attack"，可能什么都没做，也可能是又多按了几次攻击键或者又直接按了选怪键。
        """
        # 这是一个复合可能性的场景
        roll = random.random()
        # 30%概率多按几下攻击
        if roll < 0.3:
            result = {
                'type': 'habit',
                'action': 'extra_attack_press',
                'params': {
                    'presses': random.randint(1, 2),
                    'reason': 'attack_confirmation_press'
                }
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        # 10%概率误触了选怪键
        elif roll < 0.4:
            result = {
                'type': 'mistake',
                'action': 'accidental_select_monster',  # 新指令
                'params': {'reason': 'fat_finger_selection_key'}
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        # 60%概率什么都不做
        else:
            logging.debug("FollowUpActionProvider: 未返回动作。")
            return None

    def _handle_target_lost(self, state: HumanState) -> Optional[Dict]:
        """
        对应注释: 目标丢失，可能什么都没做，也可能是又多按了几次攻击键或者又直接按了选怪键。
        """
        # 与上面类似，但反应可能更激烈
        roll = random.random()
        # 40%概率多按几下攻击（试图把目标打出来）
        if roll < 0.4:
            result = {
                'type': 'mistake',
                'action': 'extra_attack_press',
                'params': {
                    'presses': random.randint(1, 3),
                    'reason': 'frantic_attack_on_lost_target'
                }
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        # 15%概率直接按选怪
        elif roll < 0.55:
            result = {
                'type': 'mistake',
                'action': 'accidental_select_monster',
                'params': {'reason': 'panic_selection'}
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        # 45%概率什么都不做（愣住了）
        else:
            logging.debug("FollowUpActionProvider: 未返回动作。")
            return None

    def _handle_health_stuck(self, state: HumanState) -> Optional[Dict]:
        """
        对应注释: 血量卡住，可能什么都没做，也可能是又多按了几次攻击键或者又直接按了选怪键。
        """
        # 玩家发现打不动怪，可能会烦躁地乱按
        roll = random.random()
        # 50%概率狂按攻击
        if roll < 0.5:
            result = {
                'type': 'mistake',
                'action': 'extra_attack_press',
                'params': {
                    'presses': random.randint(2, 4),
                    'reason': 'frustration_from_stuck_health'
                }
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        # 10%概率试图切换目标
        elif roll < 0.6:
            result = {
                'type': 'mistake',
                'action': 'accidental_select_monster',
                'params': {'reason': 'giving_up_and_switching_target'}
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        # 40%概率什么都不做（观察情况）
        else:
            logging.debug("FollowUpActionProvider: 未返回动作。")
            return None

    def _handle_attack_loop(self, state: HumanState) -> Optional[Dict]:
        """
        对应注释: 攻击/技能决策，根据任务状态计算出一个概率是否要进行强制一次攻击或者多次攻击或者不强制攻击。
        """
        # 模拟常规攻击中的节奏变化，可能会有额外的攻击冲动
        # 紧迫感越高，越可能连击
        # 增加一个基础触发概率，让行为更多样
        trigger_chance = 0.05 + state.urgency * 0.25
        if random.random() < trigger_chance:
            result = {
                'type': 'habit',
                'action': 'extra_attack_press',
                'params': {
                    'presses': 1,
                    'reason': 'attack_rhythm_burst'
                }
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        logging.debug("FollowUpActionProvider: 未返回动作。")
        return None

    def _handle_attack_decision(self, state: HumanState) -> Optional[Dict]:
        """
        处理攻击决策之间的停顿，模拟真人的“呼吸感”。
        """
        # 专注度高、不疲劳的时候，有较高概率出现自然的攻击间歇
        base_chance = 0.80  # 进一步提高触发概率
        focus_bonus = state.focus * 0.1
        fatigue_penalty = state.fatigue * 0.2
        trigger_chance = base_chance + focus_bonus - fatigue_penalty

        roll = random.random()
        if roll < trigger_chance:
            # 12% 的概率触发一次长的“失神”停顿
            if random.random() < 0.12:
                result = {
                    'type': 'mistake',
                    'action': 'wait',
                    'params': {
                        'duration': gaussian_delay(3.5, 0.7, min_val=2.5),
                        # 增加平均时长和波动
                        'reason': 'distracted_pause'
                    }
                }
                logging.debug(f"FollowUpActionProvider: 返回 {result}")
                return result
            # 68% 的概率是常规等待 (调整比例以适应新的失神概率)
            elif random.random() < 0.68:
                result = {
                    'type': 'habit',
                    'action': 'wait',
                    'params': {
                        'duration': gaussian_delay(0.8, 0.3, min_val=0.3),
                        # 增加平均时长和波动
                        'reason': 'natural_attack_pause'
                    }
                }
                logging.debug(f"FollowUpActionProvider: 返回 {result}")
                return result
            # 20% 的概率是微小移动 (调整比例以适应新的失神概率)
            else:
                result = {
                    'type': 'habit',
                    'action': 'tiny_mouse_move',
                    'params': {'reason': 'pre_attack_adjustment'}
                }
                logging.debug(f"FollowUpActionProvider: 返回 {result}")
                return result

        logging.debug("FollowUpActionProvider: 未返回动作。")
        return None

    def _handle_idle_noise(self, state: HumanState) -> Optional[Dict]:
        """生成微小的、无意义的噪音动作，模仿人类的下意识行为。"""
        noise_type = random.choice(["mouse_jiggle", "key_tap"])

        if noise_type == "mouse_jiggle":
            return {
                'type': 'habit',
                'action': 'tiny_mouse_move',
                'params': {'reason': 'idle_noise_jiggle'}
            }
        
        if noise_type == "key_tap":
            # 模拟快速按下并释放一个无关紧要的键
            return {
                'type': 'habit',
                'action': 'quick_key_press',
                'params': {
                    'key': random.choice(['shift', 'ctrl', 'alt']),
                    'reason': 'idle_noise_key_tap'
                }
            }
        return None

    def _handle_monster_killed(self, state: HumanState) -> Optional[Dict]:
        """
        对应注释: 怪物死亡，game_state变成"loot_opportunity", game_context为"boss_dead"。
        这个主要由主循环处理状态变化，这里只模拟可能的后续动作。
        """
        # 战斗结束后可能会有一个短暂的停顿来确认死亡或准备拾取
        if random.random() < 0.8:  # 很高概率会停一下
            result = {
                'type': 'habit',
                'action': 'wait',
                'params': {
                    'duration': gaussian_delay(0.4, 0.1),
                    'reason': 'post_combat_loot_check_pause'
                }
            }
            logging.debug(f"FollowUpActionProvider: 返回 {result}")
            return result
        logging.debug("FollowUpActionProvider: 未返回动作。")
        return None
