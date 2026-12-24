package course.text2sql;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import java.util.*;
import static course.text2sql.Types.*;

/** 固定响应的教学模拟，不调用模型API。 */
class StageTest {
    @Test void stageBehavior() throws Exception {
        var model = mock(org.springframework.ai.chat.model.ChatModel.class);
        var output = new org.springframework.ai.chat.model.ChatResponse(List.of(new org.springframework.ai.chat.model.Generation(
                new org.springframework.ai.chat.messages.AssistantMessage("{\"metric\":\"paid\",\"start\":\"2026-09-01\",\"end\":\"2026-10-01\",\"dimension\":\"day\",\"category\":null,\"end_inclusive\":false}"))));
        when(model.call(any(org.springframework.ai.chat.prompt.Prompt.class))).thenReturn(output);
        var plan = new StageController(new QueryPlanner(model)).plan("2026年9月支付金额按天统计");
        assertEquals("paid",plan.metric()); assertNull(plan.category());
        verify(model).call(any(org.springframework.ai.chat.prompt.Prompt.class));
    }
}
