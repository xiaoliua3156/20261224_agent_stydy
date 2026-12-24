package basic;
import java.util.Map;
import com.alibaba.cloud.ai.graph.*;
import com.alibaba.cloud.ai.graph.checkpoint.config.SaverConfig;
import com.alibaba.cloud.ai.graph.checkpoint.savers.MemorySaver;
import com.alibaba.cloud.ai.graph.state.strategy.ReplaceStrategy;
import static com.alibaba.cloud.ai.graph.action.AsyncNodeAction.node_async;
public class GraphDemo {
    public static void main(String[] args) throws Exception {
        var builder = new StateGraph(() -> Map.of(
            "question", new ReplaceStrategy(), "stage", new ReplaceStrategy()));
        builder.addNode("prepare", node_async(state -> {
            String question = (String) state.value("question").orElseThrow();
            System.out.println("question=" + question);
            return Map.of("stage", "confirm");
        }));
        builder.addEdge(StateGraph.START, "prepare");
        builder.addEdge("prepare", StateGraph.END);
        var graph = builder.compile(CompileConfig.builder().saverConfig(
            SaverConfig.builder().register(new MemorySaver()).build()).build());
        var config = RunnableConfig.builder().threadId("basic-38").build();
        graph.invokeAndGetOutput(Map.of("question", "2026年9月支付金额按天统计"), config);
        System.out.println("saved stage=" + graph.getState(config).state().value("stage").orElseThrow());
    }
}
