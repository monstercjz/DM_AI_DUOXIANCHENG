import logging
import random
import time
from core.dm_control import DmController
from config.config import settings
from humanizer.main_humanizer import HumanizedRandomizer
"""
本模块定义了所有具体的打怪策略。
每个策略函数都接收 DmController 的实例和相关的事件对象作为参数。
"""


class BaseStrategy:
    """
    所有打怪策略的基类 (父类)，采用数据驱动的设计。

    本类的核心是 `run()` 方法，它定义了一个通用的打怪算法骨架。
    流程中需要的具体数值 (如坐标、颜色、怪物名等) 都从 config.ini 文件中读取。
    这使得本类成为一个高度可配置的“打怪引擎”。

    子类可以继承本类，并通过重写 `select_monster`、`normal_attack` 等
    基础操作方法，来定义不同的攻击节奏和方式。
    """
    def __init__(self, dm: DmController, stop_event, pause_event):
        self.dm = dm
        self.stop_event = stop_event
        self.pause_event = pause_event
        self._load_game_settings()
        # 在基类中初始化 Humanizer，所有子类将自动继承
        avg_rhythm_ms = settings.get_int(
            'Humanization', 'avg_rhythm_ms', fallback=800
        )
        player_profile = settings.get(
            'Humanization', 'player_profile', fallback='pro_gamer'
        )
        initial_game_state = settings.get(
            'Humanization', 'initial_game_state', fallback='boss_fight'
        )
        self.humanizer = HumanizedRandomizer(
            avg_rhythm_ms=avg_rhythm_ms,
            player_profile=player_profile,
            initial_game_state=initial_game_state
        )

        # --- 初始化窗口角点坐标缓存 ---
        self._cached_top_left = None
        self._cached_top_left_fingerprint = None
        self._cached_top_right = None
        self._cached_top_right_fingerprint = None
        self._cached_bottom_left = None
        self._cached_bottom_left_fingerprint = None

    def humanized_sleep(self, duration: float):
        """
        执行一个带有人性化四舍五入的延迟。
        """
        # rounded_duration = round(duration, random.randint(2, 3))
        rounded_duration = duration
        time.sleep(rounded_duration)
        logging.debug(f"执行人性化等待: {rounded_duration:.2f}s")

    def _load_game_settings(self):
        """从 config.ini 加载所有游戏相关的设置。"""
        s = settings
        gs = 'GameSettings'
        self.target_monsters = s.get_list(gs, 'target_monsters', fallback=[])
        self.boss_monsters = s.get_list(gs, 'boss_monsters', fallback=[])
        self.monster_name_area_offset = s.get_tuple_int(
            gs, 'monster_name_area_offset'
        )
        self.monster_name_color = s.get(gs, 'monster_name_color')

        self.monster_health_color = s.get(gs, 'monster_health_color')

        # 新增：动态血条定位相关配置
        self.health_bar_anchor_pic = s.get(
            gs, 'health_bar_anchor_pic', fallback='小手机.bmp')
        self.health_bar_offset = s.get_tuple_int(
            gs, 'health_bar_offset', fallback=(240, -42))
        self.health_bar_size = s.get_tuple_int(
            gs, 'health_bar_size', fallback=(129, 1))

        # 为死亡判断加载新的配置项
        self.death_anchor_pic = s.get(
            gs, 'death_anchor_pic', fallback='小手机.bmp'
        )
        self.death_check_offset = s.get_tuple_int(
            gs, 'death_check_offset', fallback=(240, -42)
        )
        self.death_status_color = s.get(
            gs, 'death_status_color', fallback='101410-000000'
        )
        self.monster_alive_status_color = s.get(
            gs, 'monster_alive_status_color', fallback='ff4d39-000000'
        )

        self.combat_map_name = s.get(gs, 'combat_map_name')
        self.map_name_area = s.get_tuple_int(gs, 'map_name_area')
        self.map_name_color = s.get(gs, 'map_name_color')

        self.player_health_point = s.get_tuple_int(gs, 'player_health_point')
        self.player_health_full_color = s.get(gs, 'player_health_full_color')
        self.player_mana_point = s.get_tuple_int(gs, 'player_mana_point')
        self.player_mana_full_color = s.get(gs, 'player_mana_full_color')
        self.health_potion_key = s.get(gs, 'health_potion_key')
        self.mana_potion_key = s.get(gs, 'mana_potion_key')

        # 怪物假死状态检测
        self.monster_health_stuck_check_enabled = s.get_boolean(
            gs, 'monster_health_stuck_check_enabled', fallback=True
        )
        self.monster_health_stuck_duration = s.get_int(
            gs, 'monster_health_stuck_duration', fallback=5
        )

        # --- 加载新的策略控制开关 ---
        self.check_map_enabled = s.get_boolean(
            gs, 'check_map_enabled', fallback=True)
        self.replenish_status_enabled = s.get_boolean(
            gs, 'replenish_status_enabled', fallback=True)
        self.target_monster_check_enabled = s.get_boolean(
            gs, 'target_monster_check_enabled', fallback=True)
        self.use_skills_enabled = s.get_boolean(
            gs, 'use_skills_enabled', fallback=True)
        self.perform_monster_selection_enabled = s.get_boolean(
            'MonsterHunting', 'PerformMonsterSelectionEnabled', fallback=True
        )

        # --- 加载专业级战斗判断设置 ---
        self.monster_ownership_check_enabled = s.get_boolean(
            gs, 'monster_ownership_check_enabled', fallback=True)
        self.monster_ownership_color = s.get(
            gs, 'monster_ownership_color', fallback="FFFFFF-000000")
        self.monster_ownership_area = s.get_tuple_int(
            gs, 'monster_ownership_area', fallback=(81, 81, 174, 101))

        self.target_lost_check_enabled = s.get_boolean(
            gs, 'target_lost_check_enabled', fallback=True)
        self.target_lost_pic = s.get(
            gs, 'target_lost_pic', fallback="小手机.bmp")
        
        # --- 新增：目标丢失文字识别配置 ---
        self.target_lost_text = s.get(
            gs, 'target_lost_text',
            fallback="请选择目标后再使用该技能|无效目标|该技能无法对自己使用"
        )
        self.target_lost_color = s.get(
            gs, 'target_lost_color', fallback="00ffff-000000"
        )
        self.target_lost_area = s.get_tuple_int(
            gs, 'target_lost_area', fallback=(0, 0, 2000, 2000)
        )

        self.force_attack_interval = s.get_int(
            gs, 'force_attack_interval', fallback=5)
        self.monster_alive_check_enabled = s.get_boolean(
            gs, 'monster_alive_check_enabled', fallback=True)
        
        # --- 新增：窗口定位图片 ---
        self.window_bottom_left_pic = s.get(
            gs, 'window_bottom_left_pic', fallback='左下角_16.bmp')
        self.window_top_right_pic = s.get(
            gs, 'window_top_right_pic', fallback='右上角_16.bmp')
        self.window_top_left_pic = s.get(
            gs, 'window_top_left_pic', fallback='左上角_16.bmp')  # 新增左上角定位图片
        
        # --- 新增：安全区地图图片配置 ---
        self.safe_map_pics = s.get(
            gs, 'safe_map_pics', fallback='苏州_16.bmp'
        )

        # --- 新增：玩家坐标识别配置 ---
        self.coords_offset = s.get_tuple_int(
            gs, 'coords_offset', fallback=(-38, -26))
        self.coords_x_size = s.get_tuple_int(
            gs, 'coords_x_size', fallback=(78, 10))
        self.coords_y_size = s.get_tuple_int(
            gs, 'coords_y_size', fallback=(45, 10))
        self.coords_color = s.get(
            gs, 'coords_color', fallback='ffff73-000000')
        
        # 新增：红名怪物颜色配置
        self.red_monster_color = s.get(
            gs, 'red_monster_color', fallback='FF0000-000000')
        self.red_monster_pic = s.get(
            gs, 'red_monster_pic', fallback='地图怪物标识_16.bmp')
        
        # --- 新增：移动判断配置 ---
        self.player_move_check_interval_ms = s.get_int(
            gs, 'player_move_check_interval_ms', fallback=300
        )
        # --- 新增：随机选怪概率配置 ---
        self.random_select_monster_chance = s.get_int(
            gs, 'random_select_monster_chance', fallback=35
        )

    def reset_window_corners_cache(self):
        """清空所有缓存的窗口角点坐标和指纹。"""
        logging.debug("重置窗口角点坐标缓存。")
        self._cached_top_left = None
        self._cached_top_left_fingerprint = None
        self._cached_top_right = None
        self._cached_top_right_fingerprint = None
        self._cached_bottom_left = None
        self._cached_bottom_left_fingerprint = None

    def select_monster(self):
        """【子类必须实现】选择一个怪物作为攻击目标。"""
        raise NotImplementedError

    def normal_attack(self):
        """【子类必须实现】执行一次普通攻击。"""
        raise NotImplementedError

    def use_skills(self):
        """【子类可选实现】使用一个或多个技能。"""
        pass

    def is_target_monster(self):
        """
        通过查找定位图标并根据其相对偏移区域来识别怪物名称，
        判断当前目标是否是需要攻击的怪物，并检查它是否为BOSS。
        返回一个元组 (is_target, is_boss)。
        """
        is_target = False
        is_boss = False

        # 步骤1: 获取基准坐标
        base_x, base_y = self.get_window_top_left_corner()

        # 步骤2: 处理获取坐标失败的情况
        if base_x is None:
            logging.warning("怪物名称识别: 未能获取窗口左上角坐标，无法识别怪物。")
            return is_target, is_boss

        # 步骤3: 计算动态的OCR区域
        x1 = base_x + self.monster_name_area_offset[0]
        y1 = base_y + self.monster_name_area_offset[1]
        x2 = base_x + self.monster_name_area_offset[2]
        y2 = base_y + self.monster_name_area_offset[3]
        
        dynamic_area = (x1, y1, x2, y2)

        # 步骤4: 在动态计算出的区域内进行OCR
        recognized_text = self.dm.ocr_ex(
            dynamic_area[0],
            dynamic_area[1],
            dynamic_area[2],
            dynamic_area[3],
            self.monster_name_color,
            0.9
        )

        if not recognized_text:
            logging.info(f"在区域 {dynamic_area} 未能识别到怪物名称。")
            return is_target, is_boss

        logging.info(f"在区域 {dynamic_area} 识别到怪物名称: {recognized_text}")

        # 步骤5: 检查是否为目标怪物或BOSS
        for name in self.target_monsters:
            if name in recognized_text:
                logging.info(f"确认为目标怪物: {name}")
                is_target = True
                break

        for name in self.boss_monsters:
            if name in recognized_text:
                logging.info(f"确认为BOSS: {name}")
                is_boss = True
                break
        
        if not is_target:
            logging.info("当前目标不是需要攻击的怪物。")

        return is_target, is_boss

    def is_monster_dead(self):
        """
        通过查找定位图标并检查其相对偏移点的颜色来判断怪物是否死亡。
        所有参数均由配置文件驱动，增强了健壮性和可维护性。
        """
        # 步骤1: 获取基准坐标（复用已优化的缓存函数）
        x, y = self.get_window_top_left_corner()

        # 步骤2: 处理获取坐标失败的情况
        if x is None:
            logging.warning(
                "怪物死亡判断: 未能获取窗口左上角坐标，无法判断怪物状态。"
            )
            return False

        # 步骤3: 计算要检查的颜色点的坐标
        check_x = x + self.death_check_offset[0]
        check_y = y + self.death_check_offset[1]

        # 步骤4: 比较颜色
        is_dead = self.dm.cmp_color(
            check_x, check_y, self.death_status_color, 0.9
        ) == 0

        # 步骤5: 记录日志并返回结果
        if is_dead:
            logging.info(
                f"怪物死亡判断: 在({x},{y})找到图标, "
                f"相对点({check_x},{check_y})颜色匹配，判断为已死亡。"
            )
            return True
        else:
            # 为了方便调试，记录下实际颜色
            actual_color = self.dm.get_color(check_x, check_y)
            logging.info(
                f"怪物死亡判断: 在({x},{y})找到图标, "
                f"但相对点({check_x},{check_y})颜色不匹配 "
                f"(期望: {self.death_status_color}, 实际: {actual_color})，"
                "判断为存活。"
            )
            return False

    def is_monster_alive(self):
        """
        通过查找定位图标并检查其相对偏移点的颜色来判断怪物是否存活。
        与 is_monster_dead 类似，但检查的是存活状态的颜色。
        """
        # 步骤1: 获取基准坐标（复用已优化的缓存函数）
        x, y = self.get_window_top_left_corner()

        if x is None:
            logging.warning(
                "怪物存活判断: 未能获取窗口左上角坐标，无法判断怪物状态。"
            )
            return True  # 获取失败时，为避免中断攻击，暂时判断为存活

        check_x = x + self.death_check_offset[0]
        check_y = y + self.death_check_offset[1]

        is_alive = self.dm.cmp_color(
            check_x, check_y, self.monster_alive_status_color, 0.9
        ) == 0

        if is_alive:
            logging.info(
                f"怪物存活判断: 在({x},{y})找到图标, "
                f"相对点({check_x},{check_y})颜色匹配，判断为存活。"
            )
            return True
        else:
            actual_color = self.dm.get_color(check_x, check_y)
            logging.info(
                f"怪物存活判断: 在({x},{y})找到图标, "
                f"但相对点({check_x},{check_y})颜色不匹配 "
                f"(期望: {self.monster_alive_status_color}, 实际: {actual_color})，"
                "判断为已死亡。"
            )
            return False

    def is_in_combat_map(self):
        """
        判断是否在打怪地图。
        通过查找配置的“安全区”图片来反向判断。
        如果找到任何一个安全区图片，则认为不在战斗地图。
        """
        # 查找安全区图片
        x, y = self.dm.find_pic(
            0, 0, 2000, 2000, self.safe_map_pics, "000000", 0.9, 0
        )

        if x != -1 and y != -1:
            logging.info(
                f"检测到安全区地图图片 '{self.safe_map_pics}' 在 ({x}, {y})，"
                "判断为不在战斗地图。"
            )
            return False  # 找到安全区图片，所以不在战斗地图
        else:
            logging.info("未检测到安全区地图图片，判断为在战斗地图。")
            return True  # 未找到安全区图片，所以认为在战斗地图

    def check_and_replenish_status(self):
        """检查并补充状态 (由配置驱动)。"""

        # 检查血量
        health_color = self.dm.get_color(
            self.player_health_point[0], self.player_health_point[1])
        if health_color.lower() != self.player_health_full_color.lower():
            self.dm.key_press_str(self.health_potion_key)
            logging.info(f"血量不足，按下 '{self.health_potion_key}' 补充。")
            self.humanized_sleep(0.5)

        # 检查蓝量
        mana_color = self.dm.get_color(
            self.player_mana_point[0], self.player_mana_point[1])
        if mana_color.lower() != self.player_mana_full_color.lower():
            self.dm.key_press_str(self.mana_potion_key)
            logging.info(f"蓝量不足，按下 '{self.mana_potion_key}' 补充。")
            self.humanized_sleep(0.5)

    def _get_single_bar_health(self, base_x, base_y, y_offset=0):
        """
        计算单条血条的血量百分比。
        :param base_x: 基准图标的X坐标
        :param base_y: 基准图标的Y坐标
        :param y_offset: 当前血条相对于基准偏移的Y轴额外偏移量
        :return: 单条血条的血量百分比 (0-100)
        """
        # 2. 根据偏移和尺寸计算血条的精确搜索区域
        x1 = base_x + self.health_bar_offset[0]
        y1 = base_y + self.health_bar_offset[1] + y_offset
        x2 = x1 + self.health_bar_size[0]
        y2 = y1 + self.health_bar_size[1]

        logging.debug(
            f"计算单条血条，Y偏移: {y_offset}, 搜索区域: ({x1}, {y1}, {x2}, {y2})")

        # 3. 在动态计算出的区域内查找血条颜色
        coords = self.dm.find_color_ex(
            x1, y1, x2, y2, self.monster_health_color, 0.9, 0)

        if not coords:
            logging.debug(f"在Y偏移 {y_offset} 处未找到血条颜色，返回血量 0%。")
            return 0

        # 4. 解析坐标并计算血量百分比
        x_coords_str = coords.split('|')[0]
        x_coords = [int(c) for c in x_coords_str.split(',') if c]

        if not x_coords:
            logging.debug(f"在Y偏移 {y_offset} 处未能解析出有效的X坐标，返回血量 0%。")
            return 0

        first_x = min(x_coords)
        last_x = max(x_coords)
        current_width = last_x - first_x + 1
        total_width = self.health_bar_size[0]

        if total_width <= 0:
            return 0
            
        health_percentage = (current_width / total_width) * 100
        logging.debug(f"Y偏移 {y_offset} 处计算出的血量: {health_percentage:.2f}%")
        return health_percentage

    def get_monster_health(self):
        """
        获取怪物总血量百分比。
        支持单血条和多血条（最多3条）的怪物。
        """
        logging.debug("--- 开始计算怪物总血量 ---")

        # 1. 获取基准坐标（复用已优化的缓存函数）
        base_x, base_y = self.get_window_top_left_corner()

        if base_x is None:
            logging.warning("获取怪物血量失败: 未能获取窗口左上角坐标。")
            return 0
        
        logging.debug(f"使用左上角坐标 ({base_x}, {base_y}) 作为血条定位基准。")

        # Y轴相对偏移量，根据用户反馈，消耗顺序是从下往上（偏移大的先消失）
        # 所以我们将列表反转，从偏移量最大的开始检查
        y_offsets = getattr(self, 'health_bar_y_offsets', [0, 6, 12])
        y_offsets.sort(reverse=True)  # [12, 6, 0] or [6, 0] etc.

        num_bars = len(y_offsets)
        
        # 从下往上（偏移从大到小）检查每一根血条
        for i, offset in enumerate(y_offsets):
            health = self._get_single_bar_health(base_x, base_y, offset)
            
            # 只要找到一根有血的血条，就可以计算总血量并返回
            if health > 0:
                # `remaining_bars` 代表包括当前这根在内，还有几根满血条
                # 例如，3根血条时，检查到最下面一根(i=0)，则总血量是 200 + 当前血量
                # 检查到中间一根(i=1)，则总血量是 100 + 当前血量
                remaining_bars = num_bars - 1 - i
                total_health = (remaining_bars * 100) + health
                
                logging.info(
                    f"在偏移 {offset} 找到血量 {health:.2f}%。 "
                    f"剩余血条数: {remaining_bars}。 "
                    f"总血量: {total_health:.2f}%"
                )
                logging.debug("--- 结束计算怪物血量 ---")
                return total_health

        # 如果所有配置的血条都找不到颜色（血量为0），则返回0
        logging.debug("所有配置的血条偏移处均未找到血量，返回 0%。")
        logging.debug("--- 结束计算怪物血量 ---")
        return 0

    def is_monster_owned(self):
        """【待实现】判断怪物归属，防止攻击不属于自己的怪物。"""
        # 默认返回True，表示怪物可攻击，需要后续实现具体逻辑
        return True

    def is_target_lost(self):
        """通过查找特定的屏幕提示文字来判断目标是否丢失。"""
        x, y = self.dm.find_str(
            self.target_lost_area[0], self.target_lost_area[1],
            self.target_lost_area[2], self.target_lost_area[3],
            self.target_lost_text,
            self.target_lost_color,
            0.9
        )

        if x != -1 and y != -1:
            logging.warning(f"检测到目标丢失提示，坐标: ({x}, {y})")
            return True
        
        return False

    def get_window_bottom_left_corner(self):
        """
        通过查找配置的图片来定位窗口的左下角坐标。
        使用带指纹验证的缓存机制以提高性能和可靠性。
        :return: (x, y) 坐标元组，如果找不到则返回 (None, None)。
        """
        if self._cached_bottom_left:
            x, y = self._cached_bottom_left
            current_color = self.dm.get_color(x, y)
            if current_color == self._cached_bottom_left_fingerprint:
                logging.debug(f"使用缓存的左下角坐标: ({x}, {y})")
                return self._cached_bottom_left
            else:
                logging.warning(
                    f"左下角坐标缓存失效: "
                    f"期望颜色 {self._cached_bottom_left_fingerprint}, "
                    f"实际颜色 {current_color}。将重新查找。"
                )
                self.reset_window_corners_cache()

        x, y = self.dm.find_pic(
            0, 0, 2000, 2000, self.window_bottom_left_pic, "000000", 0.9, 0)

        if x != -1 and y != -1:
            logging.info(
                f"找到窗口左下角 '{self.window_bottom_left_pic}' at ({x}, {y})")
            self._cached_bottom_left = (x, y)
            self._cached_bottom_left_fingerprint = self.dm.get_color(x, y)
            logging.debug(
                f"新的左下角坐标 ({x}, {y}) 已缓存，"
                f"指纹颜色: {self._cached_bottom_left_fingerprint}"
            )
            return x, y
        else:
            logging.warning(
                f"未能找到窗口左下角图片 '{self.window_bottom_left_pic}'。")
            return None, None

    def get_window_top_right_corner(self):
        """
        通过查找配置的图片来定位窗口的右上角坐标。
        使用带指纹验证的缓存机制以提高性能和可靠性。
        :return: (x, y) 坐标元组，如果找不到则返回 (None, None)。
        """
        if self._cached_top_right:
            x, y = self._cached_top_right
            current_color = self.dm.get_color(x, y)
            if current_color == self._cached_top_right_fingerprint:
                logging.debug(f"使用缓存的右上角坐标: ({x}, {y})")
                return self._cached_top_right
            else:
                logging.warning(
                    f"右上角坐标缓存失效: "
                    f"期望颜色 {self._cached_top_right_fingerprint}, "
                    f"实际颜色 {current_color}。将重新查找。"
                )
                self.reset_window_corners_cache()

        x, y = self.dm.find_pic(
            0, 0, 2000, 2000, self.window_top_right_pic, "000000", 0.9, 0)

        if x != -1 and y != -1:
            logging.info(
                f"找到窗口右上角 '{self.window_top_right_pic}' at ({x}, {y})")
            self._cached_top_right = (x, y)
            self._cached_top_right_fingerprint = self.dm.get_color(x, y)
            logging.debug(
                f"新的右上角坐标 ({x}, {y}) 已缓存，"
                f"指纹颜色: {self._cached_top_right_fingerprint}"
            )
            return x, y
        else:
            logging.warning(
                f"未能找到窗口右上角图片 '{self.window_top_right_pic}'。")
            return None, None

    def get_window_top_left_corner(self):
        """
        通过查找配置的图片来定位窗口的左上角坐标。
        使用带指纹验证的缓存机制以提高性能和可靠性。
        :return: (x, y) 坐标元组，如果找不到则返回 (None, None)。
        """
        if self._cached_top_left:
            x, y = self._cached_top_left
            # 增加指纹验证
            current_fingerprint = self.dm.get_color(x, y)
            if current_fingerprint == self._cached_top_left_fingerprint:
                logging.debug(f"使用缓存的左上角坐标: ({x}, {y})")
                return self._cached_top_left
            else:
                logging.warning(
                    f"左上角坐标缓存失效: "
                    f"期望颜色 {self._cached_top_left_fingerprint}, "
                    f"实际颜色 {current_fingerprint}。将重新查找。"
                )
                self.reset_window_corners_cache()

        # 如果缓存无效或不存在，则重新查找
        x, y = self.dm.find_pic(
            0, 0, 2000, 2000, self.window_top_left_pic, "000000", 0.9, 0)

        if x != -1 and y != -1:
            logging.info(
                f"找到窗口左上角 '{self.window_top_left_pic}' at ({x}, {y})")
            # 缓存新找到的坐标和指纹
            self._cached_top_left = (x, y)
            self._cached_top_left_fingerprint = self.dm.get_color(x, y)
            logging.debug(
                f"新的左上角坐标 ({x}, {y}) 已缓存，"
                f"指纹颜色: {self._cached_top_left_fingerprint}"
            )
            return x, y
        else:
            logging.warning(
                f"未能找到窗口左上角图片 '{self.window_top_left_pic}'。")
            return None, None

    def get_player_coords(self):
        """
        获取玩家当前在游戏内的X和Y坐标。
        通过动态定位和区域OCR实现。
        :return: (x, y) 坐标元组。如果识别失败，值为None。
        """
        base_x, base_y = self.get_window_top_right_corner()
        if base_x is None:
            logging.error("获取玩家坐标失败: 未能找到基准图标。")
            return None, None

        # 计算X坐标区域
        x1_x = base_x + self.coords_offset[0]
        y1_x = base_y + self.coords_offset[1]
        x2_x = x1_x + self.coords_x_size[0]
        y2_x = y1_x + self.coords_x_size[1]
        
        # 计算Y坐标区域
        x1_y = x2_x
        y1_y = y1_x
        x2_y = x1_y + self.coords_y_size[0]
        y2_y = y2_x

        # 识别坐标
        try:
            recognized_x = self.dm.ocr(
                x1_x, y1_x, x2_x, y2_x, self.coords_color, 0.9)
            recognized_y = self.dm.ocr(
                x1_y, y1_y, x2_y, y2_y, self.coords_color, 0.9)

            # 清理并转换识别结果
            x_val = int(recognized_x) if recognized_x else None
            y_val = int(recognized_y) if recognized_y else None
            
            if x_val is not None and y_val is not None:
                logging.info(f"成功获取玩家坐标: ({x_val}, {y_val})")
            return x_val, y_val
        except ValueError:
            logging.error(
                f"坐标OCR识别结果转换失败: X='{recognized_x}', Y='{recognized_y}'")
            return None, None
        except Exception as e:
            logging.error(f"识别玩家坐标时发生错误: {e}")
            return None, None

    def has_red_name_monster(self):
        """
        判断游戏内是否有红名怪物。
        实现方式:
        1. 优先通过查找特定图片 `地图怪物标识_16.bmp` 来进行全局判断。
        2. 如果图片未找到，则在动态计算的游戏区域内通过查找颜色来判断。
        Returns:
            bool: 如果找到红名怪物返回 True，否则返回 False。
        """
        # 1. 优先通过图片进行全局查找
        pic_x, pic_y = self.dm.find_pic(
            0, 0, 2000, 2000, self.red_monster_pic, "000000", 0.9, 0
        )
        if pic_x != -1 and pic_y != -1:
            logging.info(
                f"通过图片 '{self.red_monster_pic}' 发现红名怪物在 ({pic_x}, {pic_y})")
            return True

        # 2. 如果图片未找到，回退到在动态区域内进行颜色查找
        top_left_corner = self.get_window_top_left_corner()
        top_right_corner = self.get_window_top_right_corner()
        bottom_left_corner = self.get_window_bottom_left_corner()

        if (top_left_corner is None or top_right_corner is None or
                bottom_left_corner is None):
            logging.warning("未能获取到完整的窗口角点坐标，无法通过颜色判断红名怪物。")
            return False

        top_left_x, top_left_y = top_left_corner
        top_right_x, _ = top_right_corner
        _, bottom_left_y = bottom_left_corner

        search_x1 = top_left_x + 175
        search_y1 = top_left_y + 28
        search_x2 = top_right_x - 44
        search_y2 = bottom_left_y - 66

        logging.debug(
            f"在区域 ({search_x1}, {search_y1}, {search_x2}, {search_y2}) "
            f"查找红名怪物，颜色: {self.red_monster_color}"
        )

        found, x, y = self.dm.find_color(
            search_x1, search_y1, search_x2, search_y2,
            self.red_monster_color, 0.9, 0
        )

        if found:
            logging.info(f"通过颜色在区域内找到红名怪物，坐标: ({x}, {y})")
            return True
        
        logging.info("未通过图片或颜色发现红名怪物。")
        return False

    def is_player_moving(self):
        """
        通过在短时间内比较两次坐标来判断角色是否在移动。
        :return: bool: 如果角色在移动返回 True，否则返回 False。
        """
        # 第一次获取坐标
        coords1 = self.get_player_coords()
        if coords1 == (None, None):
            logging.warning("移动判断失败：第一次获取坐标失败。")
            return False  # 获取失败时，默认角色未移动

        # 等待一个短暂的时间间隔
        time.sleep(self.player_move_check_interval_ms / 1000.0)

        # 第二次获取坐标
        coords2 = self.get_player_coords()
        if coords2 == (None, None):
            logging.warning("移动判断失败：第二次获取坐标失败。")
            return False

        # 比较两次坐标
        if coords1 != coords2:
            logging.info(f"角色正在移动: {coords1} -> {coords2}")
            return True
        else:
            logging.info(f"角色静止: {coords1}")
            return False
    
    def should_perform_monster_selection(self) -> bool:
        """
        判断是否应该进行选怪。
        如果 PerformMonsterSelectionEnabled 为 False，则直接返回 True (强制选怪)。
        否则，综合考虑当前地图、是否有红名怪物以及随机概率。
        """
        # 1. 检查总开关是否开启
        if not self.perform_monster_selection_enabled:
            logging.debug("配置强制选怪，直接返回 True。")
            return True

        # 1. 如果不在战斗地图，则不进行选怪
        if not self.is_in_combat_map():
            logging.debug("不在战斗地图，不进行选怪。")
            return False

        # 2. 如果有红名怪物，则立即选怪
        if self.has_red_name_monster():
            logging.debug("检测到红名怪物，进行选怪。")
            return True

        # 3. 如果没有红名怪物，则有一定概率尝试选怪
        if random.randint(0, 100) <= self.random_select_monster_chance:
            logging.debug(
                f"未检测到红名怪物，但触发 {self.random_select_monster_chance}% 概率尝试选怪。")
            return True
        
        logging.debug("未检测到红名怪物，且未触发随机选怪。")
        return False

    def run(self):
        """
        执行完整的智能打-怪循环 (模板方法)。
        定义了所有策略通用的算法骨架。
        """
        logging.info("启动高级打怪策略...")
        last_action_success = True  # 初始状态假设为成功
        while not self.stop_event.is_set():
            self.pause_event.wait()
            if self.stop_event.is_set():
                break

            # --- 核心决策循环 ---
            # 每次循环开始时，都由 Humanizer 决定是否需要延迟或执行特殊操作
            current_game_state = ("combat_map" if self.is_in_combat_map()
                                  else "waiting_for_mobs")
            game_context = {}  # 暂时不添加 game_context，后续根据需要补充
            command = self.humanizer.wait(
                success=last_action_success,
                task_type="monster_hunting_loop",
                game_state=current_game_state,
                game_context=game_context
            )
            if command:
                self._handle_humanizer_command(command)

            # 步骤1: 检查是否应该进行选怪
            if self.should_perform_monster_selection():
                # 步骤1.1: 检查并补充状态 (如果需要)
                if self.replenish_status_enabled:
                    self.check_and_replenish_status()
                
                # humanizer.wait: 选怪前的思考
                command = self.humanizer.wait(
                    success=last_action_success,
                    task_type="select_monster",
                    game_state=current_game_state
                )
                if command:
                    self._handle_humanizer_command(command)

                # 步骤1.2: 选择怪物
                logging.info("开始选择怪物...")
                self.select_monster()

                # humanizer.wait: 选怪后的确认/反应延迟
                command = self.humanizer.wait(
                    success=True,  # 假设选怪动作本身是成功的
                    task_type="select_monster",
                    game_state=current_game_state
                )
                if command:
                    self._handle_humanizer_command(command)

                # 步骤1.3: 判断选择结果
                # 4.1 是否是目标怪物
                if (self.target_monster_check_enabled and
                        not self.is_target_monster()[0]):
                    logging.info("非目标怪物，重新选择。")
                    last_action_success = False
                    # humanizer.wait: 发现选错怪后的反应
                    command = self.humanizer.wait(
                        success=False,
                        task_type="target_check",
                        game_state=current_game_state,
                        game_context={"reason": "not_target"}
                    )
                    if command:
                        self._handle_humanizer_command(command)
                    continue
                
                # 如果成功选择了目标怪物，则认为操作成功
                last_action_success = True
                
                # humanizer.wait: 确认目标，并根据目标信息更新游戏状态
                is_target, is_boss = self.is_target_monster()
                new_game_state = "boss_fight" if is_boss else "normal_combat"
                command = self.humanizer.wait(
                    success=True,
                    task_type="target_confirm",
                    game_state=new_game_state
                )
                if command:
                    self._handle_humanizer_command(command)
                current_game_state = new_game_state  # 更新当前循环的游戏状态
            else:
                # 如果不应该选怪，则认为本次操作失败，并等待
                logging.debug("当前不满足选怪条件，等待...")
                last_action_success = False
                # 调用 humanizer.wait 来获取人性化延迟
                # 此时不进行选怪，可以视为一次“失败”的操作，让 humanizer 调整状态
                current_game_state = ("combat_map" if self.is_in_combat_map()
                                      else "waiting_for_mobs")
                game_context = {}
                self.humanizer.wait(
                    success=False,
                    task_type="no_monster_selected",
                    game_state=current_game_state,
                    game_context=game_context
                )
                continue

            # 4.2 怪物归属权
            if (self.monster_ownership_check_enabled and
                    not self.is_monster_owned()):
                logging.warning("怪物不属于自己，重新选择。")
                last_action_success = False
                command = self.humanizer.wait(
                    success=False,
                    task_type="ownership_check",
                    game_state=current_game_state,
                    game_context={"reason": "not_owned"}
                )
                if command:
                    self._handle_humanizer_command(command)
                continue

            # 4.3 备用存活检查
            should_run_backup_check = (
                self.monster_alive_check_enabled and
                not self.target_monster_check_enabled and
                not self.monster_ownership_check_enabled
            )
            if should_run_backup_check and not self.is_monster_alive():
                logging.info("备用检查: 怪物已死亡或未选择到目标，重新选择。")
                last_action_success = False
                command = self.humanizer.wait(
                    success=False,
                    task_type="backup_alive_check",
                    game_state=current_game_state,
                    game_context={"reason": "already_dead"}
                )
                if command:
                    self._handle_humanizer_command(command)
                continue

            # 如果所有检查都通过，说明成功选中目标
            last_action_success = True
            logging.info("锁定目标，开始攻击...")

            # 步骤5: 攻击循环
            logging.debug("进入攻击循环...")
            self.attack_loop(current_game_state)
            logging.debug("...退出攻击循环")

    def attack_loop(self, current_game_state: str):
        """
        独立的攻击循环，直到怪物死亡或目标丢失。
        """
        logging.info("------01------发起首次攻击...")
        self.normal_attack()  # 首先发起一次攻击
        command = self.humanizer.wait(
            success=True,
            task_type="first_attack",
            game_state=current_game_state
        )
        self._handle_humanizer_command(command)

        logging.info("------02------计算怪物血量第一次...")
        attack_start_time = time.time()
        last_health = self.get_monster_health()

        while not self.stop_event.is_set():
            self.pause_event.wait()
            if self.stop_event.is_set():
                break

            # 5.1 检查怪物是否死亡
            logging.info("------03------检查怪物是否死亡...")
            if self.is_monster_dead():
                logging.info("怪物已死亡，结束攻击循环。")
                command = self.humanizer.wait(
                    success=True,
                    task_type="monster_killed",
                    game_state=current_game_state
                )
                self._handle_humanizer_command(command)
                return

            # 5.2 检查目标是否丢失
            logging.info("------04------检查怪物是否丢失...")
            if self.target_lost_check_enabled and self.is_target_lost():
                logging.warning("目标丢失，中断攻击并重新选择。")
                command = self.humanizer.wait(
                    success=False,
                    task_type="target_lost",
                    game_state=current_game_state
                )
                self._handle_humanizer_command(command)
                return

            # 5.3 检查怪物血量是否卡住
            logging.info("------05------检查怪物血量是否卡住...")
            if self.monster_health_stuck_check_enabled:
                current_health = self.get_monster_health()
                if abs(current_health - last_health) < 1:
                    if (time.time() - attack_start_time >
                            self.monster_health_stuck_duration):
                        logging.warning(
                            f"怪物血量在 {self.monster_health_stuck_duration} "
                            "秒内几乎无变化，放弃目标。"
                        )
                        command = self.humanizer.wait(
                            success=False,
                            task_type="health_stuck",
                            game_state=current_game_state
                        )
                        self._handle_humanizer_command(command)
                        return
                else:
                    last_health = current_health
                    attack_start_time = time.time()
                    # 怪物血量正常下降，模拟一次常规攻击决策
                    command = self.humanizer.wait(
                        success=True,
                        task_type="attack_decision",
                        game_state=current_game_state,
                        game_context={"monster_health_percent": current_health}
                    )
                    self._handle_humanizer_command(command)

            # 5.4 攻击/技能决策
            # 模拟常规攻击循环中的决策
            command = self.humanizer.wait(
                success=True,
                task_type="attack_loop",
                game_state=current_game_state
            )
            self._handle_humanizer_command(command)
            # 可以在这里根据 command 的内容决定是普通攻击还是使用技能
            # 例如: if command.get('action') == 'use_skill_Q': self.use_skill_q()
            self.normal_attack()

    def _get_next_random_interval(
            self, base_interval, sigma_factor=0.25, min_interval=0.3,
            max_interval=None):
        """
        根据基准间隔，使用正态分布计算下一个随机间隔 (终极形态)。
        :param base_interval: 间隔的平均值 (mu)
        :param sigma_factor: 标准差系数，控制随机离散程度
        :param min_interval: 随机结果的最小下限保护值
        :param max_interval: (可选) 随机结果的最大上限保护值
        :return: 计算出的随机间隔时间（秒）
        """
        mu = base_interval
        sigma = mu * sigma_factor
        # 确保sigma有效，避免random.normalvariate错误
        if sigma <= 0:
            return mu
        
        # 生成正态分布的随机数
        delay = random.normalvariate(mu, sigma)
        
        # 应用下限保护
        delay = max(min_interval, delay)
        
        # 如果提供了上限，则应用上限保护
        if max_interval is not None:
            delay = min(delay, max_interval)
            
        # 对最终延迟进行四舍五入，模拟人类行为的“模糊”精度
        # return round(delay, random.randint(2, 3))
        return delay

    def _execute_action(self, action: str, params: dict):
        """
        执行由 Humanizer 指令解析出的具体游戏动作。
        """
        logging.info(f"--- 执行动作: {action} ---")
        if action == 'wait':
            duration = params.get('duration', 1.0)
            logging.info(f"--> 等待: {duration:.2f} 秒")
            self.humanized_sleep(duration)

        elif action == 'random_click_nearby':
            x, y = self.dm.get_cursor_pos()
            offset_x = random.randint(-30, 30)
            offset_y = random.randint(-30, 30)
            logging.info(f"--> 在 ({x}, {y}) 附近随机点击")
            self.dm.move_to(x + offset_x, y + offset_y)
            # 使用正态分布随机延迟
            delay = self._get_next_random_interval(
                base_interval=0.3, sigma_factor=0.2,
                min_interval=0.2, max_interval=0.4
            )
            self.humanized_sleep(delay)
            self.dm.left_click()

        elif action == 'extra_attack_press':
            presses = params.get('presses', 1)
            logging.info(f"--> 额外按攻击键 {presses} 次")
            for _ in range(presses):
                self.normal_attack()
                # 使用正态分布随机延迟
                delay = self._get_next_random_interval(
                    base_interval=0.15, sigma_factor=0.3,
                    min_interval=0.1, max_interval=0.8
                )
                logging.info(f"--> 等待 {delay} 秒")
                self.humanized_sleep(delay)

        elif action == 'select_monster':
            logging.info("--> 重新选择怪物")
            self.select_monster()
            # 使用正态分布随机延迟
            delay = self._get_next_random_interval(
                base_interval=0.3, sigma_factor=0.3,
                min_interval=0.2, max_interval=0.6
            )
            self.humanized_sleep(delay)

        else:
            logging.error(f"未知的动作指令: {action}")

    def _handle_humanizer_command(self, command: dict):
        """
        解析 Humanizer 返回的指令，并调用相应的动作执行函数。
        """
        if not command:
            return

        action_name = command.get('action')
        params = command.get('params', {})
        reason = params.get('reason', 'N/A')
        cmd_type = command.get('type', 'unknown').upper()

        logging.warning(
            f"!! [{cmd_type}] 收到指令: {action_name} (原因: {reason}) !!"
        )

        # --- 指令解析与动作分派 ---
        if action_name == 'wait':
            # 如果 params.get('duration') 为 None，则使用
            # _get_next_random_interval 生成
            duration_value = params.get('duration')
            if duration_value is None:
                # 使用 _get_next_random_interval 生成随机等待时间
                # 基础间隔设为 1.0 秒，标准差系数 0.3，最小 0.3 秒，最大 2.0 秒
                duration_value = self._get_next_random_interval(
                    base_interval=1.0, sigma_factor=0.3, min_interval=0.3,
                    max_interval=random.uniform(1.5, 2.5)  # 上限也是随机的
                )
            self.humanized_sleep(duration_value)

        elif action_name == 'random_click_nearby':
            self._execute_action('random_click_nearby', {})

        elif action_name == 'proceed_to_attack':
            # 特殊指令：此指令的意义在于“什么都不做”，让主循环继续。
            # 模拟了玩家没注意到错误，直接进行下一步的场景。
            logging.warning("--> [决策] 允许攻击流程继续")

        elif action_name == 'extra_attack_press':
            self._execute_action(
                'extra_attack_press', {'presses': params.get('presses')}
            )

        elif action_name == 'accidental_select_monster':
            self._execute_action('select_monster', {})

        elif action_name == 'repeat_last_action':
            # 为了兼容性，将旧指令映射到新的标准动作
            self._execute_action('select_monster', {})


