package basic;
import java.sql.*;
import java.util.*;
public class EvaluationDemo {
    static List<Long> run(Connection connection, String sql) throws SQLException {
        List<Long> rows = new ArrayList<>();
        try (var statement = connection.createStatement(); var result = statement.executeQuery(sql)) {
            while (result.next()) rows.add(result.getLong(1));
        }
        return rows;
    }
    public static void main(String[] args) throws SQLException {
        String data = "WITH orders AS (SELECT 1 id,'paid' status,10000 paid_cents "
            + "UNION ALL SELECT 2,'pending',5000 UNION ALL SELECT 3,'paid',7000) ";
        String correct = data + "SELECT SUM(paid_cents) FROM orders WHERE status='paid'";
        String wrong = data + "SELECT SUM(paid_cents) FROM orders";
        List<Long> golden = List.of(17000L);
        try (var connection = DriverManager.getConnection(System.getenv("COURSE_JDBC_URL"),
                "course_reader", "demo-readonly-local")) {
            List<Long> goodRows = run(connection, correct);
            List<Long> badRows = run(connection, wrong);
            System.out.println("golden=" + golden);
            System.out.println("correct=" + goodRows + ", pass=" + golden.equals(goodRows));
            System.out.println("wrong=" + badRows + ", pass=" + golden.equals(badRows));
            if (!golden.equals(goodRows) || golden.equals(badRows)) {
                throw new IllegalStateException("fixture cannot distinguish the SQL error");
            }
        }
    }
}
