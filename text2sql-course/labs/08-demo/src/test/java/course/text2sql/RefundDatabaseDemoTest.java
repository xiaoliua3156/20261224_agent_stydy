package course.text2sql;
import java.sql.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import static org.junit.jupiter.api.Assertions.*;
import static course.text2sql.Types.*;
class RefundDatabaseDemoTest {
    @Test @EnabledIfEnvironmentVariable(named="DEMO_JDBC_URL",matches=".+")
    void compiledNetMatchesIndependentExpectedAmount() throws Exception {
        try(var c=DriverManager.getConnection(System.getenv("DEMO_JDBC_URL"),"root","teaching-temp");var st=c.createStatement()) {
            st.execute("CREATE TEMPORARY TABLE orders(id INT,paid_cents INT,paid_at DATETIME,status VARCHAR(20))");
            st.execute("CREATE TEMPORARY TABLE refunds(order_id INT,amount_cents INT,status VARCHAR(20))");
            st.execute("INSERT INTO orders VALUES(1,10000,'2026-09-01','paid'),(2,4000,'2026-09-02','paid'),(3,5000,'2026-10-01','paid')");
            st.execute("INSERT INTO refunds VALUES(1,1000,'completed'),(1,2000,'completed'),(1,9000,'pending')");
            var sql=SemanticSqlCompiler.compile(new Plan("net","2026-09-01","2026-10-01","none",null,false));
            try(var ps=c.prepareStatement(sql.text())) {
                for(int i=0;i<sql.params().size();i++)ps.setObject(i+1,sql.params().get(i));
                try(var rs=ps.executeQuery()){assertTrue(rs.next());assertEquals(11000,rs.getInt("value"));}
            }
            System.out.println("DATABASE: (10000-1000-2000)+4000 = 11000; pending refund excluded; no-refund order retained");
        }
    }
}
