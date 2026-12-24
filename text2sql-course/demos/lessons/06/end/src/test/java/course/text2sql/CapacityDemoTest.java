package course.text2sql;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static course.text2sql.Types.*;
class CapacityDemoTest {
    @Test void clearPaidPlanPasses() {
        Plan normalized = PlanContract.normalize(new Plan("paid", "2026-09-01", "2026-09-30", "day", null, true));
        assertEquals("2026-10-01", normalized.end());
        assertFalse(normalized.end_inclusive());
    }
    @Test void unsupportedNetCategoryStops() {
        var exception = assertThrows(IllegalArgumentException.class, () ->
            PlanContract.normalize(new Plan("net", "2026-09-01", "2026-09-30", "category", null, true)));
        assertEquals("不支持该指标或分组", exception.getMessage());
        System.out.println("net / category -> " + exception.getMessage());
    }
}
