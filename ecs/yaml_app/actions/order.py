# -*- coding: utf-8 -*-
"""订单 Action：把 ecs.core.services.orders 的结果格式化成对话响应。"""

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import logging
from typing import Any, Optional

from flowagent.agent.actions import Action, ActionResult
from ecs.core.services import orders
from ecs.core.services.types import ReceiveInfoData

logger = logging.getLogger(__name__)


class ActionAskOrderId(Action):
    """根据 goto 槽查询订单并让用户选择。"""

    @property
    def name(self) -> str:
        return "action_ask_order_id"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        user_id = tracker.get_slot("user_id") or "1001"
        goto = tracker.get_slot("goto")

        try:
            order_infos = orders.list_orders(user_id, goto)

            if not order_infos:
                result.add_response("暂无订单")
                tracker.set_slot("order_id", "false")
                result.reject_action_listen = True
                return result

            if len(order_infos) == 1:
                order_info = order_infos[0]
                message = [
                    "查找到一个订单",
                    f"[{order_info.status}]**订单ID**：{order_info.order_id}",
                ]
                for line in order_info.lines:
                    message.append(f"- {line.sku_name} × {line.sku_count}")

                buttons = [
                    {
                        "title": "确认",
                        "payload": f"/SetSlots(order_id={order_info.order_id})",
                    },
                    {"title": "返回", "payload": "/SetSlots(order_id=false)"},
                ]
                result.add_response("\n".join(message), buttons=buttons)
            else:
                buttons = []
                for order_info in order_infos:
                    title_parts = [
                        f"[{order_info.status}]订单ID：{order_info.order_id}",
                    ]
                    for line in order_info.lines:
                        title_parts.append(f"- {line.sku_name} × {line.sku_count}")

                    buttons.append(
                        {
                            "title": "\n".join(title_parts),
                            "payload": f"/SetSlots(order_id={order_info.order_id})",
                        }
                    )

                buttons.append({"title": "返回", "payload": "/SetSlots(order_id=false)"})
                result.add_response("请选择订单", buttons=buttons)

        except Exception as e:
            logger.error(f"查询订单失败: {e}")
            result.add_response("查询订单时出错，请稍后重试。")

        return result


class ActionGetOrderDetail(Action):
    """获取订单详情。"""

    @property
    def name(self) -> str:
        return "action_get_order_detail"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        order_id = tracker.get_slot("order_id")

        if not order_id or order_id == "false":
            result.add_response("未找到该订单，请检查订单号是否正确。")
            return result

        try:
            detail = orders.get_order_detail(order_id)
            if not detail:
                result.add_response("未找到该订单，请检查订单号是否正确。")
                return result

            message = [f"- [{detail.status}]**订单ID**：{detail.order_id}"]
            for label, value in {
                "创建时间": detail.create_time,
                "支付时间": detail.payment_time,
                "签收时间": detail.delivered_time,
                "完成时间": detail.complete_time,
            }.items():
                if value:
                    message.append(f"  - {label}：{value}")

            message.append("- **订单明细**：")
            total_total_amount = 0.0
            total_discount_amount = 0.0
            total_final_amount = 0.0
            for line in detail.lines:
                message.append(
                    f"  - {line.sku_name} × {line.sku_count} | "
                    f"{line.total_amount}-{line.discount_amount}={line.final_amount}"
                )
                total_total_amount += float(line.total_amount or 0)
                total_discount_amount += float(line.discount_amount or 0)
                total_final_amount += float(line.final_amount or 0)
            message.append(
                f"  - **合计**：{total_total_amount}-{total_discount_amount}={total_final_amount}"
            )

            message.append("- **收货信息**：")
            if detail.receive:
                message.extend(
                    [
                        f"  - 收货人：{detail.receive.receiver_name}",
                        f"  - 联系电话：{detail.receive.receiver_phone}",
                        f"  - 收货地址：{detail.receive.province}"
                        f"{detail.receive.city}"
                        f"{detail.receive.district}"
                        f"{detail.receive.street_address}",
                    ]
                )
            else:
                message.append("  - 暂无收货信息")

            if detail.latest_logistics:
                message.append("- **最近物流信息**：")
                message.append(f"  - {detail.latest_logistics}")

            result.add_response("\n".join(message))

            for postsale in detail.postsales:
                ps_message = [
                    f"- [{postsale.status}]**售后ID**：{postsale.postsale_id}",
                    "- **订单明细**：",
                    f"  - {postsale.sku_name} × {postsale.sku_count}",
                    f"- **退款金额**：{postsale.refund_amount}",
                ]
                if postsale.latest_logistics:
                    ps_message.append("- **最近物流信息**：")
                    ps_message.append(f"  - {postsale.latest_logistics}")
                result.add_response("\n".join(ps_message))

        except Exception as e:
            logger.error(f"获取订单详情失败: {e}")
            result.add_response("获取订单详情时出错，请稍后重试。")

        return result


