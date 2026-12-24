package com.teachdemo.ecommerce;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles({"test", "course-debug"})
class RuntimeOrderContextTests {

    @Autowired
    private MockMvc mockMvc;

    @Test
    void shouldReturnJuneOrderSummariesForCourseRuntimeContext() throws Exception {
        mockMvc.perform(get("/api/course-debug/users/U1001/order-context")
                .param("month", "6")
                .param("limit", "50"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.orders.length()").value(4))
            .andExpect(jsonPath("$.data.truncated").value(false))
            .andExpect(jsonPath("$.data.limit").value(50))
            .andExpect(jsonPath("$.data.orders[0].orderNo").value("SO20260605103000012-a1000012"))
            .andExpect(jsonPath("$.data.orders[0].itemSummary[0]").value("定制机械键盘"))
            .andExpect(jsonPath("$.data.orders[0].items[0].productName").value("定制机械键盘"))
            .andExpect(jsonPath("$.data.orders[0].items[0].quantity").value(1))
            .andExpect(jsonPath("$.data.orders[0].items[0].returnable").value(false))
            .andExpect(jsonPath("$.data.orders[0].returnable").value(false))
            .andExpect(jsonPath("$.data.orders[0].totalAmount").isNumber())
            .andExpect(jsonPath("$.data.orders[0].deliveredAt").isNotEmpty())
            .andExpect(jsonPath("$.data.orders[1].items[0].returnable").value(true))
            .andExpect(jsonPath("$.data.orders[1].returnable").value(true))
            .andExpect(jsonPath("$.data.orders[3].orderNo").value("SO20260601090000008-a1000008"))
            .andExpect(jsonPath("$.data.orders[0].userId").doesNotExist())
            .andExpect(jsonPath("$.data.orders[0].mobile").doesNotExist())
            .andExpect(jsonPath("$.data.orders[0].address").doesNotExist());
    }

    @Test
    void shouldMarkOrderContextAsTruncatedWhenLimitCutsOffResults() throws Exception {
        mockMvc.perform(get("/api/course-debug/users/U1001/order-context").param("limit", "2"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.orders.length()").value(2))
            .andExpect(jsonPath("$.data.truncated").value(true))
            .andExpect(jsonPath("$.data.limit").value(2));
    }

    @Test
    void shouldRejectInvalidOrderMonth() throws Exception {
        mockMvc.perform(get("/api/course-debug/users/U1001/order-context").param("month", "13"))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("ORDER_MONTH_INVALID"));
    }

    @Test
    void shouldNotExposeOrderContextFromGeneralUserApi() throws Exception {
        mockMvc.perform(get("/api/users/U1001/order-context"))
            .andExpect(status().isNotFound());
    }
}
