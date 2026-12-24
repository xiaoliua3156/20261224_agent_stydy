package course.text2sql;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
class RegistryDemoTest {
    @Test void registrySeparatesSummaryFromCalculation() throws Exception {
        var summary=Json.M.readTree(Catalog.DATA.readCatalog());
        assertEquals("支付成功订单实付金额",summary.at("/metrics/paid/name").asText());
        assertTrue(summary.at("/metrics/paid/expression").isMissingNode());
        assertEquals("COALESCE(SUM(o.paid_cents),0)",Catalog.DATA.metrics().get("paid").expression());
        assertTrue(Catalog.DATA.ambiguousTerms().contains("销售额"));
        assertFalse(Catalog.DATA.metrics().get("paid").aliases().contains("销售额"));
        System.out.println("REGISTRY: summary omits expression; typed catalog retains calculation");
    }
    @Test void changedDescriptionFlowsToToolWithoutChangingJava() throws Exception {
        var copy=Json.M.readTree(Json.resource("semantic-model.json"));
        ((com.fasterxml.jackson.databind.node.ObjectNode)copy.at("/metrics/paid"))
            .put("description","教学标记：支付日归属，金额单位分");
        var catalog=Json.read(copy.toString(),Catalog.class);
        var returned=Json.M.readTree(catalog.readCatalog());
        assertEquals("教学标记：支付日归属，金额单位分",returned.at("/metrics/paid/description").asText());
        assertFalse(Catalog.DATA.metrics().get("paid").description().contains("教学标记"));
        System.out.println("UPDATE: in-memory description reaches tool; original registry unchanged");
    }
}
