package basic;
import java.util.List;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.chat.messages.*;
import org.springframework.ai.chat.prompt.Prompt;
import org.springframework.ai.converter.BeanOutputConverter;
public class StructuredDemo {
    public record Plan(String metric, String start, String end, String dimension, String category) {}
    public static Plan run(ChatModel model, String question) {
        var converter = new BeanOutputConverter<>(Plan.class);
        String rule = "把明确的支付成功订单实付金额问题转为计划。metric=paid，dimension=day，"
            + "日期为ISO格式，end不包含。没有品类筛选时category为JSON null，不是字符串null。只返回JSON。";
        var prompt = new Prompt(List.of(new SystemMessage(rule + "\n" + converter.getFormat()),
            new UserMessage(question)));
        String text = model.call(prompt).getResult().getOutput().getText();
        System.out.println("raw=" + text);
        return converter.convert(text);
    }
    public static void main(String[] args) {
        String question = args.length == 0 ? "2026年9月支付成功订单实付金额按天统计" : args[0];
        System.out.println(run(DemoModels.create(), question));
    }
}
