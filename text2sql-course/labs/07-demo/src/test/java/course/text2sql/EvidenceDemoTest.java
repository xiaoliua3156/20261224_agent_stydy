package course.text2sql;
import org.junit.jupiter.api.Test;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
import static course.text2sql.Types.*;
class EvidenceDemoTest {
    // 教学模拟：固定计划与引用进入真实 QueryRules。
    static Session sample(String question,String metric,String dateQuote,String metricQuote,String start,String end,String dimension) {
        var s=new Session();s.messages.add(question);
        var evidence=new HashMap<String,List<Evidence>>();
        evidence.put("metric",List.of(new Evidence(0,metricQuote)));
        evidence.put("date",List.of(new Evidence(0,dateQuote)));
        if(!dimension.equals("none"))evidence.put("dimension",List.of(new Evidence(0,"按天")));
        s.decision=new Decision("query","教学模拟：模型认为齐全",List.of(),new Plan(metric,start,end,dimension,null,false),
            List.of(metric.equals("stock_qty")?"inventory_balances":"orders"),evidence);
        return s;
    }
    @Test void ambiguousMetricForcesClarify() {
        var s=sample("2026年9月销售额按天","paid","2026年9月","销售额","2026-09-01","2026-10-01","day");
        QueryRules.check(s);assertEquals("clarify",s.stage);assertEquals(List.of("metric"),s.decision.missing_fields());assertEquals("day",s.decision.plan().dimension());
        System.out.println("AMBIGUITY: existing quote 销售额 -> clarify metric; day preserved");
    }
    @Test void ordinaryWordsCannotBeDateEvidence() {
        var s=sample("查询库存余额","stock_qty","库存余额","库存余额","2026-10-31","2026-11-01","none");
        QueryRules.check(s);assertEquals("clarify",s.stage);assertTrue(s.decision.missing_fields().contains("date"));
        System.out.println("DATE_EVIDENCE: 库存余额 is not a date -> clarify date");
    }
    @Test void inventedQuoteIsRejectedAsEvidence() {
        var s=sample("查询库存余额","stock_qty","2026年10月31日","库存余额","2026-10-31","2026-11-01","none");
        QueryRules.check(s);assertEquals("clarify",s.stage);
    }
    @Test void dateMustMatchPlan() {
        var s=sample("2026年9月支付金额按天","paid","2026年9月","支付金额","2026-10-01","2026-11-01","day");
        QueryRules.check(s);assertEquals("clarify",s.stage);assertTrue(s.decision.missing_fields().contains("date"));
    }
    @Test void explicitQuestionsContinueWithoutExtraClarification() {
        var paid=sample("2026年9月支付金额按天","paid","2026年9月","支付金额","2026-09-01","2026-10-01","day");
        QueryRules.check(paid);assertEquals("review",paid.stage);
        var stock=sample("查询2026年10月31日库存余额","stock_qty","2026年10月31日","库存余额","2026-10-31","2026-11-01","none");
        QueryRules.check(stock);assertEquals("review",stock.stage);
        System.out.println("CLEAR: explicit paid/day and dated stock -> review");
    }
}
