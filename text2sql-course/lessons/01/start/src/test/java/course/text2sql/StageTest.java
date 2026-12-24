package course.text2sql;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import java.util.*;

/** 固定响应的教学模拟，不调用模型API。 */
class StageTest {
    @Test void stageBehavior() throws Exception {
        assertEquals("ok", new StageController().health().get("status"));
    }
}
