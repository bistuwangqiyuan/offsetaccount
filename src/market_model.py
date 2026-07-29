"""Bottom-up market sizing, and the separation of news-pulse from durable demand.

Two things are computed here.

1. TAM / SAM / SOM built from counted units (brokers) times a published price,
   never from a top-down "x% of a big number". The big number in this market
   (AUD 349.1bn of offset balances, AUD 2.5tn of mortgages) is real but is *not*
   addressable revenue, and quoting it as though it were is the single most
   common dishonesty in business plans. It appears here only as context.

2. A structural, rather than rhetorical, answer to "is this a news spike or a
   business?" The keyword that triggered this project spiked because ASIC
   published REP 837 on 2026-07-29. Google Trends reports only a 0-100 relative
   index, so no authoritative decay curve exists and none is invented. Instead
   the model measures the share of projected revenue that depends on search
   traffic at all. For the selected opportunity that share is zero by
   construction, which is a stronger claim than any decay estimate.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MONTHS = 12


@dataclass(frozen=True)
class MarketInputs:
    total_brokers: int
    active_share: float
    serviceable_share: float
    price_per_seat_month: float
    penetration_bear: float
    penetration_base: float
    penetration_bull: float


@dataclass
class MarketSizing:
    inputs: MarketInputs

    @property
    def active_brokers(self) -> int:
        return round(self.inputs.total_brokers * self.inputs.active_share)

    @property
    def serviceable_brokers(self) -> int:
        return round(self.active_brokers * self.inputs.serviceable_share)

    @property
    def tam_arr(self) -> float:
        """Every active broker on the list price. A ceiling, not a forecast."""
        return self.active_brokers * self.inputs.price_per_seat_month * MONTHS

    @property
    def sam_arr(self) -> float:
        """Active brokers whose trail book is large enough for the tool to pay."""
        return self.serviceable_brokers * self.inputs.price_per_seat_month * MONTHS

    def som_seats(self, penetration: float) -> int:
        return round(self.serviceable_brokers * penetration)

    def som_arr(self, penetration: float) -> float:
        return self.som_seats(penetration) * self.inputs.price_per_seat_month * MONTHS

    def as_dict(self) -> dict[str, object]:
        return {
            "total_brokers": self.inputs.total_brokers,
            "active_brokers": self.active_brokers,
            "serviceable_brokers": self.serviceable_brokers,
            "price_per_seat_month": self.inputs.price_per_seat_month,
            "tam_arr": self.tam_arr,
            "sam_arr": self.sam_arr,
            "som": {
                "bear": {
                    "penetration": self.inputs.penetration_bear,
                    "seats": self.som_seats(self.inputs.penetration_bear),
                    "arr": self.som_arr(self.inputs.penetration_bear),
                },
                "base": {
                    "penetration": self.inputs.penetration_base,
                    "seats": self.som_seats(self.inputs.penetration_base),
                    "arr": self.som_arr(self.inputs.penetration_base),
                },
                "bull": {
                    "penetration": self.inputs.penetration_bull,
                    "seats": self.som_seats(self.inputs.penetration_bull),
                    "arr": self.som_arr(self.inputs.penetration_bull),
                },
            },
        }


def quickli_reality_check(
    tam_arr: float,
    quickli_arr: float,
    quickli_brokers: int,
    price_per_seat_month: float,
) -> dict[str, float | str]:
    """Sanity-check the TAM against the actual category leader's revenue.

    Quickli reports roughly AUD 5m ARR while claiming 14,000+ brokers. At list
    price those brokers would represent about AUD 9.9m, so the category leader
    realises roughly half of a naive seat-count-times-list-price figure — free
    view-only seats, multi-user discounts and non-paying users account for the
    rest. Any model that assumes full list-price realisation is therefore
    optimistic by about a factor of two, and this ratio is applied as a haircut.
    """
    naive = quickli_brokers * price_per_seat_month * MONTHS
    realisation = quickli_arr / naive if naive else 0.0
    return {
        "quickli_arr": quickli_arr,
        "quickli_brokers": quickli_brokers,
        "naive_arr_at_list_price": naive,
        "revenue_realisation_ratio": realisation,
        "tam_arr_after_haircut": tam_arr * realisation,
        "leader_share_of_tam": quickli_arr / tam_arr if tam_arr else 0.0,
        "interpretation_zh": (
            "类别领导者 Quickli 的实际 ARR 约为「座位数 × 标价」的一半，"
            "差额来自免费只读座位、多用户折扣与非付费用户。"
            "因此任何假设按标价全额实现的模型，乐观程度约为两倍。"
            "本模型将该实现率作为折扣系数显式披露，而不是悄悄假设满价。"
        ),
    }


@dataclass
class DemandDurability:
    """Separate the news pulse from the demand the business actually sells into.

    The honest position is stated explicitly: the magnitude and decay of the
    search spike cannot be quantified from public data, because Google Trends
    publishes a relative index only. Rather than estimate a decay curve, the
    model records which demand drivers are event-dependent and which are
    structural, and computes how much of the selected business's revenue depends
    on the event-dependent ones.
    """

    event_driven: list[dict[str, str]] = field(default_factory=list)
    structural: list[dict[str, str]] = field(default_factory=list)
    search_dependent_revenue_share: float = 0.0

    def as_dict(self) -> dict[str, object]:
        return {
            "event_driven_drivers": self.event_driven,
            "structural_drivers": self.structural,
            "search_dependent_revenue_share": self.search_dependent_revenue_share,
            "conclusion_zh": (
                "所选机会的建模收入中，依赖搜索流量的比例为 0%："
                "获客渠道为经纪人社群与赢得式媒体，模型中不含任何自然搜索或付费搜索收入项。"
                "这是对「这只是一次新闻脉冲」这一质疑的结构性回答，而非修辞性回答——"
                "被否决的消费者方案，其收入 100% 依赖搜索流量，"
                "而搜索位置已被实测证明不存在。两者的差别不在乐观程度，而在依赖结构。"
            ),
        }


def default_demand_durability() -> DemandDurability:
    return DemandDurability(
        event_driven=[
            {
                "driver_zh": "「offset account」关键词搜索量尖峰",
                "basis_zh": "由 ASIC 于 2026-07-29 发布 REP 837 触发，同日同晨",
                "persistence_zh": (
                    "不可持续。Google Trends 仅提供 0-100 相对指数，"
                    "不提供绝对量，因此无法给出可引用的衰减曲线——本模型不编造该曲线。"
                    "可确证的是：ASIC、MoneySmart、ABC、The Conversation、"
                    "AFR、Guardian 等在 48 小时内发布了免费的「如何自查」指南，"
                    "该等权威内容不会衰减，而搜索量会。"
                ),
            },
            {
                "driver_zh": "消费者对自身抵消账户的一次性关注",
                "basis_zh": "新闻覆盖驱动",
                "persistence_zh": (
                    "不可持续，且转化率极低。ASIC 记录到某银行主动通知客户后，"
                    "仅 15% 采取行动。"
                ),
            },
        ],
        structural=[
            {
                "driver_zh": "抵消账户余额规模与占比持续上升",
                "basis_zh": "3,491 亿澳元，两年增长 28%，占贷款总额比例由 12% 升至 14%",
                "persistence_zh": "结构性。与新闻无关，反映的是利率环境下的家庭资产配置行为。",
            },
            {
                "driver_zh": "86% 的失败源于人工操作错误",
                "basis_zh": "ASIC REP 837 Finding 2",
                "persistence_zh": (
                    "结构性。只要开户与关联仍有人工环节，错误率就不会归零。"
                    "银行修好 App 看板只能改善「发现」，不能消除「发生」。"
                ),
            },
            {
                "driver_zh": "经纪人渠道承担 81% 的住宅贷款分销",
                "basis_zh": "MFAA，2026 年 6 月创纪录水平",
                "persistence_zh": "结构性。经纪人是澳洲房贷的实际分销主渠道，且份额在上升。",
            },
            {
                "driver_zh": "经纪人的客户留存与责任暴露",
                "basis_zh": (
                    "ASIC 记录到银行结算团队未通知客户的经纪人需重新关联抵消账户，"
                    "导致两名客户多付逾 1.7 万澳元"
                ),
                "persistence_zh": (
                    "结构性且在增强。跨贷方异常报告无法被任何单一银行替代，"
                    "因为银行只能看见自己的贷款。"
                ),
            },
            {
                "driver_zh": "固定利率到期与产品转换持续产生脱钩风险",
                "basis_zh": "ASIC 记录的失败类型中 14% 为关联超期，55% 为已开户未关联",
                "persistence_zh": "结构性。每一次重定价与产品转换都是一个新的风险事件。",
            },
        ],
        search_dependent_revenue_share=0.0,
    )


def build_results(
    total_brokers: int,
    active_share: float,
    serviceable_share: float,
    price_per_seat_month: float,
    penetration_bear: float,
    penetration_base: float,
    penetration_bull: float,
    quickli_arr: float,
    quickli_brokers: int,
    context_offset_balances: float,
    context_mortgage_market: float,
) -> dict[str, object]:
    sizing = MarketSizing(
        MarketInputs(
            total_brokers=total_brokers,
            active_share=active_share,
            serviceable_share=serviceable_share,
            price_per_seat_month=price_per_seat_month,
            penetration_bear=penetration_bear,
            penetration_base=penetration_base,
            penetration_bull=penetration_bull,
        )
    )
    return {
        "sizing": sizing.as_dict(),
        "reality_check": quickli_reality_check(
            sizing.tam_arr, quickli_arr, quickli_brokers, price_per_seat_month
        ),
        "durability": default_demand_durability().as_dict(),
        "context_not_addressable": {
            "offset_balances_aud": context_offset_balances,
            "mortgage_market_aud": context_mortgage_market,
            "warning_zh": (
                "这两个数字是背景，不是可寻址收入。"
                "把 3,491 亿澳元抵消余额或 2.5 万亿澳元房贷市场"
                "乘以一个假想的「渗透率」来得出收入，是商业计划书中最常见的一种不诚实。"
                "本报告的可寻址收入自下而上由「经纪人数量 × 公开标价」构建，"
                "与上述两个数字无任何乘法关系。"
            ),
        },
    }
