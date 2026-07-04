# -*- coding: utf-8 -*-
"""
Claw 自定义筛选规则
仅保留 ≥ 阈值点赞数的视频
"""

# 全局阈值（会被外部动态修改）
MIN_LIKES_THRESHOLD = 100000


def condition_filter(data: dict) -> bool:
    """
    筛选函数：只保留 ≥ MIN_LIKES_THRESHOLD 的视频

    Args:
        data: 视频数据字典

    Returns:
        bool: True=保留, False=过滤掉
    """
    likes = data.get("digg_count", 0) or data.get("statistics", {}).get("digg_count", 0)

    if likes < MIN_LIKES_THRESHOLD:
        return False

    return True


def set_threshold(threshold: int):
    """动态设置阈值"""
    global MIN_LIKES_THRESHOLD
    MIN_LIKES_THRESHOLD = threshold