class ActionAskReceiveId(Action):
    """展示收货地址列表，供用户选择或修改新建。"""

    @property
    def name(self) -> str:
        return "action_ask_receive_id"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        user_id = tracker.get_slot("user_id") or "1001"
        order_id = tracker.get_slot("order_id")

        try:
            receive_infos = orders.list_receive_infos(user_id)
            current_receive_info = (
                orders.get_order_receive_info(order_id) if order_id else None
            )

            buttons = []
            for info in receive_infos:
                buttons.append(
                    {
                        "title": f"收货人姓名：{info.receiver_name} - "
                        f"联系电话：{info.receiver_phone} - "
                        f"收货地址：{info.province}"
                        f"{info.city}"
                        f"{info.district}"
                        f"{info.street_address}",
                        "payload": f"/SetSlots(receive_id={info.receive_id})",
                    }
                )

            buttons.extend(
                [
                    {
                        "title": "修改并新建收货信息",
                        "payload": "/SetSlots(receive_id=modify)",
                    },
                    {"title": "取消", "payload": "/SetSlots(receive_id=false)"},
                ]
            )

            result.add_response(
                "请选择现有的收货信息，或修改并新建收货信息", buttons=buttons
            )

            if current_receive_info:
                tracker.set_slot("receiver_name", current_receive_info.receiver_name)
                tracker.set_slot("receiver_phone", current_receive_info.receiver_phone)
                tracker.set_slot("receive_province", current_receive_info.province)
                tracker.set_slot("receive_city", current_receive_info.city)
                tracker.set_slot("receive_district", current_receive_info.district)
                tracker.set_slot(
                    "receive_street_address", current_receive_info.street_address
                )

        except Exception as e:
            logger.error(f"查询地址失败: {e}")
            result.add_response("查询地址时出错，请稍后重试。")

        return result


class ActionAskReceiveProvince(Action):
    """询问收货省份。"""

    @property
    def name(self) -> str:
        return "action_ask_receive_province"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        try:
            provinces = orders.list_provinces()
            buttons = [
                {
                    "title": province,
                    "payload": f"/SetSlots(receive_province={province})",
                }
                for province in provinces
            ]
            result.add_response("请选择省份", buttons=buttons)
        except Exception as e:
            logger.error(f"查询省份失败: {e}")
            result.add_response("查询省份时出错，请稍后重试。")
        return result


class ActionAskReceiveCity(Action):
    """询问收货城市。"""

    @property
    def name(self) -> str:
        return "action_ask_receive_city"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        receive_province = tracker.get_slot("receive_province")
        try:
            cities = orders.list_cities(receive_province)
            buttons = [
                {"title": city, "payload": f"/SetSlots(receive_city={city})"}
                for city in cities
            ]
            result.add_response("请选择城市", buttons=buttons)
        except Exception as e:
            logger.error(f"查询城市失败: {e}")
            result.add_response("查询城市时出错，请稍后重试。")
        return result


