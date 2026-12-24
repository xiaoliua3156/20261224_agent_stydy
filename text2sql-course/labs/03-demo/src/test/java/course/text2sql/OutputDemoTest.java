package course.text2sql;
import org.junit.jupiter.api.Test;
import org.springframework.ai.converter.BeanOutputConverter;
import com.fasterxml.jackson.databind.ObjectMapper;
import static org.junit.jupiter.api.Assertions.*;
class OutputDemoTest {
    // 教学模拟：固定模型响应，只验证转换边界。
    static final String GOOD = """
        {"metric":"paid","start":"2026-09-01","end":"2026-09-30","dimension":"day","category":null,"end_inclusive":true}
        """;
    @Test void fencedJsonIsHandledAtConversionBoundary() throws Exception {
        String fenced = "```json\n" + GOOD + "```";
        assertThrows(com.fasterxml.jackson.core.JsonProcessingException.class,
            () -> new ObjectMapper().readTree(fenced));
        var plan = new BeanOutputConverter<>(Types.Plan.class).convert(fenced);
        assertEquals("paid", plan.metric());
        assertNull(plan.category());
        System.out.println("FENCE: plain JSON parser rejects; BeanOutputConverter returns paid/null");
    }
    @Test void stringNullIsNotJsonNull() {
        var converter = new BeanOutputConverter<>(Types.Plan.class);
        var wrong = converter.convert(GOOD.replace("\"category\":null", "\"category\":\"null\""));
        assertEquals("null", wrong.category());
        var corrected = converter.convert(GOOD);
        assertNull(corrected.category());
        System.out.println("NULL: quoted value stays String; corrected JSON null becomes Java null");
    }
    @Test void fixedResponsePassesThroughActualPlanner() {
        var model = org.mockito.Mockito.mock(org.springframework.ai.chat.model.ChatModel.class);
        var response = new org.springframework.ai.chat.model.ChatResponse(java.util.List.of(
            new org.springframework.ai.chat.model.Generation(new org.springframework.ai.chat.messages.AssistantMessage(GOOD))));
        org.mockito.Mockito.when(model.call(org.mockito.ArgumentMatchers.any(org.springframework.ai.chat.prompt.Prompt.class))).thenReturn(response);
        var plan = new QueryPlanner(model).interpret("统计2026年9月1日至9月30日支付成功订单实付金额，按天汇总。");
        assertEquals("day",plan.dimension());assertNull(plan.category());
    }
}
