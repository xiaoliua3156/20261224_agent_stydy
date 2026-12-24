package course.text2sql;
import java.util.Map;
import org.springframework.web.bind.annotation.*;
import static course.text2sql.Types.*;
@RestController
public class StageController {
    private final QueryPlanner planner;
    private final ReadOnlyQueryExecutor database;
    public StageController(QueryPlanner planner, ReadOnlyQueryExecutor database) {
        this.planner = planner;
        this.database = database;
    }
    @GetMapping("/health") public Map<String,String> health() { return Map.of("status","ok"); }
    @PostMapping("/plan") public Session plan(@RequestBody String question) throws Exception {
        Session session = new Session();
        session.messages.add(question);
        session.decision = planner.interpret(session);
        QueryRules.check(session);
        return session;
    }
    @PostMapping("/compile") public Sql compile(@RequestBody Plan plan) {
        return SemanticSqlCompiler.compile(PlanContract.normalize(plan));
    }
    public record ConfirmedPlan(Plan plan, boolean approved) {}
    @PostMapping("/execute") public java.util.List<java.util.List<Object>> execute(@RequestBody ConfirmedPlan input) throws java.sql.SQLException {
        if (!input.approved()) throw new IllegalArgumentException("请先核对计划，再明确批准执行");
        return database.execute(compile(input.plan()));
    }
}
