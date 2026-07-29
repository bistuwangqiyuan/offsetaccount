"""Opportunity generation, weighted scoring, and weight-sensitivity analysis.

Design principle
----------------
A weighted scoring matrix is only honest if (a) the weights are declared before
the scores, (b) every score carries a written justification tied to evidence,
and (c) the ranking is tested for stability against the weights. A matrix that
flips its winner when a weight moves two points is not evidence, it is
decoration. `rank_stability` exists to expose that.

The weights deliberately rank *executability by one person at 20 hours a week*
and *regulatory clarity* above *market size*. That is not a neutral choice, it
is a choice dictated by the binding constraint: a large market that this founder
cannot reach is worth less than a small market they can.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class Criterion:
    key: str
    name_zh: str
    weight: float
    rationale_zh: str


CRITERIA: tuple[Criterion, ...] = (
    Criterion(
        "solo_executability",
        "单人可执行性",
        0.20,
        "能否由一人在每周 20 小时内构建并长期维护，且不依赖任何需要团队的能力。"
        "这是最高权重项，因为它是唯一无法用时间或资金弥补的硬约束。",
    ),
    Criterion(
        "regulatory_clarity",
        "合规确定性",
        0.16,
        "在不持有 AFSL 或 ACL 的前提下，商业模式是否明确处于牌照边界之外，"
        "且变现方式与所依赖的豁免条件不冲突。",
    ),
    Criterion(
        "willingness_to_pay",
        "支付意愿",
        0.16,
        "买方是否有既有预算与已被证明的付费行为，而非仅有「表达出的兴趣」。",
    ),
    Criterion(
        "channel_access",
        "渠道可达性",
        0.14,
        "在零现金预算、无行业信誉的条件下，是否存在一条单人可执行的触达路径。",
    ),
    Criterion(
        "demand_durability",
        "需求持久性",
        0.12,
        "需求在新闻脉冲消退、且在位者完成整改之后是否依然存在。",
    ),
    Criterion(
        "defensibility",
        "防御性",
        0.10,
        "是否存在随时间累积、且在位者结构上难以复制的资产。",
    ),
    Criterion(
        "market_size",
        "市场规模",
        0.07,
        "可寻址收入的绝对上限。权重刻意压低，因为本项目的约束不在市场规模。",
    ),
    Criterion(
        "time_to_first_revenue",
        "首笔收入速度",
        0.05,
        "从开工到第一笔真实付款的时间。对自有资金项目而言，早期现金验证比规模更重要。",
    ),
)


@dataclass
class Opportunity:
    """One candidate business, scored 0-10 on each criterion."""

    key: str
    name_zh: str
    thesis_zh: str
    scores: dict[str, int]
    justifications_zh: dict[str, str]
    verdict_zh: str = ""
    rejection_reason_zh: str = ""

    def weighted_score(self, weights: dict[str, float] | None = None) -> float:
        w = weights or {c.key: c.weight for c in CRITERIA}
        return sum(self.scores[c.key] * w[c.key] for c in CRITERIA)


def _validate() -> None:
    total = sum(c.weight for c in CRITERIA)
    if abs(total - 1.0) > 1e-9:
        raise ValueError(f"criterion weights sum to {total}, not 1.0")


_validate()


# =====================================================================
# The candidate set. Eight candidates, generated before any was scored.
# =====================================================================
OPPORTUNITIES: list[Opportunity] = [
    Opportunity(
        key="broker_exception_monitor",
        name_zh="经纪人抵消异常监测 SaaS",
        thesis_zh=(
            "面向澳大利亚房贷经纪人的跨贷方抵消账户异常监测工具。经纪人上传其续存贷款簿"
            "（trail book）导出文件，引擎比对自建的「各贷方抵消规则数据库」，"
            "输出一份按风险排序的异常清单——重点标记固定利率到期、产品转换、"
            "内部再融资等已知的「脱钩触发点」，并生成可直接发给客户的品牌化报告。"
        ),
        scores={
            "solo_executability": 7,
            "regulatory_clarity": 9,
            "willingness_to_pay": 8,
            "channel_access": 4,
            "demand_durability": 7,
            "defensibility": 7,
            "market_size": 4,
            "time_to_first_revenue": 6,
        },
        justifications_zh={
            "solo_executability": (
                "技术栈是「CSV 输入 → 规则引擎 → PDF 输出」，不需要银行连接、"
                "不需要 CDR 认证、不需要对账单解析。真正的工作量在于人工调研并维护"
                "各贷方的抵消规则数据库，这恰好是可以每周分摊几小时持续推进的工作。"
            ),
            "regulatory_clarity": (
                "纯 B2B 软件供应商，客户本身是持牌人。不向消费者提供任何建议，"
                "因此既不触发 AFSL（Corporations Act 第七章），"
                "也不触发 ACL（NCCP 法第 8 条的信贷协助）。"
                "这是全部八个候选中合规路径最清晰的一个。"
            ),
            "willingness_to_pay": (
                "经纪人现实中已在为工具付费：Quickli 59 澳元、BrokerEngine 163.90 澳元、"
                "Salestrekker 249.99 澳元（均为每座每月）。存在既有预算科目。"
                "REP 837 的个案中，银行结算团队未通知客户的经纪人需重新关联抵消账户，"
                "直接导致两名客户多付逾 1.7 万澳元——这为经纪人提供了具体的、"
                "带日期的、可引用的采购理由。"
            ),
            "channel_access": (
                "这是本方案最薄弱的一环，必须正面承认。聚合商渠道（唯一的规模化通道）"
                "要求安全审查与 SOC2 级保证，对单人创始人结构性封闭；"
                "付费媒介按 0.63% 的邮件点击率折算成本过高。"
                "仅剩 LinkedIn/Facebook 社群与赢得式媒体两条路，且两者都依赖创始人信誉，"
                "而本创始人并非经纪人出身。Quickli 零营销达成 50% 市占的机制正是"
                "「创始人本人是悉尼房贷经纪人」，这一机制本项目不具备。"
            ),
            "demand_durability": (
                "跨贷方异常报告在结构上无法被任何单一银行替代——银行只能看见自己的贷款。"
                "同时它为经纪人创造「联系客户的理由」，这正是 Sherlok 已验证的付费点。"
                "即使八家银行全部修好自己的 App 看板，经纪人仍需要一份横跨全部贷方的清单。"
            ),
            "defensibility": (
                "各贷方抵消规则数据库（哪些产品支持抵消、全额还是部分、费用结构、"
                "固定利率到期时的脱钩行为）是随时间累积的资产。"
                "ASIC 明确未评估各行的利息计算方式，即监管机构没有产出这份数据，"
                "因此它同时是护城河与赢得媒体报道的唯一筹码。"
            ),
            "market_size": (
                "22,265 名经纪人中约 15% 不活跃，42% 为单人执业。"
                "按活跃约 19,000 人、59 澳元/月计算，理论上限约 1,300 万澳元 ARR，"
                "现实可达区间为 5 万至 60 万澳元 ARR。规模小，但对单人自有资金项目而言充足。"
            ),
            "time_to_first_revenue": (
                "最小可用版本（单一贷方规则 + CSV 解析 + 异常清单）可在 8-12 周内完成，"
                "首批客户可通过社群直接触达并手工签约。"
            ),
        },
        verdict_zh=(
            "入选第一名。它是唯一同时满足三个必要条件的候选：买方是有软件预算的企业而非消费者；"
            "产品输出是任何单一银行都无法提供的跨贷方异常报告；"
            "以及合规路径不依赖任何监管豁免的边界解释。"
            "其最大弱点（渠道依赖创始人信誉）是可以用「发布原创的跨贷方规则数据」来部分弥补的，"
            "而这条路径本身就是产品的护城河。"
        ),
    ),
    Opportunity(
        key="lender_whitelabel",
        name_zh="面向中小贷方的白标抵消控制测试",
        thesis_zh=(
            "向 ASIC 未审查的那约 30% 市场（互助银行、信用社、非银行贷方）"
            "出售抵消账户控制测试与异常报告工具。ASIC 已要求所有银行"
            "（不限于受审查的八家）检视自身流程。"
        ),
        scores={
            "solo_executability": 2,
            "regulatory_clarity": 7,
            "willingness_to_pay": 9,
            "channel_access": 2,
            "demand_durability": 6,
            "defensibility": 5,
            "market_size": 5,
            "time_to_first_revenue": 1,
        },
        justifications_zh={
            "solo_executability": (
                "受金融机构采购流程限制：安全审查、SOC2 型审计、职业责任险、"
                "赔偿条款、供应商风险评估。这不是「难」，而是单人在每周 20 小时内不可能完成。"
            ),
            "regulatory_clarity": "向持牌机构销售软件，本身不触发牌照要求。",
            "willingness_to_pay": (
                "买方同时具备明确预算与监管施加的时限——这是全部候选中支付意愿最强的一个。"
                "一份 3-8 万澳元/年的合同即超过一千个消费者订阅。"
            ),
            "channel_access": "需要既有金融机构关系或行业信誉，两者本创始人均无。",
            "demand_durability": (
                "ASIC 表示将持续监督并在适当时采取进一步监管行动，需求有监管背书。"
                "但整改是一次性项目，长期经常性收入不确定。"
            ),
            "defensibility": "领域知识可累积，但大型咨询机构与核心系统供应商会迅速进入。",
            "market_size": "受审查八家之外的市场约占 30%，机构数量有限但单价高。",
            "time_to_first_revenue": "金融机构采购周期 6-18 个月，且需先有可参考客户。",
        },
        verdict_zh="第二名。经济性最优，但对本创始人画像不可执行。",
        rejection_reason_zh=(
            "否决理由是明确且单一的：企业级金融机构销售在每周 20 小时的单人约束下不可执行。"
            "这不是能力问题，而是采购流程的结构性要求——安全审查与供应商风险评估"
            "本身就需要一个能接电话、能签保险、能通过尽职调查的组织实体。"
            "此候选保留在路线图中作为「若第一名成功后的第二阶段」，而非起点。"
        ),
    ),
    Opportunity(
        key="consumer_offset_verifier",
        name_zh="消费者抵消账户核验工具",
        thesis_zh=(
            "面向房贷持有人的免费抵消计算器（依 Instrument 2026/41 豁免运行）引流，"
            "转化为付费深度核验报告与银行申诉／AFCA 材料包。"
        ),
        scores={
            "solo_executability": 7,
            "regulatory_clarity": 5,
            "willingness_to_pay": 2,
            "channel_access": 1,
            "demand_durability": 2,
            "defensibility": 2,
            "market_size": 8,
            "time_to_first_revenue": 5,
        },
        justifications_zh={
            "solo_executability": "技术上可行，但消费者客群在规模化后的客服负载会吞掉全部工时预算。",
            "regulatory_clarity": (
                "存在结构性矛盾：产生流量的计算器依 Instrument 2026/41 豁免运行，"
                "而该豁免的条件之一正是「不得广告或推广特定金融产品」——"
                "即唯一能变现的手段（联盟链接、贷方推荐、导流至经纪人）"
                "恰恰是豁免所禁止的。合法的版本无法变现，能变现的版本不合法。"
            ),
            "willingness_to_pay": (
                "功能几乎完全相同的 Home Money Manager 自 2004 年起以 497 澳元销售，"
                "自述为「排名第一的房贷审计软件」，却在澳洲史上最大规模的抵消账户"
                "失败新闻事件中未获任何可见声量。这是一个已完成 22 年的实验，结果为否。"
                "另有直接证据：ASIC 记录到某银行主动通知客户抵消未关联后，"
                "仅 15% 的客户采取了行动——即使免费告知且直接受损，85% 的人也不行动。"
            ),
            "channel_access": (
                "已被证否，而非被预测。2026-07-30 实测 google.com.au："
                "「offset account calculator」首页十条为八家受监管金融机构、"
                "一家政府机构、一家持牌会计师事务所，独立工具站点为零；"
                "「offset account」与「offset account not linked」两个查询"
                "已无任何可用的自然排名位置。三个技术完备的独立抵消计算器"
                "（money-snap、calk-au、nodebases）均已上线且均无排名——"
                "三个人各自做过同一个实验，三次都失败。"
            ),
            "demand_durability": (
                "最致命的一条：ASIC 已在 REP 837 表一中要求所有银行"
                "「通过数字渠道给客户提供抵消账户及其收益的按需可见性」，"
                "并以某家已上线「抵消看板 + 未生效横幅提醒」的银行作为最佳实践范例。"
                "本产品的核心功能，已是占七成市场份额的八家银行的监管整改承诺项。"
                "12-24 个月内它会变成客户银行 App 里的一条免费推送。"
            ),
            "defensibility": "无。计算逻辑公开，MoneySmart 已免费提供权威解释。",
            "market_size": "澳洲约 330 万有房贷家庭，抵消账户余额 3,491 亿澳元，规模确实很大。",
            "time_to_first_revenue": "技术上可快速上线，但没有流量则没有收入。",
        },
        verdict_zh="否决。这是原计划中的领先假设，被证据推翻。",
        rejection_reason_zh=(
            "三条独立的否决理由，任一条都足以否决：其一，支付意愿已被一个存在 22 年、"
            "功能相同、售价 497 澳元的产品证否；其二，获客渠道已被三次独立实验证否，"
            "且搜索结果页已无可用位置；其三，需求持久性被监管整改直接摧毁——"
            "ASIC 已要求银行免费提供本产品的核心功能。"
            "此外还有一条法律上的自相矛盾：合法的版本不能变现，能变现的版本不合法。"
        ),
    ),
    Opportunity(
        key="statement_verification_api",
        name_zh="对账单利息核验引擎",
        thesis_zh="解析贷方对账单，重算应收利息，检出与实收利息的差异。",
        scores={
            "solo_executability": 4,
            "regulatory_clarity": 6,
            "willingness_to_pay": 5,
            "channel_access": 3,
            "demand_durability": 6,
            "defensibility": 6,
            "market_size": 4,
            "time_to_first_revenue": 3,
        },
        justifications_zh={
            "solo_executability": (
                "各贷方对账单格式与计息约定各不相同，跨贷方可靠解析是长期工程。"
                "更关键的反证：拥有强制取证权、可直接向八家银行调取贷款级数据的 ASIC，"
                "明确选择「未评估银行如何计算利息」。"
                "监管机构在拥有最强信息权的情况下都不做这件事，"
                "从外部依靠消费者自填数据去做，可靠性无法成立。"
            ),
            "regulatory_clarity": "作为计算工具本身合规风险可控，但输出结论涉及指控贷方错误，需谨慎表述。",
            "willingness_to_pay": "若真能证明多收，价值明确；但举证责任与赔偿谈判仍在客户一方。",
            "channel_access": "与消费者核验工具同样面临流量问题。",
            "demand_durability": "利息计算核验是长期存在的需求，不会因银行改进看板而消失。",
            "defensibility": "跨贷方计息约定数据库是真实护城河。",
            "market_size": "受限于愿意为一次性核验付费的人数。",
            "time_to_first_revenue": "解析工程量大，首收较慢。",
        },
        verdict_zh="否决，但其技术内核被第一名吸收。",
        rejection_reason_zh=(
            "作为独立产品否决，理由是可靠性无法达到可对外承诺的水平——"
            "ASIC 在拥有强制取证权的情况下都回避了利息计算评估。"
            "但其中「按贷方规则重算应收利息」的计算内核，"
            "以「异常提示」而非「错误认定」的表述方式，被并入第一名的产品中。"
            "两者的关键差别是承诺强度：说「此贷款存在异常，建议核实」是可交付的；"
            "说「你的银行多收了 3,712 澳元」是不可交付的。"
        ),
    ),
    Opportunity(
        key="mortgage_health_subscription",
        name_zh="消费者房贷健康度订阅",
        thesis_zh="面向消费者的房贷持续监测订阅：利率重定价提醒、抵消状态提醒、再融资时机。",
        scores={
            "solo_executability": 5,
            "regulatory_clarity": 4,
            "willingness_to_pay": 3,
            "channel_access": 2,
            "demand_durability": 5,
            "defensibility": 3,
            "market_size": 8,
            "time_to_first_revenue": 4,
        },
        justifications_zh={
            "solo_executability": (
                "持续监测需要持续数据。两条路都走不通：手工录入导致高流失"
                "（预算类 App 取消订阅的第二大原因正是「维护太费力」，占 26%）；"
                "银行连接需要 CDR 认证，其合规成本远超单人项目承受范围。"
            ),
            "regulatory_clarity": (
                "建议消费者「留在」或「转出」某一特定信贷合同，"
                "按 NCCP 法第 8 条即构成信贷协助，需持有 ACL。"
                "而不给建议的监测提醒，价值大幅下降。"
            ),
            "willingness_to_pay": (
                "澳洲消费者理财订阅是一片墓地：Pocketbook 拥有约 80 万用户、"
                "被 Zip 以 750 万澳元收购，仍于 2022 年 8 月关闭；"
                "MoneyBrilliant 被 Westpac 收购后不足一年即关闭。"
                "两起死亡都发生在拥有分销与资本的机构手中，说明约束在需求侧。"
            ),
            "channel_access": "同消费者核验工具，渠道已关闭。",
            "demand_durability": "需求本身长期存在，但已被 Sherlok（B2B 路径）与银行自身占据。",
            "defensibility": "低。Sherlok 已在经纪人侧建立同类能力。",
            "market_size": "约 330 万有房贷家庭。",
            "time_to_first_revenue": "需先有数据管道，首收较慢。",
        },
        verdict_zh="否决。",
        rejection_reason_zh=(
            "否决理由是澳洲市场的直接历史证据：两个规模最大的消费者理财 App"
            "在拥有大型机构分销与资本的条件下相继关闭，"
            "而幸存者（Frollo、Moneysoft）全部转向 B2B，唯一仍面向消费者的 WeMoney "
            "靠免费加风险投资维持。若约束在分销侧，Westpac 早已解决它。"
            "另有一条硬约束：持续监测所需的银行数据接入需 CDR 认证，单人项目不可承受。"
        ),
    ),
    Opportunity(
        key="seo_calculator_network",
        name_zh="多地计算器 SEO 矩阵",
        thesis_zh="在澳／新／英三地批量部署抵消与房贷计算器页面，以广告与联盟变现。",
        scores={
            "solo_executability": 8,
            "regulatory_clarity": 3,
            "willingness_to_pay": 1,
            "channel_access": 1,
            "demand_durability": 2,
            "defensibility": 1,
            "market_size": 6,
            "time_to_first_revenue": 3,
        },
        justifications_zh={
            "solo_executability": "技术上最容易，这也正是它没有价值的原因。",
            "regulatory_clarity": (
                "按 Google 自身written 定义，「[贷方]×[贷款类型]×[州] 批量生成计算器页面」"
                "同时构成规模化内容滥用（scaled content abuse）与门户页滥用（doorway abuse）。"
                "这不是灰色地带。叠加 Instrument 2026/41 禁止在计算器上推广特定产品，"
                "以及联盟链接可能落入「稀疏联盟」（thin affiliation）政策，"
                "该模式在三项政策上同时违规。"
            ),
            "willingness_to_pay": "无直接付费方。",
            "channel_access": (
                "已证否。且 Google 在此领域的垃圾内容执法以人工处罚为主，"
                "人工处罚无预警、无可规划的申诉时限，无法作为商业计划的基础。"
            ),
            "demand_durability": "新闻脉冲驱动的流量在数周内衰减。",
            "defensibility": "无。",
            "market_size": (
                "看似最大，实则被监管数据否证：英国抵消式房贷存量四年间"
                "由 254,698 笔（占 2.9%）降至 155,526 笔（占 1.7%），降幅 38.9%；"
                "新西兰仅 BNZ、Westpac、Kiwibank 三家提供，ANZ 与 ASB 均不提供。"
                "「向新西兰与英国扩张」不仅未获证据支持，而且被 FCA 数据直接否证。"
            ),
            "time_to_first_revenue": "即使一切顺利，广告收入也需要极大流量才有意义。",
        },
        verdict_zh="否决。",
        rejection_reason_zh=(
            "唯一一个在三项独立政策上同时违规的候选：Google 规模化内容滥用、"
            "Google 门户页滥用、以及 Instrument 2026/41 的产品推广禁令。"
            "本项目的工作原则第五条（合法合规）要求「评估不能做的坚决不做」，"
            "此项属于明确不能做。"
        ),
    ),
    Opportunity(
        key="content_media",
        name_zh="权威内容媒体属性",
        thesis_zh="建立抵消账户主题的权威内容站，以广告与联盟变现。",
        scores={
            "solo_executability": 8,
            "regulatory_clarity": 6,
            "willingness_to_pay": 1,
            "channel_access": 1,
            "demand_durability": 2,
            "defensibility": 1,
            "market_size": 4,
            "time_to_first_revenue": 2,
        },
        justifications_zh={
            "solo_executability": "启动成本最低。",
            "regulatory_clarity": "纯信息内容风险较低，但一旦加入联盟变现即回到前述冲突。",
            "willingness_to_pay": "无直接付费方，每访客收入最低。",
            "channel_access": (
                "在 YMYL（Your Money or Your Life）评估体系下，"
                "匿名、无牌照、无署名专家的单人金融站点正是「最低质量」的范例。"
                "对照证据：唯一进入首页的非银行站点 money.com.au 持有 ACL 528698、"
                "是 AFSL 持有人的法人授权代表、公布布里斯班实体地址、公开创始人姓名。"
                "这就是该垂类 E-E-A-T 门槛的商业结构化表达。"
            ),
            "demand_durability": "低。",
            "defensibility": "无。",
            "market_size": "展示广告 CPM 无法支撑可达流量水平下的业务。",
            "time_to_first_revenue": "最慢。",
        },
        verdict_zh="否决为独立业务，但保留为第一名的辅助职能。",
        rejection_reason_zh=(
            "作为独立业务否决：所需流量最大而每访客收入最低，且在 YMYL 评估体系下"
            "本创始人画像结构性劣势。但内容职能被保留——"
            "面向 LinkedIn 上的经纪人（而非 Google 上的消费者）发布原创的"
            "跨贷方抵消规则数据，是第一名唯一可行的赢得式获客路径。"
        ),
    ),
    Opportunity(
        key="carbon_offset_accounting",
        name_zh="碳抵消账户核算 SaaS",
        thesis_zh=(
            "「offset account」的另一语义：碳抵消账户。面向中小企业的碳信用登记、"
            "核算与披露工具。作为诚实的对照项纳入评估。"
        ),
        scores={
            "solo_executability": 4,
            "regulatory_clarity": 5,
            "willingness_to_pay": 6,
            "channel_access": 3,
            "demand_durability": 7,
            "defensibility": 4,
            "market_size": 7,
            "time_to_first_revenue": 3,
        },
        justifications_zh={
            "solo_executability": (
                "需深度掌握 GHG Protocol、ISO 14064 等标准体系并持续跟踪其修订，"
                "且核算结果通常需第三方核证，单人难以支撑。"
            ),
            "regulatory_clarity": "各司法区强制披露要求正在快速变化，合规目标处于移动状态。",
            "willingness_to_pay": "受强制披露驱动，企业预算真实存在。",
            "channel_access": "同样需要行业信誉，且已有大量资本充足的在位者。",
            "demand_durability": "强。由立法而非新闻驱动。",
            "defensibility": "中等。",
            "market_size": "大。",
            "time_to_first_revenue": "需先建立标准映射，首收慢。",
        },
        verdict_zh="否决。与来源信号无证据关联。",
        rejection_reason_zh=(
            "否决理由不是它不好，而是它与本项目的证据基础无关。"
            "关键词尖峰的成因已被确证为 ASIC 于 2026-07-29 发布 REP 837——"
            "同日同晨、同一主题、同一司法区。"
            "把碳抵消账户当作该信号的解读，是对已知因果关系的忽视。"
            "将其纳入评分矩阵的意义在于诚实：证明另一语义已被评估而非被忽略，"
            "而不是为了凑数。若要做碳核算业务，应当另起一份以碳披露立法为起点的分析，"
            "而不是借用一个房贷新闻的流量信号。"
        ),
    ),
]


def score_table(weights: dict[str, float] | None = None) -> list[dict[str, object]]:
    """Ranked score table, highest first."""
    rows = [
        {
            "key": o.key,
            "name_zh": o.name_zh,
            "thesis_zh": o.thesis_zh,
            "scores": dict(o.scores),
            "justifications_zh": dict(o.justifications_zh),
            "verdict_zh": o.verdict_zh,
            "rejection_reason_zh": o.rejection_reason_zh,
            "weighted_score": round(o.weighted_score(weights), 4),
        }
        for o in OPPORTUNITIES
    ]
    rows.sort(key=lambda r: r["weighted_score"], reverse=True)
    for i, r in enumerate(rows, start=1):
        r["rank"] = i
    return rows


def rank_stability(
    trials: int = 20_000, concentration: float = 60.0, seed: int = 20260730
) -> dict[str, object]:
    """Test whether the winner survives perturbation of the weights.

    Weights are resampled from a Dirichlet distribution centred on the declared
    weights. ``concentration`` controls how far they wander: higher means the
    sampled weights stay closer to the declared ones. The reported figure is the
    share of trials in which each candidate ranks first.

    A winner that holds first place in well under 100% of trials must be
    described as contested in the text, not presented as a clear victor.
    """
    rng = np.random.default_rng(seed)
    keys = [c.key for c in CRITERIA]
    alpha = np.array([c.weight for c in CRITERIA]) * concentration
    matrix = np.array([[o.scores[k] for k in keys] for o in OPPORTUNITIES])

    sampled = rng.dirichlet(alpha, size=trials)
    totals = sampled @ matrix.T
    winners = np.argmax(totals, axis=1)
    counts = np.bincount(winners, minlength=len(OPPORTUNITIES))

    # Rank distribution for every candidate, so second place is also honest.
    order = np.argsort(-totals, axis=1)
    ranks = np.empty_like(order)
    rows = np.arange(trials)[:, None]
    ranks[rows, order] = np.arange(len(OPPORTUNITIES))[None, :] + 1

    return {
        "trials": trials,
        "dirichlet_concentration": concentration,
        "win_share": {
            OPPORTUNITIES[i].key: float(counts[i] / trials)
            for i in range(len(OPPORTUNITIES))
        },
        "mean_rank": {
            OPPORTUNITIES[i].key: float(ranks[:, i].mean())
            for i in range(len(OPPORTUNITIES))
        },
        "top_two_share": {
            OPPORTUNITIES[i].key: float((ranks[:, i] <= 2).mean())
            for i in range(len(OPPORTUNITIES))
        },
    }


# Alternative weightings a sceptical reader might insist on. Testing the ranking
# against a weighting chosen to *disagree* with ours is a stronger check than
# random perturbation, because random perturbation stays near our own priors.
ADVERSARIAL_WEIGHTINGS: dict[str, dict[str, float]] = {
    "declared": {c.key: c.weight for c in CRITERIA},
    "equal": {c.key: 1.0 / len(CRITERIA) for c in CRITERIA},
    # A venture investor's weighting: market size and defensibility dominate,
    # and the constraint of a single part-time founder is largely ignored.
    "vc_style": {
        "market_size": 0.32,
        "defensibility": 0.20,
        "demand_durability": 0.16,
        "willingness_to_pay": 0.16,
        "solo_executability": 0.06,
        "regulatory_clarity": 0.05,
        "channel_access": 0.04,
        "time_to_first_revenue": 0.01,
    },
    # A cash-constrained operator's weighting: get paid quickly or stop.
    "speed_first": {
        "time_to_first_revenue": 0.30,
        "solo_executability": 0.28,
        "willingness_to_pay": 0.20,
        "channel_access": 0.12,
        "regulatory_clarity": 0.06,
        "demand_durability": 0.02,
        "defensibility": 0.01,
        "market_size": 0.01,
    },
    # A compliance officer's weighting: legality above everything.
    "compliance_first": {
        "regulatory_clarity": 0.45,
        "solo_executability": 0.15,
        "willingness_to_pay": 0.12,
        "demand_durability": 0.10,
        "channel_access": 0.08,
        "defensibility": 0.05,
        "market_size": 0.03,
        "time_to_first_revenue": 0.02,
    },
}


def adversarial_ranking() -> dict[str, object]:
    """Re-rank under each alternative weighting, including hostile ones."""
    results: dict[str, object] = {}
    for name, weights in ADVERSARIAL_WEIGHTINGS.items():
        total = sum(weights.values())
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"weighting '{name}' sums to {total}")
        ranked = sorted(
            OPPORTUNITIES, key=lambda o: o.weighted_score(weights), reverse=True
        )
        results[name] = {
            "winner": ranked[0].key,
            "winner_name_zh": ranked[0].name_zh,
            "order": [o.key for o in ranked],
            "scores": {o.key: round(o.weighted_score(weights), 3) for o in ranked},
        }
    winners = {v["winner"] for v in results.values()}  # type: ignore[index]
    results["unanimous"] = len(winners) == 1
    results["distinct_winners"] = sorted(winners)
    return results


def selected_opportunity() -> Opportunity:
    """The highest-scoring candidate under the declared weights."""
    return max(OPPORTUNITIES, key=lambda o: o.weighted_score())


def build_results() -> dict[str, object]:
    stability = rank_stability()
    table = score_table()
    winner = selected_opportunity()
    return {
        "criteria": [
            {
                "key": c.key,
                "name_zh": c.name_zh,
                "weight": c.weight,
                "rationale_zh": c.rationale_zh,
            }
            for c in CRITERIA
        ],
        "table": table,
        "stability": stability,
        "stability_loose": rank_stability(concentration=12.0),
        "adversarial": adversarial_ranking(),
        "selected": winner.key,
        "selected_name_zh": winner.name_zh,
        "selected_score": round(winner.weighted_score(), 4),
        "runner_up": table[1]["key"],
        "score_gap": round(
            table[0]["weighted_score"] - table[1]["weighted_score"], 4
        ),
    }
