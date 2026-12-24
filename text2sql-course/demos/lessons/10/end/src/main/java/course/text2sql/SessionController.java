package course.text2sql;

import java.util.*;
import java.util.stream.Stream;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;
import static course.text2sql.Types.*;

@RestController
public class SessionController {
    private final Workflow workflow;
    private final Object[] locks = Stream.generate(Object::new).limit(32).toArray();
    public SessionController(Workflow workflow) { this.workflow = workflow; }
    @GetMapping("/health") public Map<String, String> health() { return Map.of("status", "ok"); }
    @PostMapping("/sessions")
    public Session create(@RequestBody Map<String, String> body) {
        String question = body.get("question");
        if (question == null || question.isBlank()) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
        Session session = new Session();
        session.id = UUID.randomUUID().toString();
        session.messages.add(question);
        workflow.start(session);
        return workflow.get(session.id);
    }
    @GetMapping("/sessions/{id}") public Session get(@PathVariable String id) { return workflow.get(id); }
    @PostMapping("/sessions/{id}/respond")
    public Session respond(@PathVariable String id, @RequestBody Reply reply) throws Exception {
        // 同一会话的检查与推进不可交错，否则两个旧卡片可能同时通过版本检查。
        synchronized (locks[Math.floorMod(id.hashCode(), locks.length)]) {
            Session session = workflow.get(id);
            if (!Set.of("confirm", "clarify").contains(session.stage)) {
                throw new ResponseStatusException(HttpStatus.CONFLICT);
            }
            switch (reply.action()) {
                case "confirm" -> {
                    if (!session.stage.equals("confirm")) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
                    session.stage = "approved";
                }
                case "cancel" -> session.stage = "cancelled";
                case "reply" -> {
                    if (reply.text() == null || reply.text().isBlank()) throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
                    if (session.choice.metric() != null || session.choice.start() != null) {
                        session.messages.add("此前本人选择的口径和日期：" + session.choice);
                    }
                    session.messages.add(reply.text());
                    session.choice = new Choice(null, null, null);
                    session.stage = "pending";
                }
                default -> throw new ResponseStatusException(HttpStatus.BAD_REQUEST);
            }
            workflow.resume(session);
            return workflow.get(id);
        }
    }
}
