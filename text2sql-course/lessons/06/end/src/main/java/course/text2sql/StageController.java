package course.text2sql;
import java.util.Map;
import org.springframework.web.bind.annotation.*;
import static course.text2sql.Types.*;
@RestController
public class StageController {
    private final QueryPlanner planner;
    public StageController(QueryPlanner planner) { this.planner = planner; }
    @GetMapping("/health") public Map<String,String> health() { return Map.of("status","ok"); }
    @PostMapping("/plan") public Session plan(@RequestBody String question) throws Exception {
        Session session = new Session();
        session.messages.add(question);
        session.decision = planner.interpret(session);
        if (session.decision.status().equals("query")) {
            Decision d = session.decision;
            session.decision = new Decision(d.status(), d.reason(), d.missing_fields(), PlanContract.normalize(d.plan()), d.tables(), d.evidence());
        }
        return session;
    }
}
