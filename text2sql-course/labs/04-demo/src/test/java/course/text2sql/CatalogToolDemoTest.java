package course.text2sql;
import org.junit.jupiter.api.Test;
import org.springframework.ai.support.ToolCallbacks;
import static org.junit.jupiter.api.Assertions.*;
class CatalogToolDemoTest {
    @Test void registeredToolReturnsBusinessFacts() {
        var tool = ToolCallbacks.from(Catalog.DATA)[0];
        assertEquals("read_catalog",tool.getToolDefinition().name());
        String catalog=tool.call("{}");
        assertTrue(catalog.contains("orders.paid_at"));assertTrue(catalog.contains("paid"));
        assertFalse(catalog.contains("sales_summary"));
        System.out.println("TOOL: "+catalog);
    }
    @Test void correctedFixtureUsesCatalogNames() {
        var before=QueryPlanner.parseDecision(Json.resource("before.json"));
        var after=QueryPlanner.parseDecision(Json.resource("after.json"));
        assertEquals("sales_summary",before.tables().get(0));
        assertEquals("orders",after.tables().get(0));assertEquals("paid",after.plan().metric());
        assertEquals(before.plan().start(),after.plan().start());
        System.out.println("FIXTURE: guessed daily_revenue/sales_summary -> catalog paid/orders");
    }
}
