package basic;
import java.sql.*;
public class SafetyDemo {
    public static void main(String[] args) throws SQLException {
        String url = System.getenv("COURSE_JDBC_URL");
        try (var connection = DriverManager.getConnection(url, "course_reader", "demo-readonly-local")) {
            String sql = "SELECT DATE(paid_at), SUM(paid_cents) FROM orders "
                + "WHERE status='paid' AND paid_at>=? AND paid_at<? "
                + "GROUP BY DATE(paid_at) ORDER BY DATE(paid_at)";
            try (var statement = connection.prepareStatement(sql)) {
                statement.setString(1, "2026-09-01");
                statement.setString(2, "2026-10-01");
                statement.setQueryTimeout(5);
                statement.setMaxRows(10);
                try (var rows = statement.executeQuery()) {
                    while (rows.next()) System.out.println(rows.getString(1) + "=" + rows.getLong(2));
                }
            }
            try (var probe = connection.createStatement()) {
                probe.executeUpdate("UPDATE orders SET paid_cents=paid_cents WHERE id=-1");
                throw new IllegalStateException("readonly probe unexpectedly allowed UPDATE");
            } catch (SQLException exception) {
                if (exception.getErrorCode() != 1142) throw exception;
                System.out.println("UPDATE rejected: 1142");
            }
        }
    }
}
