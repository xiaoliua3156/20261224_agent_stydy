package basic;
import com.alibaba.cloud.ai.graph.agent.ReactAgent;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.support.ToolCallbacks;
import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.converter.BeanOutputConverter;
public class ToolDemo {
    public static class Catalog {
        @Tool(name="read_catalog", description="Read the supported metric and its business meaning before planning")
        public String readCatalog() {
            System.out.println("TOOL read_catalog called");
            return "paid=支付成功订单实付金额，按支付日期归属；支持按天；单位分；仅提出计划。";
        }
    }
    public static StructuredDemo.Plan run(ChatModel model, String question) throws Exception {
        var converter = new BeanOutputConverter<>(StructuredDemo.Plan.class);
        var agent = ReactAgent.builder().name("catalog_planner").model(model)
            .instruction("必须先调用read_catalog。只按目录生成计划。end为排他日期，日期用ISO格式；"
                + "无品类筛选时category为JSON null。最终仅返回符合Schema的JSON对象，不要解释文字或Markdown。")
            .outputSchema(converter.getJsonSchema())
            .tools(ToolCallbacks.from(new Catalog())).build();
        String text = agent.call(question).getText();
        System.out.println("raw=" + text);
        return converter.convert(text);
    }
    public static void main(String[] args) throws Exception {
        String question = args.length == 0 ? "2026年9月支付成功订单实付金额按天统计" : args[0];
        System.out.println(run(DemoModels.create(), question));
    }
}
