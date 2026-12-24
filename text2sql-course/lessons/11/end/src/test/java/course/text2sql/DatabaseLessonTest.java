package course.text2sql;

import java.sql.*;
import java.nio.file.*;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class DatabaseLessonTest {
    @Test void aggregationRepairAndReadOnlyAccount() throws Exception {
        try(var connection=DriverManager.getConnection("jdbc:mysql://db:3306/text2sql_course?useSSL=false&allowPublicKeyRetrieval=true","course_reader","demo-readonly-local")) {
            for(String version:new String[]{"before","after"}) {
                String sql=Files.readString(Path.of(System.getProperty("course.root",".."),"labs/01-refund/"+version+".sql"));
                try(var st=connection.createStatement();var rs=st.executeQuery(sql)) {
                    assertTrue(rs.next());assertEquals(version.equals("before")?17000:7000,rs.getInt(1));
                }
            }
            try(var st=connection.createStatement()) {
                SQLException denied=assertThrows(SQLException.class,()->st.executeUpdate("UPDATE orders SET paid_cents=paid_cents WHERE id=-1"));
                assertEquals(1142,denied.getErrorCode());
            }
        }
    }
}
