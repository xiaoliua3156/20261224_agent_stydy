package course.text2sql;

import java.util.*;
import static course.text2sql.Types.*;

/** 指标表达式由目录定义，用户值始终作为参数绑定。 */
public final class SemanticSqlCompiler {
    public static Sql compile(Plan plan) {
        PlanContract.validate(plan);
        var metric = Catalog.DATA.metrics().get(plan.metric());
        String source = metric.source(), value = metric.expression();
        List<Object> params = new ArrayList<>(List.of(plan.start(), plan.end()));
        boolean category = plan.category() != null || plan.dimension().equals("category");
        if (category) {
            source += metric.categoryJoin();
            value = metric.categoryExpression();
        }
        String group = switch (plan.dimension()) {
            case "day" -> "DATE_FORMAT(" + metric.timeColumn() + ",'%Y-%m-%d')";
            case "month" -> "DATE_FORMAT(" + metric.timeColumn() + ",'%Y-%m')";
            case "category" -> "p.category";
            default -> null;
        };
        String where = metric.condition() + " AND " + metric.timeColumn() + ">=? AND " + metric.timeColumn() + "<?";
        if (plan.category() != null) {
            where += " AND p.category=?";
            params.add(plan.category());
        }
        String select = group == null ? "" : group + " AS dimension,";
        String grouping = group == null ? "" : " GROUP BY dimension ORDER BY dimension";
        return new Sql("SELECT " + select + value + " AS value FROM " + source + " WHERE " + where + grouping + " LIMIT 1001", params);
    }
}
