package course.text2sql;

import java.util.*;
import org.springframework.ai.tool.annotation.Tool;

public record Catalog(Map<String, Object> models, List<Object> relationships,
        Map<String, Metric> metrics, List<String> ambiguousTerms, Map<String, String> dimensionDefinitions) {
    public static final Catalog DATA = Json.read(Json.resource("semantic-model.json"), Catalog.class);
    public record Metric(String name, List<String> aliases, String description, Set<String> dimensions,
            Set<String> tables, String source, String timeColumn, String condition, String expression,
            String categoryJoin, String categoryExpression, String snapshotDate) {}

    @Tool(name = "read_catalog", description = "Read metric definitions, aliases, dimensions, candidate models and relationships before planning.")
    public String readCatalog() {
        Map<String, Object> definitions = new LinkedHashMap<>();
        metrics.forEach((key, metric) -> definitions.put(key, new TreeMap<>(Map.of("name", metric.name(),
                "aliases", metric.aliases(), "description", metric.description(),
                "dimensions", metric.dimensions().stream().sorted().toList(),
                "tables", metric.tables().stream().sorted().toList()))));
        return Json.write(new TreeMap<>(Map.of("models", models, "relationships", relationships,
                "metrics", definitions, "ambiguousTerms", ambiguousTerms)));
    }
}
