package com.teachdemo.ecommerce;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.forwardedUrl;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.teachdemo.ecommerce.config.DataInitializer;
import com.teachdemo.ecommerce.entity.AfterSaleRequest;
import com.teachdemo.ecommerce.entity.BalanceAccount;
import com.teachdemo.ecommerce.entity.OrderEntity;
import com.teachdemo.ecommerce.entity.Product;
import com.teachdemo.ecommerce.repository.AfterSaleRequestRepository;
import com.teachdemo.ecommerce.repository.AppAccountRepository;
import com.teachdemo.ecommerce.repository.ApprovalRecordRepository;
import com.teachdemo.ecommerce.repository.BalanceAccountRepository;
import com.teachdemo.ecommerce.repository.BalanceTransactionRepository;
import com.teachdemo.ecommerce.repository.CartItemRepository;
import com.teachdemo.ecommerce.repository.OrderRepository;
import com.teachdemo.ecommerce.repository.ProductRepository;
import com.teachdemo.ecommerce.repository.RefundRequestRepository;
import com.jayway.jsonpath.JsonPath;
import java.math.BigDecimal;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Primary;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockHttpSession;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

@SpringBootTest(properties = "agent.service.auth-token=test-agent-service-token")
@AutoConfigureMockMvc
@ActiveProfiles("test")
class EcommerceBackendApplicationTests {

    private static final String AGENT_SERVICE_TOKEN = "test-agent-service-token";

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private AppAccountRepository appAccountRepository;

    @Autowired
    private ProductRepository productRepository;

    @Autowired
    private BalanceAccountRepository balanceAccountRepository;

    @Autowired
    private CartItemRepository cartItemRepository;

    @Autowired
    private OrderRepository orderRepository;

    @Autowired
    private BalanceTransactionRepository balanceTransactionRepository;

    @Autowired
    private AfterSaleRequestRepository afterSaleRequestRepository;

    @Autowired
    private RefundRequestRepository refundRequestRepository;

    @Autowired
    private ApprovalRecordRepository approvalRecordRepository;

    @Autowired
    private DataInitializer dataInitializer;

    @TestConfiguration
    static class FixedTimeConfig {

        @Bean
        @Primary
        Clock fixedClock() {
            return Clock.fixed(Instant.parse("2026-06-10T10:00:00Z"), ZoneId.systemDefault());
        }
    }

    @Test
    void shouldForwardShopPoliciesRouteToSpa() throws Exception {
        mockMvc.perform(get("/policies"))
            .andExpect(status().isOk())
            .andExpect(forwardedUrl("/index.html"));
    }