class KillAndSwitchStrategy(BaseStrategy):
    """
    策略一：常规打怪策略。
    选定一个目标后，会一直攻击直到其死亡，然后再切换到下一个目标。
    """
    def select_monster(self):
        """选择怪物：按下数字键 2"""
        logging.info("选择怪物: 按下 2 键")
        self.dm.key_press('50')

    def normal_attack(self):
        """普通攻击：按下数字键 1"""
        logging.info("普通攻击: 按下 1 键")
        self.dm.key_press('49')


class SimplePullStrategy(KillAndSwitchStrategy):
    """
    策略二：引怪策略。
    在常规打怪的基础上，增加了使用F2技能进行引怪的逻辑。
    """
    # 继承了 KillAndSwitchStrategy 的选怪和普攻方式
    pass


class AssistCaptainStrategy(BaseStrategy):
    """策略三：协助队长"""
    def run(self):
        # TODO: 实现协助队长的具体逻辑
        logging.info("正在执行协助队长策略...")
        time.sleep(2)


class EmeiHealStrategy(BaseStrategy):
    """策略四：峨眉加血"""
    def run(self):
        logging.info("执行策略：峨眉加血")
        self.dm.key_press(0x73)  # F4
        time.sleep(1)


# 关键部分：策略映射字典
# 这个字典将整数ID与具体的策略类关联起来。
# monster_killer.py 会使用这个字典来根据从配置文件中读取的 attack_mode ID，
# 动态地选择并创建正确的策略类实例。
# 这种设计使得添加新策略变得非常简单：
# 1. 创建一个新的策略类，继承自 BaseStrategy。
# 2. 在下方字典中添加一个新的ID和类的映射。
# 3. 在UI (main_window.py) 的下拉框中添加相应的选项。
ATTACK_STRATEGIES = {
    1: KillAndSwitchStrategy,    # 模式1: 打死换怪
    2: SimplePullStrategy,       # 模式2: 简单拉怪
    3: AssistCaptainStrategy,    # 模式3: 协助队长
    4: EmeiHealStrategy,         # 模式4: 峨眉加血
}