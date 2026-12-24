package course.text2sql;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.chat.prompt.Prompt;
import org.springframework.ai.converter.BeanOutputConverter;
import org.springframework.stereotype.Component;
import static course.text2sql.Types.*;
@Component
public class QueryPlanner {
    private final ChatModel model;
    public QueryPlanner(ChatModel model) { this.model = model; }
    public Plan interpret(String question) {
        var converter = new BeanOutputConverter<>(Plan.class);
        String instruction = "把明确的支付金额按天问题转换成计划。metric=paid，dimension=day，"
                + "category没有筛选时为JSON null。end_inclusive说明是否包含末日。仅生成计划，不执行。";
        var response = model.call(new Prompt(instruction + "\n" + converter.getFormat() + "\n" + question));
        return converter.convert(response.getResult().getOutput().getText());
    }
}
