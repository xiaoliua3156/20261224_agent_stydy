package course.text2sql;

import java.util.*;
import java.util.concurrent.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.web.server.ResponseStatusException;
import static org.junit.jupiter.api.Assertions.*;
import static course.text2sql.Types.*;

/** 教学模拟验证流程，与真实模型得分分开。 */
class WorkflowTest {
    @Test void choicesCheckpointAndConcurrentConfirmation() throws Exception {
        var redis = new AiConfiguration().redisClient();
        var database = new ReadOnlyQueryExecutor(new DriverManagerDataSource(
                "jdbc:mysql://db:3306/text2sql_course?useSSL=false&allowPublicKeyRetrieval=true", "course_reader", "demo-readonly-local"));
        QueryPlanner fake = new QueryPlanner(null) {
            @Override public Decision interpret(Session s) {
                return new Decision("clarify", "请选择日期", List.of("date"),
                        new Plan("paid", null, null, "category", null, true),
                        List.of("orders", "order_items", "products"), Map.of(
                            "metric", List.of(new Evidence(0,"支付金额")),
                            "dimension", List.of(new Evidence(0,"按品类"))));
            }
        };
        try {
            var workflow = new Workflow(fake, database, redis);
            var controller = new SessionController(workflow);
            Session initial = controller.create(Map.of("question", "按品类列出支付金额"));
            assertEquals("clarify", initial.stage);assertEquals(0,initial.executions);
            assertThrows(ResponseStatusException.class, () -> controller.respond(initial.id,new Reply(0,"confirm",null,null)));
            Session chosen = controller.respond(initial.id, new Reply(0,"choose",null,new Choice(null,"2026-09-01","2026-10-01")));
            assertEquals("confirm",chosen.stage);assertEquals("category",chosen.decision.plan().dimension());
            var restored = new Workflow(fake,database,redis).get(initial.id);
            assertEquals(chosen.choice,restored.choice);assertEquals(chosen.decision,restored.decision);
            assertThrows(ResponseStatusException.class, () -> controller.respond(initial.id,new Reply(0,"confirm",null,null)));
            ExecutorService pool = Executors.newFixedThreadPool(2);
            try {
                Callable<Boolean> confirm = () -> {
                    try { return controller.respond(initial.id,new Reply(1,"confirm",null,null)).stage.equals("done"); }
                    catch (ResponseStatusException e) { assertEquals(409,e.getStatusCode().value());return false; }
                };
                var results = pool.invokeAll(List.of(confirm,confirm));
                assertNotEquals(results.get(0).get(),results.get(1).get());
            } finally { pool.shutdown(); }
            assertEquals(1,controller.get(initial.id).executions);
        } finally { redis.shutdown(); }
    }
}
