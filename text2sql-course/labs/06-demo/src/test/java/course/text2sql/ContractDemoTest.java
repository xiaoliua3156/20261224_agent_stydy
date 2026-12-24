package course.text2sql;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static course.text2sql.Types.*;
class ContractDemoTest {
    @Test void unsupportedPairIsRejected() {
        var bad=new Plan("net","2026-09-01","2026-10-01","category",null,false);
        assertThrows(IllegalArgumentException.class,()->PlanContract.validate(bad));
        assertDoesNotThrow(()->PlanContract.validate(new Plan("net","2026-09-01","2026-10-01","day",null,false)));
        System.out.println("CAPABILITY: net/category rejected; explicit net/day accepted");
    }
    @Test void inclusiveEndIsNormalizedOnce() {
        var raw=new Plan("paid","2026-09-01","2026-09-30","day",null,true);
        var plan=PlanContract.normalize(raw);
        assertEquals("2026-10-01",plan.end());assertFalse(plan.end_inclusive());
        assertEquals(plan,PlanContract.normalize(plan));
        System.out.println("DATE: Sep30 inclusive -> Oct01 exclusive; second normalization unchanged");
    }
    @Test void emptyRangeAndUnsupportedFilterAreRejected() {
        assertThrows(IllegalArgumentException.class,()->PlanContract.normalize(new Plan("paid","2026-09-01","2026-09-01","day",null,false)));
        assertThrows(IllegalArgumentException.class,()->PlanContract.normalize(new Plan("net","2026-09-01","2026-10-01","day","键盘",false)));
    }
    @Test void stockRequiresKnownSnapshot() {
        assertDoesNotThrow(()->PlanContract.normalize(new Plan("stock_qty","2026-10-31","2026-10-31","none",null,true)));
        assertThrows(IllegalArgumentException.class,()->PlanContract.normalize(new Plan("stock_qty","2026-10-30","2026-10-30","none",null,true)));
    }
}
