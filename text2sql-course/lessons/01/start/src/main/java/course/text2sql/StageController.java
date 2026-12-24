package course.text2sql;
import java.util.Map;
import org.springframework.web.bind.annotation.*;
@RestController
public class StageController {
    @GetMapping("/health") public Map<String,String> health() { return Map.of("status","ok"); }
}
