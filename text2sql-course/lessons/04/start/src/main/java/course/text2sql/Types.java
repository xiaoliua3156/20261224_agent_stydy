package course.text2sql;
public final class Types {
    public record Plan(String metric, String start, String end, String dimension,
                       String category, Boolean end_inclusive) {}
}
