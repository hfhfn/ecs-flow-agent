# -*- coding: utf-8 -*-
"""售后 Action：把 ecs.core.services.postsale 的结果格式化成对话响应。"""

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import logging
from typing import Any, Optional

from flowagent.agent.actions import Action, ActionResult
from ecs.core.services import postsale

logger = logging.getLogger(__name__)

_POSTSALE_TYPES = {"退款", "退货", "换货"}
_TYPE_ALIASES = {
    "1": "退款",
    "仅退款": "退款",
    "退款": "退款",
    "2": "退货",
    "退货退款": "退货",
    "退货": "退货",
    "3": "换货",
    "换货": "换货",
}


def _normalize_postsale_type(value: Any) -> Optional[str]:
    """把“1/退货退款”等用户输入归一化成服务层支持的三种类型。"""
    if value is None:
        return None
    text = str(value).strip()
    return _TYPE_ALIASES.get(text, text)


def _normalize_postsale_reason(value: Any, order_id: Any) -> Optional[str]:
    """把用户选择的序号映射成具体售后原因。"""
    if value is None:
        return None
    text = str(value).strip()
    if text.isdigit() and order_id and order_id != "false":
        try:
            reasons = postsale.list_reasons(str(order_id))
        except Exception:
            reasons = []
        index = int(text) - 1
        if 0 <= index < len(reasons):
            return str(reasons[index])
        if index == len(reasons):
            return "其他原因"
    return text


class ActionAskOrderIdAfterDelivered(Action):
    """查询已签收的订单，用于售后申请。"""

    @property
    def name(self) -> str:
        return "action_ask_order_id_after_delivered"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        user_id = tracker.get_slot("user_id") or "1001"

        try:
            order_infos = postsale.list_orders_after_delivered(user_id)
            if not order_infos:
                result.add_response("您没有可申请售后的订单。")
                tracker.set_slot("order_id", "false")
                tracker.set_slot("postsale_eligible", False)
                return result

            buttons = []
            for order in order_infos:
                sku_info = [
                    f"{line.sku_name}×{line.sku_count}" for line in order.lines
                ]
                sku_str = ", ".join(sku_info[:2])
                buttons.append(
                    {
                        "title": f"{order.order_id[:12]}... ({sku_str[:15]})",
                        "payload": f"/SetSlots(order_id={order.order_id})",
                    }
                )

            result.add_response("请选择要申请售后的订单：", buttons=buttons)

        except Exception as e:
            logger.error(f"查询订单失败: {e}")
            result.add_response("查询订单时出错，请稍后重试。")

        return result


class ActionCheckPostsaleEligible(Action):
    """检查订单是否支持售后。"""

    @property
    def name(self) -> str:
        return "action_check_postsale_eligible"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        order_id = tracker.get_slot("order_id")
        tracker.set_slot("postsale_eligible", False)

        if not order_id or order_id == "false":
            result.add_response("请先选择要申请售后的订单。")
            return result

        try:
            eligibility = postsale.check_eligible(order_id)
            if not eligibility.order_found:
                result.add_response("未找到该订单。")
                tracker.set_slot("order_id", "false")
                return result

            if not eligibility.eligible:
                result.add_response(eligibility.message or "该订单暂不支持售后。")
                return result

            tracker.set_slot("postsale_eligible", True)
            result.add_response(f"订单 {order_id} 符合售后条件。")

        except Exception as e:
            logger.error(f"检查售后资格失败: {e}")
            result.add_response("检查售后资格时出错，请稍后重试。")

        return result


class ActionAskPostsaleReason(Action):
    """询问售后原因。"""

    @property
    def name(self) -> str:
        return "action_ask_postsale_reason"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        order_id = tracker.get_slot("order_id")

        try:
            reasons = postsale.list_reasons(order_id)
            if reasons:
                message = "请选择售后原因：\n"
                buttons = []
                for index, reason in enumerate(reasons, 1):
                    message += f"{index}. {reason}\n"
                    safe_reason = str(reason).replace('"', "")
                    buttons.append(
                        {
                            "title": reason,
                            "payload": f'/SetSlots(postsale_reason="{safe_reason}")',
                        }
                    )
                message += f"{len(reasons) + 1}. 其他原因\n"
                buttons.append(
                    {
                        "title": "其他原因",
                        "payload": '/SetSlots(postsale_reason="其他原因")',
                    }
                )
                result.add_response(message, buttons=buttons)
            else:
                result.add_response("请输入售后原因：")
        except Exception as e:
            logger.error(f"获取售后原因失败: {e}")
            result.add_response("请输入售后原因：")

        return result


class ActionApplyPostsale(Action):
    """提交售后申请。"""

    @property
    def name(self) -> str:
        return "action_apply_postsale"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        order_id = tracker.get_slot("order_id")
        postsale_type = tracker.get_slot("postsale_type")
        postsale_reason = tracker.get_slot("postsale_reason")

        postsale_type = _normalize_postsale_type(postsale_type)
        postsale_reason = _normalize_postsale_reason(postsale_reason, order_id)
        if postsale_type is not None:
            tracker.set_slot("postsale_type", postsale_type)
        if postsale_reason is not None:
            tracker.set_slot("postsale_reason", postsale_reason)

        if not order_id or order_id == "false":
            result.add_response("请先选择要申请售后的订单。")
            return result
        if postsale_type not in _POSTSALE_TYPES:
            result.add_response("请选择有效的售后类型：退款、退货或换货。")
            return result
        if not all([order_id, postsale_type, postsale_reason]):
            result.add_response("售后信息不完整，请重新申请。")
            return result

        try:
            apply_result = postsale.apply_postsale(
                order_id=order_id,
                postsale_type=postsale_type,
                postsale_reason=postsale_reason,
            )
            if apply_result.error:
                result.add_response(apply_result.error)
                return result

            type_text = {
                "退款": "退款",
                "退货": "退货退款",
                "换货": "换货",
            }.get(postsale_type, "售后")
            result.add_response(
                f"您的{type_text}申请已提交！\n\n"
                f"- 订单号: {order_id}\n"
                f"- 申请类型: {postsale_type}\n"
                f"- 申请原因: {postsale_reason}\n\n"
                f"我们会在1-3个工作日内处理，请耐心等待。"
            )
            logger.info(
                f"售后申请已创建: 订单{order_id}, 类型{postsale_type}, "
                f"数量{apply_result.created_count}"
            )

        except Exception as e:
            logger.error(f"提交售后申请失败: {e}")
            result.add_response("提交申请时出错，请稍后重试。")

        return result