class ActionAskReceiveDistrict(Action):
    """询问收货区县。"""

    @property
    def name(self) -> str:
        return "action_ask_receive_district"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        receive_city = tracker.get_slot("receive_city")
        try:
            districts = orders.list_districts(receive_city)
            buttons = [
                {
                    "title": district,
                    "payload": f"/SetSlots(receive_district={district})",
                }
                for district in districts
            ]
            result.add_response("请选择城区", buttons=buttons)
        except Exception as e:
            logger.error(f"查询区县失败: {e}")
            result.add_response("查询区县时出错，请稍后重试。")
        return result


class ActionAskSetReceiveInfo(Action):
    """确认并保存订单收货信息。"""

    @property
    def name(self) -> str:
        return "action_ask_set_receive_info"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        receive_id = tracker.get_slot("receive_id")
        set_receive_info = tracker.get_slot("set_receive_info")
        user_id = tracker.get_slot("user_id") or "1001"

        if receive_id in ("modify", "modified"):
            data = ReceiveInfoData(
                receive_id=None,
                receiver_name=tracker.get_slot("receiver_name"),
                receiver_phone=tracker.get_slot("receiver_phone"),
                province=tracker.get_slot("receive_province"),
                city=tracker.get_slot("receive_city"),
                district=tracker.get_slot("receive_district"),
                street_address=tracker.get_slot("receive_street_address"),
            )
        else:
            try:
                data = orders.find_receive_info(receive_id)
            except Exception as e:
                logger.error(f"查询收货信息失败: {e}")
                result.add_response("查询收货信息时出错，请稍后重试。")
                return result
            if not data:
                result.add_response("未找到收货信息，请重新选择。")
                return result

        if set_receive_info:
            order_id = tracker.get_slot("order_id")
            try:
                if receive_id in ("modify", "modified"):
                    new_receive_id, created = orders.save_receive_info(data, user_id)
                    if not created:
                        result.add_response("此收货信息已存在，将不再重复添加")
                else:
                    new_receive_id = data.receive_id

                if not orders.update_order_receive(order_id, new_receive_id):
                    result.add_response("未找到订单，请重新操作。")
                    return result

                result.add_response("订单收货信息已修改")
                logger.info(
                    f"订单 {order_id} 收货信息更新为: {new_receive_id}"
                )
            except Exception as e:
                logger.error(f"修改收货信息失败: {e}")
                result.add_response("修改失败，请稍后重试。")
        else:
            message = [
                f"- 收货人姓名：{data.receiver_name}",
                f"- 联系电话：{data.receiver_phone}",
                f"- 收货省份：{data.province}",
                f"- 收货城市：{data.city}",
                f"- 收货城区：{data.district}",
                f"- 收货地址：{data.street_address}",
            ]
            result.add_response("\n".join(message))
            result.add_response(
                "是否确认修改？",
                buttons=[
                    {"title": "确认", "payload": "/SetSlots(set_receive_info=true)"},
                    {"title": "取消", "payload": "/SetSlots(set_receive_info=false)"},
                ],
            )

        return result


class ActionCancelOrder(Action):
    """取消订单。"""

    @property
    def name(self) -> str:
        return "action_cancel_order"

    async def run(
        self,
        tracker: Any,
        domain: Optional[Any] = None,
        **kwargs: Any,
    ) -> ActionResult:
        result = ActionResult()
        order_id = tracker.get_slot("order_id")

        if not order_id:
            result.add_response("订单信息丢失，请重新操作。")
            return result

        try:
            old_order_status = orders.cancel_order(order_id)
            if old_order_status is None:
                result.add_response("未找到该订单，请检查订单号是否正确。")
                return result

            message = "订单已取消"
            if old_order_status == "待发货":
                message += "，退款金额将在24小时内返还您的账户"

            result.add_response(message)
            logger.info(f"订单 {order_id} 已取消，原状态: {old_order_status}")

        except Exception as e:
            logger.error(f"取消订单失败: {e}")
            result.add_response("取消失败，请稍后重试。")

        return result
