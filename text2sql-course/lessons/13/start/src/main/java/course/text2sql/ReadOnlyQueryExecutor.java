package course.text2sql;

import java.sql.*;
import java.util.*;
import javax.sql.DataSource;
import org.springframework.stereotype.Component;
import static course.text2sql.Types.Sql;

@Component
public class ReadOnlyQueryExecutor {
    private final DataSource dataSource;
    public ReadOnlyQueryExecutor(DataSource dataSource) { this.dataSource = dataSource; }
    public List<List<Object>> execute(Sql sql) throws SQLException {
        try (Connection connection = dataSource.getConnection()) {
            connection.setReadOnly(true);
            connection.setAutoCommit(false);
            try (Statement control = connection.createStatement()) {
                control.execute("SET SESSION MAX_EXECUTION_TIME=1500");
            }
            try (PreparedStatement statement = connection.prepareStatement(sql.text())) {
                statement.setQueryTimeout(3);
                statement.setMaxRows(1001);
                for (int i = 0; i < sql.params().size(); i++) statement.setObject(i + 1, sql.params().get(i));
                List<List<Object>> rows = new ArrayList<>();
                try (ResultSet result = statement.executeQuery()) {
                    while (result.next()) {
                        List<Object> row = new ArrayList<>();
                        for (int i = 1; i <= result.getMetaData().getColumnCount(); i++) row.add(result.getObject(i));
                        rows.add(row);
                        if (rows.size() > 1000) throw new SQLException("结果超过1000行，请缩小范围");
                    }
                }
                connection.rollback();
                return rows;
            }
        }
    }
}
