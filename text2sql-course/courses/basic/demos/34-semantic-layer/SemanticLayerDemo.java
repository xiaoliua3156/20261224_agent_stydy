import java.time.LocalDate;
import java.util.List;
import java.util.Map;

public class SemanticLayerDemo {
    record Plan(String metric, String dimension, LocalDate start, LocalDate end) {}
    record Metric(String source, String value, String timeColumn, String condition) {}
    record Sql(String text, List<LocalDate> params) {}

    static final Map<String, Metric> METRICS = Map.of(
        "paid", new Metric("orders", "SUM(paid_cents)", "paid_at", "status='paid'")
    );

    static Sql compile(Plan plan) {
        Metric metric = METRICS.get(plan.metric());
        if (metric == null) throw new IllegalArgumentException("unsupported metric");
        if (!plan.dimension().equals("day")) {
            throw new IllegalArgumentException("only day dimension is supported");
        }
        if (!plan.start().isBefore(plan.end())) {
            throw new IllegalArgumentException("start must be before end");
        }
        String group = "DATE(" + metric.timeColumn() + ")";
        String sql = "SELECT " + group + " AS day, " + metric.value()
            + " AS value FROM " + metric.source()
            + " WHERE " + metric.condition()
            + " AND " + metric.timeColumn() + ">=?"
            + " AND " + metric.timeColumn() + "<?"
            + " GROUP BY " + group + " ORDER BY day";
        return new Sql(sql, List.of(plan.start(), plan.end()));
    }

    public static void main(String[] args) {
        if (args.length != 0 && args.length != 4) {
            throw new IllegalArgumentException("usage: metric dimension start end");
        }
        Plan plan = args.length == 0
            ? new Plan("paid", "day", LocalDate.parse("2026-09-01"), LocalDate.parse("2026-10-01"))
            : new Plan(args[0], args[1], LocalDate.parse(args[2]), LocalDate.parse(args[3]));
        Sql sql = compile(plan);
        System.out.println(sql.text());
        System.out.println(sql.params());
    }
}
