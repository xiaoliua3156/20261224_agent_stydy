package course.text2sql;

import java.util.*;
import static course.text2sql.Types.*;

final class MeaningEvidence {
    static boolean metric(Session session) {
        if (session.choice.metric() != null) return session.choice.metric().equals(session.decision.plan().metric());
        // 最近一次谈到口径的用户消息覆盖旧口径；只补日期不使旧歧义重新生效。
        for (int i = session.messages.size() - 1; i >= 0; i--) {
            String text = session.messages.get(i);
            boolean ambiguous = Catalog.DATA.ambiguousTerms().stream()
                    .anyMatch(term -> text.toLowerCase(Locale.ROOT).contains(term.toLowerCase(Locale.ROOT)));
            String explicit = explicitMetric(text);
            if ((ambiguous || explicit != null) && text.matches(".*(?:不是|并非|不要按|不按|而非|或者).*")) return false;
            if (explicit != null) return explicit.equals(session.decision.plan().metric());
            if (ambiguous) return false;
        }
        return true;
    }
    private static String explicitMetric(String text) {
        // 否定或互斥口径不靠“出现了指标名”来解除追问。
        boolean paid = text.matches(".*(?:支付金额|实付|支付总额).*"), count = text.matches(".*(?:订单数|订单.*(?:计数|数量)|多少单).*");
        boolean payment = text.matches(".*(?:支付|付款).*"), refund = text.contains("退款") && !text.contains("不扣退款");
        if (paid && refund && text.matches(".*(?:减|扣).*")) {
            boolean all = text.matches(".*(?:全部|所有).*"), completed = text.matches(".*(?:完成|completed).*"), assigned = text.matches(".*(?:这些订单|该批订单|各自|该批).*" );
            return all && completed && assigned ? "net" : null;
        }
        if (payment && count && !paid) return "count";
        if (paid) return "paid";
        if (text.contains("已发货订单数")) return "shipped_orders";
        if (text.contains("库存余额")) return "stock_qty";
        return null;
    }
    static boolean date(Session session) {
        Plan plan = session.decision.plan();
        if (session.choice.start() != null) return session.choice.start().equals(plan.start()) && session.choice.end().equals(plan.end());
        List<Evidence> quotes = session.decision.evidence().getOrDefault("date", List.of());
        // 必须解析引用本身，且结果与计划一致；普通业务词不能充当日期。
        List<Evidence> dates = quotes.stream().filter(item -> DateEvidence.parse(item.quote()).isPresent()).toList();
        return !dates.isEmpty() && dates.stream().allMatch(item ->
                DateEvidence.parse(item.quote()).orElseThrow().matches(plan)
                && DateEvidence.parse(session.messages.get(item.message())).map(range -> range.matches(plan)).orElse(false));
    }
}