    @Test
    void shouldReturnOrderDetails() throws Exception {
        mockMvc.perform(get("/api/orders/SO20260420103000001-a1000001")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.data.orderNo").value("SO20260420103000001-a1000001"))
            .andExpect(jsonPath("$.data.items[0].productName").exists());
    }

    @Test
    void shouldReturnDeliveredOrderFacts() throws Exception {
        mockMvc.perform(get("/api/orders/SO20260418092000003-a1000003")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.data.status").value("DELIVERED"))
            .andExpect(jsonPath("$.data.userId").value("U1001"))
            .andExpect(jsonPath("$.data.deliveredAt").exists());
    }

    @Test
    void shouldFilterFaqByCategory() throws Exception {
        mockMvc.perform(get("/api/faq").param("keyword", "invoice"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.data[0].category").value("invoice"));
    }

    @Test
    void shouldFilterProducts() throws Exception {
        mockMvc.perform(get("/api/products").param("keyword", "耳机"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data[0].name").value("降噪蓝牙耳机"));
    }

    @Test
    void shouldReturnProductBusinessFacts() throws Exception {
        mockMvc.perform(get("/api/products").param("keyword", "定制"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data[0].returnable").value(false))
            .andExpect(jsonPath("$.data[0].afterSaleLimit").exists());
    }

    @Test
    void shouldReturnProductPromotionFacts() throws Exception {
        mockMvc.perform(get("/api/products").param("keyword", "耳机"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.data[0].promotion.promotionName").value("消费电子活动会场"))
            .andExpect(jsonPath("$.data[0].promotion.discountSummary").exists())
            .andExpect(jsonPath("$.data[0].promotion.discountSummary").value("耳机、音箱和快充配件进入 618 消费电子会场，活动价和会员条件以结算页为准。"))
            .andExpect(jsonPath("$.data[0].promotion.promotionPrice").value(529.00))
            .andExpect(jsonPath("$.data[0].promotion.requiredMemberLevel").value("gold"))
            .andExpect(jsonPath("$.data[0].promotion.conditionSummary").value("金卡会员专享"))
            .andExpect(jsonPath("$.data[0].promotion.endAt").value("2027-12-31T23:59:00"));

        mockMvc.perform(get("/api/products/1"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.promotion.promotionType").value("member_discount"));
    }

    @Test
    void shouldReadAndSaveUserPreferences() throws Exception {
        mockMvc.perform(get("/api/users/U1001/preferences")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.preferredDelivery").value("顺丰速运"));

        mockMvc.perform(post("/api/users/U1001/preferences")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"preferredCategories\":\"耳机\",\"preferredDelivery\":\"京东物流\",\"budgetMin\":300,\"budgetMax\":900,\"invoiceRequired\":true}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.preferredDelivery").value("京东物流"));
    }

    @Test
    void shouldReturnUserCouponsByProductCategory() throws Exception {
        mockMvc.perform(get("/api/users/U1001/coupons")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001")
                .param("productCategory", "耳机"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.data[0].couponCode").value("CP-U1001-AUD-70"))
            .andExpect(jsonPath("$.data[0].discountAmount").value(70.00));

        mockMvc.perform(get("/api/users/U1002/coupons")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1002")
                .param("productCategory", "耳机"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data").isEmpty());
    }

    @Test
    void shouldCreateDemoUserWithPreferences() throws Exception {
        mockMvc.perform(post("/api/users/demo")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"userId\":\"U2001\",\"nickname\":\"赵六\",\"memberLevel\":\"normal\",\"riskLevel\":\"low\",\"preferredCategories\":\"键盘\",\"preferredDelivery\":\"顺丰速运\",\"budgetMin\":100,\"budgetMax\":600,\"invoiceRequired\":true}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.profile.userId").value("U2001"))
            .andExpect(jsonPath("$.data.preferences.preferredCategories").value("键盘"));

        mockMvc.perform(get("/api/users/U2001/preferences")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U2001"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.preferredDelivery").value("顺丰速运"));
    }

    @Test
    void shouldQueryAfterSaleRequestByOrderNo() throws Exception {
        mockMvc.perform(get("/api/after-sale/requests")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001")
                .param("orderNo", "SO20260417154000006-a1000006"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data[0].requestId").value("AS-1001"))
            .andExpect(jsonPath("$.data[0].requestType").value("exchange"));
    }

    @Test
    void shouldCreateRefundRequest() throws Exception {
        mockMvc.perform(post("/api/refund/requests")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1002")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"SO20260422081500002-a1000002\",\"userId\":\"U1002\",\"amount\":299.00,\"reason\":\"未发货退款\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("pending_approval"))
            .andExpect(jsonPath("$.data.requestId").exists());
    }

    @Test
    void shouldApproveAndRejectApprovals() throws Exception {
        MockHttpSession adminSession = loginSession("admin", "admin123456");
        mockMvc.perform(post("/api/approvals/AP-1001/approve")
                .session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"operator\":\"伪造审批人\",\"comment\":\"课堂测试通过\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("approved"))
            .andExpect(jsonPath("$.data.operator").value("admin"));

        MvcResult created = mockMvc.perform(post("/api/approvals")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"businessType\":\"refund\",\"businessId\":\"RF-TEST-REJECT\","
                    + "\"riskLevel\":\"medium\",\"amount\":10,\"reason\":\"课堂拒绝测试\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("pending"))
            .andReturn();
        String approvalId = JsonPath.read(created.getResponse().getContentAsString(), "$.data.approvalId");

        mockMvc.perform(post("/api/approvals/" + approvalId + "/reject")
                .session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"operator\":\"伪造审批人\",\"comment\":\"课堂测试拒绝\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("rejected"))
            .andExpect(jsonPath("$.data.operator").value("admin"));
    }

    @Test
    void shouldReturnStructuredErrorForMissingOrder() throws Exception {
        mockMvc.perform(get("/api/orders/20269999")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001"))
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.success").value(false))
            .andExpect(jsonPath("$.code").value("NOT_FOUND"));
    }

    @Test
    void shouldLoginUserAndReadCurrentIdentityFromSessionCookie() throws Exception {
        MvcResult login = mockMvc.perform(post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"username\":\"zhangsan\",\"password\":\"123456\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.data.username").value("zhangsan"))
            .andExpect(jsonPath("$.data.role").value("USER"))
            .andExpect(jsonPath("$.data.userId").value("U1001"))
            .andExpect(jsonPath("$.data.mobile").value("13800001001"))
            .andExpect(jsonPath("$.data.redirectPath").value("/"))
            .andReturn();

        MockHttpSession session = (MockHttpSession) login.getRequest().getSession(false);
        mockMvc.perform(get("/api/auth/me").session(session))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.username").value("zhangsan"))
            .andExpect(jsonPath("$.data.role").value("USER"));
    }

    @Test
    void shouldLoginAdminAndInvalidateSessionAfterLogout() throws Exception {
        MvcResult login = mockMvc.perform(post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"username\":\"admin\",\"password\":\"admin123456\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true))
            .andExpect(jsonPath("$.data.username").value("admin"))
            .andExpect(jsonPath("$.data.role").value("ADMIN"))
            .andExpect(jsonPath("$.data.redirectPath").value("/admin"))
            .andReturn();

        MockHttpSession session = (MockHttpSession) login.getRequest().getSession(false);
        mockMvc.perform(get("/api/auth/me").session(session))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.username").value("admin"));

        mockMvc.perform(post("/api/auth/logout").session(session))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.success").value(true));

        mockMvc.perform(get("/api/auth/me").session(session))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
    }

    @Test
    void shouldRejectBadLoginAndAnonymousProtectedAccess() throws Exception {
        mockMvc.perform(post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"username\":\"zhangsan\",\"password\":\"bad-password\"}"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.success").value(false))
            .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));

        mockMvc.perform(get("/api/shop/profile"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
    }

    @Test
    void shouldSeparateUserAndAdminRoles() throws Exception {
        mockMvc.perform(get("/api/admin/me"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));

        MockHttpSession userSession = loginSession("zhangsan", "123456");
        mockMvc.perform(get("/api/shop/profile").session(userSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.userId").value("U1001"));

        mockMvc.perform(get("/api/admin/me").session(userSession))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        MockHttpSession adminSession = loginSession("admin", "admin123456");
        mockMvc.perform(get("/api/admin/me").session(adminSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.username").value("admin"))
            .andExpect(jsonPath("$.data.role").value("ADMIN"))
            .andExpect(jsonPath("$.data.redirectPath").value("/admin"));

        mockMvc.perform(get("/api/shop/profile").session(adminSession))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void shouldExposeShopProductsOnlyToUsers() throws Exception {
        mockMvc.perform(get("/api/shop/products"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));

        MockHttpSession adminSession = loginSession("admin", "admin123456");
        mockMvc.perform(get("/api/shop/products").session(adminSession))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        MockHttpSession userSession = loginSession("zhangsan", "123456");
        mockMvc.perform(get("/api/shop/products").session(userSession).param("keyword", "耳机"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data[0].productId").exists())
            .andExpect(jsonPath("$.data[0].purchaseAvailable").value(true));

        MvcResult promotedProductsResult = mockMvc.perform(get("/api/shop/products").session(userSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data[0].promotion.endAt").value("2027-12-31T23:59:00"))
            .andReturn();
        List<String> promotionNames = JsonPath.read(promotedProductsResult.getResponse().getContentAsString(),
            "$.data[?(@.promotion != null)].promotion.promotionName");
        assertTrue(promotionNames.stream().distinct().count() >= 5);

        Long inactiveProductId = productRepository.findByCode("SKU-CAM-601")
            .orElseThrow().getId();
        mockMvc.perform(get("/api/shop/products/" + inactiveProductId).session(userSession))
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.code").value("PRODUCT_NOT_ON_SALE"));
    }

    @Test
    void shouldPatchCartQuantityWithoutClearingSelection() throws Exception {
        MockHttpSession session = loginSession("zhangsan", "123456");
        Product charger = productRepository.findByCode("SKU-PWR-202").orElseThrow();

        mockMvc.perform(post("/api/shop/cart/items").session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"productId\":" + charger.getId() + ",\"quantity\":1,\"selected\":true}"))
            .andExpect(status().isOk());

        Long itemId = cartItemRepository.findByUserIdAndProductId("U1001", charger.getId()).orElseThrow().getId();
        mockMvc.perform(patch("/api/shop/cart/items/" + itemId).session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"quantity\":2}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.items[?(@.itemId==" + itemId + ")].quantity").value(2))
            .andExpect(jsonPath("$.data.items[?(@.itemId==" + itemId + ")].selected").value(true));

        mockMvc.perform(patch("/api/shop/cart/items/" + itemId).session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"selected\":false}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.items[?(@.itemId==" + itemId + ")].quantity").value(2))
            .andExpect(jsonPath("$.data.items[?(@.itemId==" + itemId + ")].selected").value(false));
    }

    @Test
    void shouldManageCartCreateOrderPayAndRejectRepeatedPayment() throws Exception {
        MockHttpSession session = loginSession("zhangsan", "123456");
        Product charger = productRepository.findByCode("SKU-PWR-202").orElseThrow();
        int stockBefore = charger.getStock();
        BigDecimal balanceBefore = balanceAccountRepository.findByUserId("U1001").orElseThrow().getAvailableBalance();

        mockMvc.perform(post("/api/shop/cart/items").session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"productId\":" + charger.getId() + ",\"quantity\":1,\"selected\":true}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.items[?(@.productId==" + charger.getId() + ")].settlementAvailable").value(true));

        Long itemId = cartItemRepository.findByUserIdAndProductId("U1001", charger.getId()).orElseThrow().getId();
        mockMvc.perform(patch("/api/shop/cart/items/" + itemId).session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"quantity\":1,\"selected\":true}"))
            .andExpect(status().isOk());

        MvcResult createOrder = mockMvc.perform(post("/api/shop/orders").session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"source\":\"CART\",\"cartItemIds\":[" + itemId + "],\"remark\":\"阶段二测试订单\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.orderStatus").value("PENDING_PAYMENT"))
            .andExpect(jsonPath("$.data.paymentStatus").value("UNPAID"))
            .andReturn();
        String orderNo = JsonPath.read(createOrder.getResponse().getContentAsString(), "$.data.orderNo");

        assertEquals(stockBefore - 1, productRepository.findById(charger.getId()).orElseThrow().getStock());
        assertTrue(cartItemRepository.findByIdAndUserId(itemId, "U1001").isEmpty());

        mockMvc.perform(post("/api/shop/orders/" + orderNo + "/pay").session(session))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.orderStatus").value("PAID_PENDING_SHIPMENT"))
            .andExpect(jsonPath("$.data.paymentStatus").value("PAID"))
            .andExpect(jsonPath("$.data.transactionNo").exists());

        BigDecimal balanceAfter = balanceAccountRepository.findByUserId("U1001").orElseThrow().getAvailableBalance();
        assertEquals(0, balanceBefore.subtract(charger.getPrice()).compareTo(balanceAfter));
        assertEquals("PAID", orderRepository.findByOrderNoAndUserId(orderNo, "U1001").orElseThrow().getPaymentStatus());
        assertTrue(balanceTransactionRepository.findByUserIdAndTypeOrderByCreatedAtDesc("U1001", "PAYMENT").stream()
            .anyMatch(transaction -> orderNo.equals(transaction.getOrderNo())));

        mockMvc.perform(post("/api/shop/orders/" + orderNo + "/pay").session(session))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("ORDER_ALREADY_PAID"));

        mockMvc.perform(delete("/api/shop/cart/items/" + itemId).session(session))
            .andExpect(status().isOk());
    }

    @Test
    void shouldSettleActivePromotionPriceAcrossCartAndOrder() throws Exception {
        MockHttpSession session = loginSession("zhangsan", "123456");
        Product earbuds = productRepository.findByCode("SKU-AUD-101").orElseThrow();

        mockMvc.perform(post("/api/shop/cart/items").session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"productId\":" + earbuds.getId() + ",\"quantity\":1,\"selected\":true}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.items[?(@.productId==" + earbuds.getId() + ")].originalUnitPrice").value(599.00))
            .andExpect(jsonPath("$.data.items[?(@.productId==" + earbuds.getId() + ")].unitPrice").value(529.00))
            .andExpect(jsonPath("$.data.items[?(@.productId==" + earbuds.getId() + ")].promotionApplied").value(true));

        Long itemId = cartItemRepository.findByUserIdAndProductId("U1001", earbuds.getId()).orElseThrow().getId();
        mockMvc.perform(patch("/api/shop/cart/items/" + itemId).session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"quantity\":1,\"selected\":true}"))
            .andExpect(status().isOk());

        MvcResult createOrder = mockMvc.perform(post("/api/shop/orders").session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"source\":\"CART\",\"cartItemIds\":[" + itemId + "]}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.totalAmount").value(529.00))
            .andExpect(jsonPath("$.data.items[0].unitPrice").value(529.00))
            .andReturn();
        String orderNo = JsonPath.read(createOrder.getResponse().getContentAsString(), "$.data.orderNo");

        assertEquals(0, new BigDecimal("529.00")
            .compareTo(orderRepository.findByOrderNoAndUserId(orderNo, "U1001").orElseThrow().getTotalAmount()));
    }

    @Test
    void shouldShowPromotionButKeepOriginalPriceWhenMemberLevelNotEligible() throws Exception {
        MockHttpSession session = loginSession("lisi", "123456");
        Product earbuds = productRepository.findByCode("SKU-AUD-101").orElseThrow();

        mockMvc.perform(post("/api/shop/cart/items").session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"productId\":" + earbuds.getId() + ",\"quantity\":1,\"selected\":true}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.items[?(@.productId==" + earbuds.getId() + ")].originalUnitPrice").value(599.00))
            .andExpect(jsonPath("$.data.items[?(@.productId==" + earbuds.getId() + ")].unitPrice").value(599.00))
            .andExpect(jsonPath("$.data.items[?(@.productId==" + earbuds.getId() + ")].promotionPrice").value(529.00))
            .andExpect(jsonPath("$.data.items[?(@.productId==" + earbuds.getId() + ")].promotionApplied").value(false))
            .andExpect(jsonPath("$.data.items[?(@.productId==" + earbuds.getId() + ")].promotionCondition").exists());
    }

    @Test
    void shouldRejectInsufficientBalanceAndCrossUserOrderAccess() throws Exception {
        MockHttpSession wangwuSession = loginSession("wangwu", "123456");
        Product keyboard = productRepository.findByCode("SKU-CUS-501").orElseThrow();
        BalanceAccount account = balanceAccountRepository.findByUserId("U1003").orElseThrow();
        account.updateBalance(new BigDecimal("500.00"), LocalDateTime.now());
        balanceAccountRepository.save(account);
        BigDecimal balanceBefore = account.getAvailableBalance();

        MvcResult createOrder = mockMvc.perform(post("/api/shop/orders").session(wangwuSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"source\":\"DIRECT_BUY\",\"productId\":" + keyboard.getId() + ",\"quantity\":1}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.totalAmount").value(899.00))
            .andReturn();
        String orderNo = JsonPath.read(createOrder.getResponse().getContentAsString(), "$.data.orderNo");

        mockMvc.perform(post("/api/shop/orders/" + orderNo + "/pay").session(wangwuSession))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("BALANCE_NOT_ENOUGH"));
        assertEquals(0, balanceBefore.compareTo(balanceAccountRepository.findByUserId("U1003").orElseThrow().getAvailableBalance()));
        assertEquals("UNPAID", orderRepository.findByOrderNoAndUserId(orderNo, "U1003").orElseThrow().getPaymentStatus());

        MockHttpSession zhangsanSession = loginSession("zhangsan", "123456");
        mockMvc.perform(get("/api/shop/orders/" + orderNo).session(zhangsanSession))
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.code").value("ORDER_NOT_FOUND"));

        mockMvc.perform(post("/api/shop/orders/" + orderNo + "/pay").session(zhangsanSession))
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.code").value("ORDER_NOT_FOUND"));
    }

    @Test
    void shouldRejectUnavailableProductsWithoutChangingInventory() throws Exception {
        MockHttpSession session = loginSession("zhangsan", "123456");
        Product soldOut = productRepository.findByCode("SKU-AUD-404").orElseThrow();
        Product inactive = productRepository.findByCode("SKU-CAM-601").orElseThrow();
        int soldOutStockBefore = soldOut.getStock();
        int inactiveStockBefore = inactive.getStock();

        mockMvc.perform(post("/api/shop/orders").session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"source\":\"DIRECT_BUY\",\"productId\":" + soldOut.getId() + ",\"quantity\":1}"))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("STOCK_NOT_ENOUGH"));

        mockMvc.perform(post("/api/shop/orders").session(session)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"source\":\"DIRECT_BUY\",\"productId\":" + inactive.getId() + ",\"quantity\":1}"))
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.code").value("PRODUCT_NOT_ON_SALE"));

        assertEquals(soldOutStockBefore, productRepository.findById(soldOut.getId()).orElseThrow().getStock());
        assertEquals(inactiveStockBefore, productRepository.findById(inactive.getId()).orElseThrow().getStock());
    }

    @Test
    void shouldIgnoreForgedUserIdWhenCreatingOrderAndAfterSale() throws Exception {
        MockHttpSession lisiSession = loginSession("lisi", "123456");
        Product charger = productRepository.findByCode("SKU-PWR-202").orElseThrow();

        MvcResult createOrder = mockMvc.perform(post("/api/shop/orders").session(lisiSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"source\":\"DIRECT_BUY\",\"productId\":" + charger.getId()
                    + ",\"quantity\":1,\"userId\":\"U1001\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.orderStatus").value("PENDING_PAYMENT"))
            .andReturn();
        String orderNo = JsonPath.read(createOrder.getResponse().getContentAsString(), "$.data.orderNo");
        assertEquals("U1002", orderRepository.findByOrderNo(orderNo).orElseThrow().getUserId());

        mockMvc.perform(post("/api/shop/orders/" + orderNo + "/pay").session(lisiSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.paymentStatus").value("PAID"));

        MvcResult afterSale = mockMvc.perform(post("/api/shop/after-sales").session(lisiSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"" + orderNo
                    + "\",\"type\":\"REFUND\",\"amount\":10,\"reason\":\"伪造用户 ID 校验\",\"userId\":\"U1001\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("PENDING_REVIEW"))
            .andReturn();
        String requestNo = JsonPath.read(afterSale.getResponse().getContentAsString(), "$.data.requestNo");
        assertEquals("U1002", afterSaleRequestRepository.findByRequestId(requestNo).orElseThrow().getUserId());
    }

    @Test
    void shouldCreateAfterSaleOnlyForOwnOrderAndRejectDuplicatePendingRequest() throws Exception {
        MockHttpSession lisiSession = loginSession("lisi", "123456");
        mockMvc.perform(post("/api/shop/after-sales").session(lisiSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"SO20260420103000001-a1000001\",\"type\":\"REFUND\",\"amount\":100,\"reason\":\"归属校验测试\"}"))
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.code").value("ORDER_NOT_FOUND"));

        MockHttpSession zhangsanSession = loginSession("zhangsan", "123456");
        mockMvc.perform(post("/api/shop/after-sales").session(zhangsanSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"SO20260420103000001-a1000001\",\"type\":\"REFUND\",\"amount\":100,\"reason\":\"申请退款\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("PENDING_REVIEW"))
            .andExpect(jsonPath("$.data.type").value("REFUND"));

        mockMvc.perform(post("/api/shop/after-sales").session(zhangsanSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"SO20260420103000001-a1000001\",\"type\":\"REFUND\",\"amount\":100,\"reason\":\"重复申请\"}"))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("AFTER_SALE_DUPLICATED"));
    }

    @Test
    void shouldManageAdminProductsOrdersAndAfterSaleReview() throws Exception {
        MockHttpSession userSession = loginSession("zhangsan", "123456");
        mockMvc.perform(get("/api/admin/products").session(userSession))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        MockHttpSession adminSession = loginSession("admin", "admin123456");
        MvcResult createProduct = mockMvc.perform(post("/api/admin/products").session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "code": "SKU-ADMIN-TEST",
                      "name": "后台测试商品",
                      "category": "测试",
                      "description": "管理后台商品接口测试",
                      "price": 88.00,
                      "stockQuantity": 5,
                      "status": "OFF_SALE",
                      "supportsSevenDayReturn": true,
                      "afterSaleNote": "支持测试售后"
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("OFF_SALE"))
            .andReturn();
        Integer productId = JsonPath.read(createProduct.getResponse().getContentAsString(), "$.data.productId");

        mockMvc.perform(post("/api/admin/products/" + productId + "/publish").session(adminSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("ON_SALE"));
        mockMvc.perform(get("/api/shop/products/" + productId).session(userSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.name").value("后台测试商品"));
        mockMvc.perform(post("/api/admin/products/" + productId + "/unpublish").session(adminSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("OFF_SALE"));
        mockMvc.perform(get("/api/shop/products/" + productId).session(userSession))
            .andExpect(status().isNotFound())
            .andExpect(jsonPath("$.code").value("PRODUCT_NOT_ON_SALE"));
        mockMvc.perform(patch("/api/admin/products/" + productId).session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "name": "后台测试商品",
                      "category": "测试",
                      "description": "管理后台商品接口测试",
                      "price": 88.00,
                      "stockQuantity": 5,
                      "status": "ON_SALE",
                      "supportsSevenDayReturn": true,
                      "afterSaleNote": "支持测试售后"
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("ON_SALE"));
        mockMvc.perform(get("/api/shop/products/" + productId).session(userSession))
            .andExpect(status().isOk());

        BigDecimal orderAmount = orderRepository.findByOrderNo("SO20260420103000001-a1000001").orElseThrow().getTotalAmount();
        mockMvc.perform(patch("/api/admin/orders/SO20260420103000001-a1000001").session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"totalAmount\":1,\"remark\":\"不允许改金额\"}"))
            .andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.code").value("ORDER_UPDATE_FIELD_NOT_ALLOWED"));
        assertEquals(0, orderAmount.compareTo(orderRepository.findByOrderNo("SO20260420103000001-a1000001").orElseThrow().getTotalAmount()));

        mockMvc.perform(patch("/api/admin/orders/SO20260420103000001-a1000001").session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"fulfillmentStatus\":\"SHIPPED\",\"logisticsNo\":\"SF-ADMIN-TEST\",\"remark\":\"后台白名单字段更新\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.logisticsNo").value("SF-ADMIN-TEST"))
            .andExpect(jsonPath("$.data.remark").value("后台白名单字段更新"));

        MockHttpSession lisiSession = loginSession("lisi", "123456");
        MvcResult afterSaleResult = mockMvc.perform(post("/api/shop/after-sales").session(lisiSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"SO20260422081500002-a1000002\",\"type\":\"REFUND\",\"amount\":50,\"reason\":\"后台审批入账测试\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("PENDING_REVIEW"))
            .andReturn();
        String requestNo = JsonPath.read(afterSaleResult.getResponse().getContentAsString(), "$.data.requestNo");
        BigDecimal balanceBefore = balanceAccountRepository.findByUserId("U1002").orElseThrow().getAvailableBalance();

        mockMvc.perform(post("/api/admin/after-sales/" + requestNo + "/approve").session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"reviewNote\":\"同意退款\",\"approvedAmount\":50}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("APPROVED"))
            .andExpect(jsonPath("$.data.balanceTransactionNo").exists());

        BigDecimal balanceAfter = balanceAccountRepository.findByUserId("U1002").orElseThrow().getAvailableBalance();
        assertEquals(0, balanceBefore.add(new BigDecimal("50")).compareTo(balanceAfter));
        assertTrue(balanceTransactionRepository.findByAfterSaleNo(requestNo).isPresent());
        assertEquals("REFUND", balanceTransactionRepository.findByAfterSaleNo(requestNo).orElseThrow().getType());
        assertEquals("APPROVED", afterSaleRequestRepository.findByRequestId(requestNo).orElseThrow().getStatus());

        mockMvc.perform(post("/api/admin/after-sales/" + requestNo + "/approve").session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"reviewNote\":\"重复审批\"}"))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.code").value("AFTER_SALE_ALREADY_REVIEWED"));
    }

    @Test
    void shouldManageAdminPromotionsAndRespectEffectivePeriod() throws Exception {
        MockHttpSession adminSession = loginSession("admin", "admin123456");
        MockHttpSession userSession = loginSession("zhangsan", "123456");

        mockMvc.perform(get("/api/admin/promotions/消费电子活动会场").session(adminSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.productCount").value(3))
            .andExpect(jsonPath("$.data.products[?(@.participating==true)].productCode").isArray());

        String suffix = String.valueOf(System.nanoTime());
        MvcResult createProduct = mockMvc.perform(post("/api/admin/products").session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "code": "SKU-PROMO-%s",
                      "name": "后台活动测试商品",
                      "category": "测试",
                      "description": "管理后台活动接口测试",
                      "price": 88.00,
                      "stockQuantity": 8,
                      "status": "ON_SALE",
                      "supportsSevenDayReturn": true
                    }
                    """.formatted(suffix)))
            .andExpect(status().isOk())
            .andReturn();
        Integer productId = JsonPath.read(createProduct.getResponse().getContentAsString(), "$.data.productId");
        String promotionName = "后台活动测试-" + suffix;

        mockMvc.perform(post("/api/admin/promotions").session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "promotionName": "%s",
                      "promotionType": "instant_discount",
                      "discountSummary": "后台可维护活动说明、有效期和参与商品。",
                      "conditionSummary": "所有会员直享",
                      "startAt": "2026-06-01T00:00:00",
                      "endAt": "2026-06-20T23:59:00",
                      "active": true,
                      "products": [{"productId": %d, "promotionPrice": 66.00}]
                    }
                    """.formatted(promotionName, productId)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.productCount").value(1))
            .andExpect(jsonPath("$.data.products[?(@.productId==" + productId + ")].participating").value(true));

        mockMvc.perform(get("/api/admin/promotions/" + promotionName).session(adminSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.discountSummary").value("后台可维护活动说明、有效期和参与商品。"));
        mockMvc.perform(get("/api/shop/products/" + productId).session(userSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.promotion.promotionName").value(promotionName))
            .andExpect(jsonPath("$.data.promotion.promotionPrice").value(66.00));

        mockMvc.perform(patch("/api/admin/promotions/" + promotionName).session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "promotionName": "%s",
                      "promotionType": "instant_discount",
                      "discountSummary": "活动已过期，不应继续在商城生效。",
                      "conditionSummary": "所有会员直享",
                      "startAt": "2026-05-01T00:00:00",
                      "endAt": "2026-05-02T00:00:00",
                      "active": true,
                      "products": [{"productId": %d, "promotionPrice": 66.00}]
                    }
                    """.formatted(promotionName, productId)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.endAt").value("2026-05-02T00:00:00"));
        mockMvc.perform(get("/api/shop/products/" + productId).session(userSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.promotion").doesNotExist());
    }

    @Test
    void shouldCreditCompensationAndKeepBalanceUnchangedForRejectOrNeedMoreInfo() throws Exception {
        MockHttpSession adminSession = loginSession("admin", "admin123456");
        String compensationNo = "AS-COMP-" + System.nanoTime();
        afterSaleRequestRepository.save(new AfterSaleRequest(compensationNo, "SO20260423100000007-a1000007", "U1003", "compensation",
            "后台补偿审批测试", "PENDING_REVIEW", null, LocalDateTime.now(), LocalDateTime.now(), "等待管理员审批"));
        BalanceAccount beforeCompensation = balanceAccountRepository.findByUserId("U1003").orElseThrow();

        mockMvc.perform(post("/api/admin/after-sales/" + compensationNo + "/approve").session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"reviewNote\":\"同意补偿\",\"approvedAmount\":5.00}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("APPROVED"))
            .andExpect(jsonPath("$.data.balanceTransactionNo").value("BT-AS-" + compensationNo));
        assertEquals(0, beforeCompensation.getAvailableBalance().add(new BigDecimal("5.00"))
            .compareTo(balanceAccountRepository.findByUserId("U1003").orElseThrow().getAvailableBalance()));
        assertEquals("COMPENSATION", balanceTransactionRepository.findByAfterSaleNo(compensationNo).orElseThrow().getType());

        BigDecimal balanceBefore = balanceAccountRepository.findByUserId("U1001").orElseThrow().getAvailableBalance();
        long transactionCountBefore = balanceTransactionRepository.count();
        String rejectNo = "AS-REJ-" + System.nanoTime();
        afterSaleRequestRepository.save(new AfterSaleRequest(rejectNo, "SO20260418092000003-a1000003", "U1001", "refund",
            "后台拒绝测试", "PENDING_REVIEW", null, LocalDateTime.now(), LocalDateTime.now(), "等待管理员审批"));
        mockMvc.perform(post("/api/admin/after-sales/" + rejectNo + "/reject").session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"reviewNote\":\"材料不符合退款条件\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("REJECTED"));

        String infoNo = "AS-INFO-" + System.nanoTime();
        afterSaleRequestRepository.save(new AfterSaleRequest(infoNo, "SO20260417154000006-a1000006", "U1001", "refund",
            "后台补材料测试", "PENDING_REVIEW", null, LocalDateTime.now(), LocalDateTime.now(), "等待管理员审批"));
        mockMvc.perform(post("/api/admin/after-sales/" + infoNo + "/need-more-info").session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"reviewNote\":\"请补充商品照片\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.status").value("NEED_MORE_INFO"));

        assertEquals(0, balanceBefore.compareTo(balanceAccountRepository.findByUserId("U1001").orElseThrow().getAvailableBalance()));
        assertEquals(transactionCountBefore, balanceTransactionRepository.count());
    }

    @Test
    void shouldSeedPhaseOneProductionDataWithoutPlaintextPasswords() throws Exception {
        dataInitializer.run();

        appAccountRepository.findByUsername("zhangsan")
            .ifPresentOrElse(account -> {
                assertFalse(account.getPasswordHash().equals("123456"));
                assertTrue(account.getPasswordHash().startsWith("$2"));
            }, () -> {
                throw new AssertionError("zhangsan account should be initialized");
            });
        assertEquals(4, appAccountRepository.count());
        assertTrue(productRepository.count() >= 6);
        assertEquals(3, balanceAccountRepository.count());
        assertTrue(cartItemRepository.count() >= 2);
        assertTrue(approvalRecordRepository.count() >= 4);
    }

    @Test
    void shouldKeepStoryOrderItemsIdempotentWhenSeedRunsAgain() throws Exception {
        dataInitializer.run();
        dataInitializer.run();

        MockHttpSession session = loginSession("zhangsan", "123456");
        mockMvc.perform(get("/api/shop/orders/SO20260712090000010-a1000010").session(session))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.orderStatus").value("DELIVERED"))
            .andExpect(jsonPath("$.data.paymentStatus").value("PAID"))
            .andExpect(jsonPath("$.data.items.length()").value(1))
            .andExpect(jsonPath("$.data.items[0].productName").value("降噪蓝牙耳机"))
            .andExpect(jsonPath("$.data.items[0].quantity").value(1));
    }

    @Test
    void shouldKeepInitializedAfterSaleFlagsConsistentWithRequests() {
        List<String> orderNos = List.of(
            "SO20260422081500002-a1000002",
            "SO20260418092000003-a1000003",
            "SO20260412120000005-a1000005",
            "SO20260417154000006-a1000006",
            "SO20260423100000007-a1000007",
            "SO20260602103000009-a1000009"
        );

        orderNos.forEach(orderNo ->
            assertTrue(orderRepository.findByOrderNo(orderNo).orElseThrow().getHasAfterSaleRequest())
        );
        assertTrue(afterSaleRequestRepository.findByRequestId("AS-STORY-REFUND-0009").isPresent());
    }

    @Test
    void shouldMarkOrderAfterGenericRefundAndAfterSaleRequestCreation() throws Exception {
        OrderEntity refundOrder = orderRepository.save(new OrderEntity(
            "TEST-RF-FLAG-001", "张三", "PENDING_SHIPMENT", "PAID",
            new BigDecimal("199.00"), LocalDateTime.now(), "U1001", null, null, false, true));
        OrderEntity afterSaleOrder = orderRepository.save(new OrderEntity(
            "TEST-AS-FLAG-001", "张三", "DELIVERED", "PAID",
            new BigDecimal("599.00"), LocalDateTime.now(), "U1001",
            LocalDateTime.now().minusDays(2), LocalDateTime.now().minusDays(1), false, false));

        mockMvc.perform(post("/api/refund/requests")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"" + refundOrder.getOrderNo()
                    + "\",\"userId\":\"U1001\",\"amount\":199,\"reason\":\"退款标记一致性测试\"}"))
            .andExpect(status().isOk());
        mockMvc.perform(post("/api/after-sale/requests")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"" + afterSaleOrder.getOrderNo()
                    + "\",\"userId\":\"U1001\",\"requestType\":\"return\",\"reason\":\"售后标记一致性测试\"}"))
            .andExpect(status().isOk());

        assertTrue(orderRepository.findByOrderNo(refundOrder.getOrderNo()).orElseThrow().getHasAfterSaleRequest());
        assertTrue(orderRepository.findByOrderNo(afterSaleOrder.getOrderNo()).orElseThrow().getHasAfterSaleRequest());
    }

    @Test
    void shouldRejectForgedBodyUserWhenDelegatedAgentUserDoesNotOwnOrder() throws Exception {
        OrderEntity refundOrder = orderRepository.save(new OrderEntity(
            "TEST-RF-OWNER-001", "张三", "PENDING_SHIPMENT", "PAID",
            new BigDecimal("199.00"), LocalDateTime.now(), "U1001", null, null, false, true));
        OrderEntity afterSaleOrder = orderRepository.save(new OrderEntity(
            "TEST-AS-OWNER-001", "张三", "DELIVERED", "PAID",
            new BigDecimal("599.00"), LocalDateTime.now(), "U1001",
            LocalDateTime.now().minusDays(2), LocalDateTime.now().minusDays(1), false, false));
        long refundCount = refundRequestRepository.count();
        long afterSaleCount = afterSaleRequestRepository.count();

        mockMvc.perform(post("/api/refund/requests")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1002")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"" + refundOrder.getOrderNo()
                    + "\",\"userId\":\"U1001\",\"amount\":199,\"reason\":\"跨用户退款测试\"}"))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("ORDER_ACCESS_DENIED"))
            .andExpect(jsonPath("$.message").value("只能访问或处理当前用户自己的订单"));
        mockMvc.perform(post("/api/after-sale/requests")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1002")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"" + afterSaleOrder.getOrderNo()
                    + "\",\"userId\":\"U1001\",\"requestType\":\"return\",\"reason\":\"跨用户售后测试\"}"))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("ORDER_ACCESS_DENIED"))
            .andExpect(jsonPath("$.message").value("只能访问或处理当前用户自己的订单"));

        assertFalse(orderRepository.findByOrderNo(refundOrder.getOrderNo()).orElseThrow().getHasAfterSaleRequest());
        assertFalse(orderRepository.findByOrderNo(afterSaleOrder.getOrderNo()).orElseThrow().getHasAfterSaleRequest());
        assertEquals(refundCount, refundRequestRepository.count());
        assertEquals(afterSaleCount, afterSaleRequestRepository.count());
    }

    @Test
    void shouldRejectAnonymousGenericRefundAndAfterSaleWrites() throws Exception {
        mockMvc.perform(post("/api/refund/requests")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"SO20260420103000001-a1000001\",\"userId\":\"U1001\","
                    + "\"amount\":799,\"reason\":\"匿名伪造退款\"}"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
        mockMvc.perform(post("/api/after-sale/requests")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"SO20260420103000001-a1000001\",\"userId\":\"U1001\","
                    + "\"requestType\":\"return\",\"reason\":\"匿名伪造售后\"}"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));
    }

    @Test
    void shouldRejectAnonymousAndCrossUserOrderReads() throws Exception {
        mockMvc.perform(get("/api/orders/SO20260420103000001-a1000001"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));

        mockMvc.perform(get("/api/orders/SO20260420103000001-a1000001")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1002"))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("ORDER_ACCESS_DENIED"))
            .andExpect(jsonPath("$.message").value("只能访问或处理当前用户自己的订单"));
    }

    @Test
    void shouldRejectUntrustedApprovalOperationsAndRepeatedDecision() throws Exception {
        mockMvc.perform(post("/api/approvals")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"businessType\":\"refund\",\"businessId\":\"RF-ANON\","
                    + "\"riskLevel\":\"medium\",\"amount\":10,\"reason\":\"匿名提交\"}"))
            .andExpect(status().isUnauthorized());
        mockMvc.perform(post("/api/approvals/AP-1001/approve")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"operator\":\"伪造审批人\",\"comment\":\"匿名批准\"}"))
            .andExpect(status().isUnauthorized());

        MvcResult created = mockMvc.perform(post("/api/approvals")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"businessType\":\"refund\",\"businessId\":\"RF-REPEAT\","
                    + "\"riskLevel\":\"medium\",\"amount\":10,\"reason\":\"重复审批测试\"}"))
            .andExpect(status().isOk())
            .andReturn();
        String approvalId = JsonPath.read(created.getResponse().getContentAsString(), "$.data.approvalId");
        MockHttpSession adminSession = loginSession("admin", "admin123456");
        mockMvc.perform(post("/api/approvals/" + approvalId + "/approve")
                .session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"operator\":\"伪造审批人\",\"comment\":\"第一次批准\"}"))
            .andExpect(status().isOk());
        mockMvc.perform(post("/api/approvals/" + approvalId + "/reject")
                .session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"operator\":\"伪造审批人\",\"comment\":\"重复拒绝\"}"))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.code").value("APPROVAL_ALREADY_DECIDED"));
    }

    @Test
    void shouldRejectAnonymousAndCrossUserSensitiveReads() throws Exception {
        mockMvc.perform(get("/api/users/U1001"))
            .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/api/refund/requests/RF-1001"))
            .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/api/after-sale/requests/AS-1001"))
            .andExpect(status().isUnauthorized());

        mockMvc.perform(get("/api/users/U1001")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1002"))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("USER_ACCESS_DENIED"));
        mockMvc.perform(get("/api/refund/requests/RF-1001")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001"))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("ORDER_ACCESS_DENIED"))
            .andExpect(jsonPath("$.message").value("只能访问或处理当前用户自己的订单"));
        mockMvc.perform(get("/api/after-sale/requests")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1002")
                .param("orderNo", "SO20260417154000006-a1000006"))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("ORDER_ACCESS_DENIED"))
            .andExpect(jsonPath("$.message").value("只能访问或处理当前用户自己的订单"));
    }

    @Test
    void shouldAllowSensitiveReadsForAuthenticatedOwnerAndAgentDelegation() throws Exception {
        MockHttpSession zhangsanSession = loginSession("zhangsan", "123456");

        mockMvc.perform(get("/api/users/U1001/preferences").session(zhangsanSession))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.userId").value("U1001"));
        mockMvc.perform(get("/api/refund/requests/RF-1001")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1002"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.userId").value("U1002"));
        mockMvc.perform(get("/api/after-sale/requests/AS-1001")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.userId").value("U1001"));
    }

    @Test
    void shouldDeriveGenericWriteUserFromAuthenticatedIdentityInsteadOfBody() throws Exception {
        OrderEntity userOrder = orderRepository.save(new OrderEntity(
            "TEST-RF-SESSION-001", "张三", "PENDING_SHIPMENT", "PAID",
            new BigDecimal("199.00"), LocalDateTime.now(), "U1001", null, null, false, true));
        OrderEntity agentOrder = orderRepository.save(new OrderEntity(
            "TEST-AS-AGENT-001", "张三", "DELIVERED", "PAID",
            new BigDecimal("599.00"), LocalDateTime.now(), "U1001",
            LocalDateTime.now().minusDays(2), LocalDateTime.now().minusDays(1), false, false));

        MockHttpSession zhangsanSession = loginSession("zhangsan", "123456");
        mockMvc.perform(post("/api/refund/requests")
                .session(zhangsanSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"" + userOrder.getOrderNo()
                    + "\",\"userId\":\"U1002\",\"amount\":199,\"reason\":\"登录主体身份测试\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.userId").value("U1001"));

        mockMvc.perform(post("/api/after-sale/requests")
                .header("X-Agent-Service-Token", AGENT_SERVICE_TOKEN)
                .header("X-Agent-User-Id", "U1001")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"orderNo\":\"" + agentOrder.getOrderNo()
                    + "\",\"userId\":\"U1002\",\"requestType\":\"return\",\"reason\":\"服务身份测试\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.userId").value("U1001"));
    }

    private MockHttpSession loginSession(String username, String password) throws Exception {
        MvcResult result = mockMvc.perform(post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"username\":\"" + username + "\",\"password\":\"" + password + "\"}"))
            .andExpect(status().isOk())
            .andReturn();
        return (MockHttpSession) result.getRequest().getSession(false);
    }
}
