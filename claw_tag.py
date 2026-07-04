# -*- coding: utf-8 -*-
"""
Claw 2.0 Phase 2: Tag matching rules.
"""

TAG_RULES = {
    "商业/经济": ["商业", "经济", "投资", "理财", "财富", "创业", "赚钱", "生意", "副业", "搞钱", "财商", "金融"],
    "认知/思维": ["认知", "思维", "心理学", "社会学", "哲学", "人生智慧", "底层逻辑", "思维模式", "认知觉醒"],
    "个人成长": ["个人成长", "自我提升", "职场", "成长", "学习", "逆袭", "改变自己", "自律", "情商", "能力提升"],
    "情感/人性": ["情感", "人性", "人际关系", "社交", "恋爱", "婚姻", "家庭", "男人", "女人", "男女"],
    "搞笑/娱乐": ["搞笑", "娱乐", "爆笑", "沙雕", "幽默", "段子", "反转", "搞笑视频"],
    "健康/养生": ["健康", "养生", "健身", "减肥", "饮食", "睡眠", "中医", "心理", "情绪"],
    "科技/数码": ["科技", "数码", "手机", "电脑", "互联网", "AI", "人工智能", "新能源"],
}


def extract_tags(title: str) -> str:
    """Match tags from title keywords."""
    if not title:
        return ""
    title_lower = title.lower()
    matched = []
    for tag, keywords in TAG_RULES.items():
        for kw in keywords:
            if kw in title_lower:
                matched.append(tag)
                break
    return "/".join(matched) if matched else "其他"
