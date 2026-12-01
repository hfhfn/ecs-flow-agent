# -*- coding: utf-8 -*-
"""
YAML 应用 Actions 模块

导出所有自定义Action供flowagent框架使用。
"""

from .order import (
    ActionAskOrderId,
    ActionGetOrderDetail,
    ActionAskReceiveId,
    ActionAskReceiveProvince,
    ActionAskReceiveCity,
    ActionAskReceiveDistrict,
    ActionAskSetReceiveInfo,
    ActionCancelOrder,
)
from .logistics import (
    ActionGetLogisticsCompanys,
    ActionGetLogisticsInfo,
)
from .postsale import (
    ActionAskOrderIdAfterDelivered,
    ActionCheckPostsaleEligible,
    ActionAskPostsaleReason,
    ActionApplyPostsale,
)

# 导出所有Action类
__all__ = [
    # 订单相关
    "ActionAskOrderId",
    "ActionGetOrderDetail",
    "ActionAskReceiveId",
    "ActionAskReceiveProvince",
    "ActionAskReceiveCity",
    "ActionAskReceiveDistrict",
    "ActionAskSetReceiveInfo",
    "ActionCancelOrder",
    # 物流相关
    "ActionGetLogisticsCompanys",
    "ActionGetLogisticsInfo",
    # 售后相关
    "ActionAskOrderIdAfterDelivered",
    "ActionCheckPostsaleEligible",
    "ActionAskPostsaleReason",
    "ActionApplyPostsale",
]
