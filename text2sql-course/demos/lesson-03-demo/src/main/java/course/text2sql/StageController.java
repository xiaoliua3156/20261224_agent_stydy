package course.text2sql;
import java.util.Map;
import org.springframework.web.bind.annotation.*;
import static course.text2sql.Types.*;
@RestController
public class StageController {
    private final QueryPlanner planner;
    public StageController(QueryPlanner planner) { this.planner = planner; }
    @GetMapping("/health") public Map<String,String> health() { return Map.of("status","ok"); }
    @PostMapping("/plan") public Plan plan(@RequestBody String question) throws Exception {
        return planner.interpret(question);
    }
}
