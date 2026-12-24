package course.text2sql;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import java.util.*;
import static course.text2sql.Types.*;

/** 固定响应的教学模拟，不调用模型API。 */
class StageTest {
    @Test void stageBehavior() throws Exception {
        QueryPlanner fake = new QueryPlanner(null) {
            @Override public Decision interpret(Session s) {
                return new Decision("query","明确问法",List.of(),new Plan("paid","2026-09-01","2026-10-01","day",null,false),List.of("orders"),Map.of(
                    "metric",List.of(new Evidence(0,"支付金额")),"date",List.of(new Evidence(0,"2026年9月")),"dimension",List.of(new Evidence(0,"按天"))));
            }
        };
        var database=mock(ReadOnlyQueryExecutor.class);
        when(database.execute(any())).thenReturn(List.of(List.of("2026-09-01",100)));
        var api=new SessionController(new Workflow(fake,database));
        var initial=api.create(Map.of("question","2026年9月支付金额按天统计"));
        assertEquals("confirm",initial.stage); verifyNoInteractions(database);
        var revised=api.respond(initial.id,new Reply(0,"reply","2026年9月支付金额按天统计",null));
        assertEquals(1,revised.revision);
        assertThrows(org.springframework.web.server.ResponseStatusException.class,()->api.respond(initial.id,new Reply(0,"confirm",null,null)));
        var done=api.respond(initial.id,new Reply(1,"confirm",null,null));
        assertEquals("done",done.stage);
        assertThrows(org.springframework.web.server.ResponseStatusException.class,()->api.respond(initial.id,new Reply(done.revision,"confirm",null,null)));
        verify(database,times(1)).execute(any());
        var partial=new Session(); partial.stage="clarify";
        partial.decision=new Decision("clarify","补日期",List.of("date"),new Plan("paid",null,null,"day",null,false),List.of("orders"),Map.of());
        QueryRules.choose(partial,new Choice(null,"2026-09-01","2026-10-01"));
        assertEquals("day",partial.decision.plan().dimension()); assertEquals("chosen",partial.stage);

    }
}
