package course.text2sql;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import java.util.*;
import static course.text2sql.Types.*;

/** 固定响应的教学模拟，不调用模型API。 */
class StageTest {
    @Test void stageBehavior() throws Exception {
        var plan = new Plan("paid","2026-09-01","2026-10-01","day",null,false);
        var decision = new Decision("query","口径明确",List.of(),plan,List.of("orders"),Map.of(
            "metric",List.of(new Evidence(0,"支付金额")),
            "date",List.of(new Evidence(0,"2026年9月")),
            "dimension",List.of(new Evidence(0,"按天"))));
        QueryPlanner fake = new QueryPlanner(null) {
            @Override public Decision interpret(Session s) { return decision; }
        };
        var database = mock(ReadOnlyQueryExecutor.class);
        var api = new StageController(fake,database);
        var session=api.plan("2026年9月支付金额按天统计");
        assertEquals("paid",session.decision.plan().metric());
        assertTrue(Catalog.DATA.readCatalog().contains("paid"));
        assertEquals(decision, QueryPlanner.parseDecision(Json.write(decision)));
        assertEquals("2026-10-01",PlanContract.normalize(new Plan("paid","2026-09-01","2026-09-30","day",null,true)).end());
        assertEquals("review",session.stage);
        session.messages=List.of("2026年9月销售额按天");
        session.decision=new Decision("query","教学模拟：擅自猜口径",List.of(),plan,List.of("orders"),Map.of(
            "metric",List.of(new Evidence(0,"销售额")),"date",List.of(new Evidence(0,"2026年9月")),"dimension",List.of(new Evidence(0,"按天"))));
        QueryRules.check(session); assertEquals("clarify",session.stage);
        assertTrue(session.decision.missing_fields().contains("metric"));
        var sql=api.compile(plan);
        assertTrue(sql.text().contains("?")); assertFalse(sql.text().contains("2026-09-01"));
        assertEquals(List.of("2026-09-01","2026-10-01"),sql.params());
        assertThrows(IllegalArgumentException.class,()->api.execute(new StageController.ConfirmedPlan(plan,false)));
        verifyNoInteractions(database);
        when(database.execute(any())).thenReturn(List.of(List.of("2026-09-01",100)));
        assertEquals(1,api.execute(new StageController.ConfirmedPlan(plan,true)).size());
        verify(database,times(1)).execute(any());

    }
}
