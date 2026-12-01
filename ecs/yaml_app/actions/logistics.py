# -*- coding: utf-8 -*-
"""物流 Action：把 ecs.core.services.logistics 的结果格式化成对话响应。"""

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import logging
from typing import Any, Optional

from flowagent.agent.actions import Action, ActionResult
from ecs.core.services import logistics

logger = logging.getLogger(__name__)


class ActionGetLogisticsCompanys(Action):
    """查询支持的快递公司。"""

    @property
    def name(self) -> str:
        return "action_get_logistics_companys"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        try:
            companies = logistics.list_companies()
            logistics_list = "".join(f"- {name}\n" for name in companies) or "- 无"
            result.add_response(f"支持的快递有:\n{logistics_list}")
        except Exception as e:
            logger.error(f"查询快递公司失败: {e}")
            result.add_response("查询快递公司时出错，请稍后重试。")
        return result


class ActionGetLogisticsInfo(Action):
    """查询指定订单的物流信息。"""

    @property
    def name(self) -> str:
        return "action_get_logistics_info"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        order_id = tracker.get_slot("order_id")

        if not order_id or order_id == "false":
            result.add_response("请先选择要查询物流的订单。")
            return result

        try:
            info = logistics.get_order_logistics(order_id)
            if info is None:
                result.add_response("未找到该订单，请检查订单号是否正确。")
                return result

            if info.logistics_id is None:
                result.add_response("该订单暂无物流信息，可能还未发货。")
                return result

            message = [f"- **订单ID**：{info.order_id}"]
            for line in info.lines:
                message.append(f"  - {line.sku_name} × {line.sku_count}")
            message.append(f"- **物流ID**：{info.logistics_id}")
            message.append("- **物流信息**：")
            if info.tracking:
                message.append("  - " + "\n  - ".join(info.tracking.split("\n")))

            result.add_response("\n".join(message))
            tracker.set_slot("logistics_id", info.logistics_id)

        except Exception as e:
            logger.error(f"查询物流失败: {e}")
            result.add_response("查询物流时出错，请稍后重试。")

        return result
