"""第 16a 课 pre-retrieval 计划。"""

from __future__ import annotations

import re

from api.schemas import ChatRequest, Intent, KnowledgeTopic, RetrievalPlan, RetrievalScene


def normalize_query(text: str) -> str:
    """把口语表达归一成更容易检索的词。"""

    return (
        text.lower()
        .replace("那个", "")
        .replace("这个", "")
        .replace("耳麦", "耳机")
        .replace("叠券", "叠加 优惠券")
        .replace("会员券", "优惠券")
        .replace("促销", "活动")
        .replace("少一根", "少了 配件")
        .replace("线少了", "配件 少了")
        .replace("盒子", "包装盒")
        .replace("压了", "压坏")
    )


def classify_intent(user_message: str) -> Intent:
    """识别粗意图，让检索计划知道优先场景。"""

    message = normalize_query(user_message)
    if any(word in message for word in ["投诉", "举报", "赔偿", "曝光", "315"]):
        return "complaint"
    if any(
        word in message
        for word in [
            "退款",
            "退货",
            "取消订单",
            "坏了",
            "无法开机",
            "质量问题",
            "无理由",
            "配件",
            "赠品",
            "包装盒",
        ]
    ):
        return "refund_request"
    if any(word in message for word in ["物流", "快递", "发货", "到哪", "运单", "订单"]):
        return "order_query"
    if any(word in message for word in ["优惠", "活动", "会员价", "券", "满减", "折扣"]):
        return "promotion_consult"
    if any(word in message for word in ["耳机", "充电器", "音箱", "推荐", "哪个好"]):
        return "product_consult"
    return "unknown"


def detect_scene(query: str, intent: Intent) -> RetrievalScene:
    """根据问题和意图判断检索场景。"""

    text = normalize_query(query)
    if any(term in text for term in ["发票", "开票", "专票", "分期", "花呗", "白条", "信用卡"]):
        return "faq"
    if any(
        term in text
        for term in [
            "配件",
            "赠品",
            "包装盒",
            "退货",
            "退款",
            "无理由",
            "质量问题",
            "质保",
            "保修",
            "故障",
            "未发货",
            "售后",
        ]
    ):
        return "after_sale"
    if any(
        term in text
        for term in ["物流", "快递", "发货", "运单", "运费", "包邮", "邮费", "偏远地区", "订单"]
    ):
        return "shipping"
    if any(
        term in text
        for term in ["优惠", "活动", "会员价", "优惠券", "满减", "叠加", "价保", "价格保护", "退差价", "积分"]
    ):
        return "promotion"
    if intent == "product_consult" or "耳机" in text:
        return "product"
    return "unknown"


def is_realtime_business_query(query: str) -> bool:
    """查询具体业务进度时跳过索引和缓存，一般时效仍由知识库回答。"""

    text = normalize_query(query)
    if "发票" in text or "开票" in text:
        # “通常多久开好”问规则，“开好了吗 / 开了没有”问这张票。
        asks_if_issued = re.search(r"开(?:好|具|票)?了[吗没]", text) is not None
        return asks_if_issued or "开票进度" in text or "开票状态" in text
    if "退款进度" in text or "发货了吗" in text:
        return True
    if "库存" in text and ("还有" in text or "有没有" in text):
        return True
    has_order_id = re.search(r"so\d{14,}-a\d+", text) is not None
    if has_order_id and any(term in text for term in ("物流", "快递", "发货", "退款状态")):
        return True
    if ("我的订单" in text or "这单" in text) and not ("通常" in text or "一般" in text):
        if any(term in text for term in ("查一下", "帮我查", "什么时候发货")):
            return True
    shipment = has_order_id or any(
        term in text for term in ("订单", "快递", "物流", "包裹", "运单")
    )
    return shipment and any(term in text for term in ("到哪", "在哪", "没到", "状态", "怎么样了"))


def pre_retrieval_plan(request: ChatRequest, intent: Intent) -> RetrievalPlan:
    """在真正检索前决定主题范围和关键词补充。"""

    scene = detect_scene(request.user_message, intent)
    allowed_topics_by_scene: dict[RetrievalScene, list[KnowledgeTopic]] = {
        "promotion": ["promotion"],
        "after_sale": ["after_sale"],
        "shipping": ["shipping"],
        "product": ["product", "promotion"],
        "faq": ["faq"],
        "unknown": ["promotion", "product", "after_sale", "shipping", "faq"],
    }
    normalized = normalize_query(request.user_message)
    added: list[str] = []
    if scene == "promotion":
        added = ["当前", "2026", "春季音频节", "会员价", "优惠券", "叠加", "结算页"]
    elif scene == "after_sale":
        added = ["售后规则", "配件", "赠品", "包装盒", "凭证"]
    rewritten = " ".join(part for part in [normalized, *added] if part).strip()
    allowed_topics = allowed_topics_by_scene[scene]
    return RetrievalPlan(
        original_query=request.user_message,
        rewritten_query=rewritten or request.user_message,
        scene=scene,
        allowed_topics=allowed_topics,
        keyword_terms=added,
        reason=f"允许主题：{'、'.join(allowed_topics)}。稠密向量使用改写问题，BM25 使用归一后的用户原话。",
    )
