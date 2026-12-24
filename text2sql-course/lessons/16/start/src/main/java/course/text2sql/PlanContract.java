package course.text2sql;

import java.time.LocalDate;
import java.time.temporal.ChronoUnit;
import java.util.*;
import static course.text2sql.Types.Plan;

public final class PlanContract {
    public static Plan normalize(Plan plan) {
        if (plan.end_inclusive() == null) throw new IllegalArgumentException("缺少日期末日包含标记");
        LocalDate end = LocalDate.parse(plan.end());
        if (Boolean.TRUE.equals(plan.end_inclusive())) end = end.plusDays(1);
        Plan normalized = new Plan(plan.metric(), plan.start(), end.toString(), plan.dimension(), plan.category(), false);
        validate(normalized);
        return normalized;
    }
    public static void validate(Plan plan) {
        var metric = Catalog.DATA.metrics().get(plan.metric());
        if (metric == null || !metric.dimensions().contains(plan.dimension())) {
            throw new IllegalArgumentException("不支持该指标或分组");
        }
        long days = ChronoUnit.DAYS.between(LocalDate.parse(plan.start()), LocalDate.parse(plan.end()));
        if (days <= 0 || days > 366) throw new IllegalArgumentException("日期范围须为1至366天");
        if (plan.category() != null && (plan.category().isBlank() || metric.categoryJoin() == null)) {
            throw new IllegalArgumentException("不支持该品类筛选");
        }
        if (metric.snapshotDate() != null && !(plan.start().equals(metric.snapshotDate()) && days == 1)) {
            throw new IllegalArgumentException("该日期没有受支持的库存快照");
        }
    }
    public static Set<String> required(Plan plan) {
        Set<String> tables = new HashSet<>(Catalog.DATA.metrics().get(plan.metric()).tables());
        if (plan.category() != null || plan.dimension().equals("category")) {
            tables.add("products");
            if (!plan.metric().equals("stock_qty")) tables.add("order_items");
        }
        return tables;
    }
}
