package course.text2sql;

import com.alibaba.cloud.ai.graph.*;
import com.alibaba.cloud.ai.graph.action.*;
import java.util.*;
import java.util.concurrent.CompletableFuture;

/** 只有API明确改变等待状态后，图才继续走到执行或重新规划。 */
final class HumanFeedbackNode implements AsyncNodeActionWithConfig, InterruptableAction {
    @Override
    public Optional<InterruptionMetadata> interrupt(String node, OverAllState state, RunnableConfig config) {
        var session = StateCodec.read(state);
        return Set.of("clarify", "confirm").contains(session.stage)
                ? Optional.of(InterruptionMetadata.builder(node, state).addMetadata("stage", session.stage).build())
                : Optional.empty();
    }
    @Override
    public CompletableFuture<Map<String, Object>> apply(OverAllState state, RunnableConfig config) {
        return CompletableFuture.completedFuture(StateCodec.write(StateCodec.read(state)));
    }
}
