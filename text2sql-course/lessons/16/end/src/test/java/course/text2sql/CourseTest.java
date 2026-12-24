package course.text2sql;

import java.util.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static course.text2sql.Types.*;

/** 所有模型响应均为教学模拟；不调用外部API。 */
class CourseTest {
    static String response(String status, String reason, Object plan) {
        Map<String,Object> value=new LinkedHashMap<>();
        value.put("status",status);value.put("reason",reason);value.put("plan",plan);
        value.put("tables",List.of("orders"));value.put("missing_fields",List.of());value.put("evidence",Map.of());
        return Json.write(value);
    }
    @Test void unsupportedNullPlanBecomesRejection() {
        for(String reason:List.of("此口径不支持","该请求不受支持","超出支持范围","请求被拒绝，故reject")) {
            var d=QueryPlanner.parseDecision(response("query",reason,null));
            assertEquals("reject",d.status());assertNull(d.plan());assertEquals(reason,d.reason());
        }
    }
    @Test void missingPlanWithoutRejectionIsStillAnError() {
        assertThrows(IllegalArgumentException.class,()->QueryPlanner.parseDecision(response("query","查询支付金额",null)));
        assertThrows(RuntimeException.class,()->QueryPlanner.parseDecision("{broken"));
    }
    @Test void supportedPlanAndClarificationAreNotReclassified() {
        var plan=new Plan("paid","2026-09-01","2026-10-01","day",null,false);
        assertEquals("query",QueryPlanner.parseDecision(response("query","本题可以查询，其他口径不支持",plan)).status());
        assertEquals("clarify",QueryPlanner.parseDecision(response("clarify","请选择口径",plan)).status());
    }
    @Test void codeFenceAndJsonNullHaveAWorkingRepairPath() {
        var plan=new Plan("paid","2026-09-01","2026-10-01","day",null,false);
        String correct=response("query","明确",plan);
        assertNull(QueryPlanner.parseDecision("```json\n"+correct+"\n```").plan().category());
        assertFalse(Json.resource("decision-schema.json").isBlank());
    }
    @Test void sqlBindsValuesAndAggregatesRefundsFirst() {
        var sql=SemanticSqlCompiler.compile(new Plan("net","2026-09-01","2026-10-01","day",null,false));
        assertTrue(sql.text().contains("GROUP BY order_id"));
        assertEquals(List.of("2026-09-01","2026-10-01"),sql.params());
        assertFalse(sql.text().contains("2026-09-01"));
    }
    @Test void ambiguityAndDateEvidenceCanBeResolvedBySelection() {
        var s=new Session();s.messages.add("2026年9月销售额按天统计");
        s.decision=new Decision("query","教学模拟",List.of(),new Plan("paid","2026-09-01","2026-10-01","day",null,false),
                List.of("orders"),Map.of("metric",List.of(new Evidence(0,"销售额")),"date",List.of(new Evidence(0,"2026年9月")),
                "dimension",List.of(new Evidence(0,"按天"))));
        QueryRules.check(s);assertEquals("clarify",s.stage);
        QueryRules.choose(s,new Choice("paid",null,null));QueryRules.check(s);
        assertEquals("review",s.stage);assertEquals("day",s.decision.plan().dimension());
        assertTrue(DateEvidence.parse("库存余额").isEmpty());
        assertTrue(DateEvidence.parse("2026年9月").isPresent());
    }
}
