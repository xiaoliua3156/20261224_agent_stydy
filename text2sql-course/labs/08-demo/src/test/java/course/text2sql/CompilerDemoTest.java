package course.text2sql;
import org.junit.jupiter.api.Test;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;
import static course.text2sql.Types.*;
class CompilerDemoTest {
    @Test void categoryIsBoundAsAValue() {
        var plan=new Plan("paid","2026-09-01","2026-10-01","day","键盘",false);
        var sql=SemanticSqlCompiler.compile(plan);
        assertTrue(sql.text().contains("p.category=?"));assertFalse(sql.text().contains("键盘"));
        assertEquals(List.of("2026-09-01","2026-10-01","键盘"),sql.params());
        assertTrue(sql.text().contains("SUM(i.paid_cents)"));
        System.out.println("PARAMS: dates then category; user value kept outside SQL text");
    }
    @Test void controllerNormalizesBeforeCompile() {
        var sql=new StageController(null).compile(new Plan("paid","2026-09-01","2026-09-30","day",null,true));
        assertEquals(List.of("2026-09-01","2026-10-01"),sql.params());
        assertTrue(sql.text().contains("GROUP BY dimension ORDER BY dimension"));
    }
    @Test void compilerDoesNotAcceptUnsupportedPlan() {
        assertThrows(IllegalArgumentException.class,()->SemanticSqlCompiler.compile(new Plan("net","2026-09-01","2026-10-01","category",null,false)));
    }
}
