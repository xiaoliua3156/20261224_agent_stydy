package basic;
import org.springframework.ai.converter.BeanOutputConverter;
public class ConversionDemo {
    public static void main(String[] args) {
        var converter = new BeanOutputConverter<>(StructuredDemo.Plan.class);
        String json = "{\"metric\":\"paid\",\"start\":\"2026-09-01\",\"end\":\"2026-10-01\",\"dimension\":\"day\",\"category\":null}";
        var normal = converter.convert(json);
        var literal = converter.convert(json.replace(":null", ":\"null\""));
        var fenced = converter.convert("```json\n" + json + "\n```");
        System.out.println("JSON null: " + (normal.category() == null));
        System.out.println("string null: " + "null".equals(literal.category()));
        System.out.println("code fence: " + normal.equals(fenced));
        if (normal.category() != null || !"null".equals(literal.category()) || !normal.equals(fenced))
            throw new IllegalStateException("conversion behavior changed");
    }
}
