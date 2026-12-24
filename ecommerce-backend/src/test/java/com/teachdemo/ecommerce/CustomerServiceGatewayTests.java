package com.teachdemo.ecommerce;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.teachdemo.ecommerce.dto.AgentChatRequest;
import com.teachdemo.ecommerce.dto.AgentResumeRequest;
import com.teachdemo.ecommerce.repository.AfterSaleRequestRepository;
import com.teachdemo.ecommerce.service.CustomerServiceAgentClient;
import com.teachdemo.ecommerce.service.CustomerServiceGatewayService;
import com.teachdemo.ecommerce.session.CustomerServiceSessionStore;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockHttpSession;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
class CustomerServiceGatewayTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private CustomerServiceSessionStore sessionStore;

    @Autowired
    private AfterSaleRequestRepository afterSaleRequestRepository;

    @MockBean
    private CustomerServiceAgentClient agentClient;

    @BeforeEach
    void setUp() {
        sessionStore.clear();
    }

    @Test
    void shouldRequireUserLoginForCustomerServiceGateway() throws Exception {
        mockMvc.perform(post("/api/customer-service/chat")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"message\":\"查一下订单\"}"))
            .andExpect(status().isUnauthorized())
            .andExpect(jsonPath("$.code").value("UNAUTHORIZED"));

        MockHttpSession adminSession = loginSession("admin", "admin123456");
        mockMvc.perform(post("/api/customer-service/chat")
                .session(adminSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"message\":\"查一下订单\"}"))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("FORBIDDEN"));
    }

    @Test
    void shouldInjectTrustedUserContextAndHideAgentInternalFields() throws Exception {
        when(agentClient.chat(any())).thenReturn(objectMapper.readTree("""
            {
              "session_id": "mall-session-1",
              "answer": "您好，我是小哲电商公司的客服，可以继续帮您处理。",
              "trace": [{"internal": true}],
              "reasoning": "hidden",
              "eval": {"score": 1},
              "prompt": "system",
              "tool_calls": [{"tool_name": "get_order"}],
              "session_state": {"internal_state": {"secret": true}}
            }
            """));

        MockHttpSession userSession = loginSession("zhangsan", "123456");
        mockMvc.perform(post("/api/customer-service/chat")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "message": "帮我看一下订单 SO20260420103000001-a1000001",
                      "sessionId": "mall-session-1",
                      "userId": "U9999",
                      "riskLevel": "high",
                      "memberLevel": "black",
                      "mobile": "13999999999",
                      "pageContext": {
                        "type": "ORDER_DETAIL",
                        "orderNo": "SO20260420103000001-a1000001"
                      }
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.answer").value("您好，我是小哲电商公司的客服，可以继续帮您处理。"))
            .andExpect(jsonPath("$.data.sessionId").value("mall-session-1"))
            .andExpect(jsonPath("$.data.confirmRequired").value(false))
            .andExpect(jsonPath("$.data.trace").doesNotExist())
            .andExpect(jsonPath("$.data.reasoning").doesNotExist())
            .andExpect(jsonPath("$.data.eval").doesNotExist())
            .andExpect(jsonPath("$.data.prompt").doesNotExist())
            .andExpect(jsonPath("$.data.tool_calls").doesNotExist());

        ArgumentCaptor<AgentChatRequest> requestCaptor = ArgumentCaptor.forClass(AgentChatRequest.class);
        verify(agentClient).chat(requestCaptor.capture());
        AgentChatRequest agentRequest = requestCaptor.getValue();
        org.assertj.core.api.Assertions.assertThat(agentRequest.getRuntimeUserId()).isEqualTo("U1001");
        org.assertj.core.api.Assertions.assertThat(agentRequest.getRuntimeMemberLevel()).isEqualTo("gold");
        org.assertj.core.api.Assertions.assertThat(agentRequest.getRuntimeRiskLevel()).isEqualTo("low");
        org.assertj.core.api.Assertions.assertThat(agentRequest.getRuntimeContext())
            .containsEntry("mobile", "13800001001")
            .containsEntry("relatedOrderNo", "SO20260420103000001-a1000001");
        java.util.List<?> currentUserOrders = (java.util.List<?>) agentRequest.getRuntimeContext().get("currentUserOrders");
        org.assertj.core.api.Assertions.assertThat(currentUserOrders).isNotEmpty();
        org.assertj.core.api.Assertions.assertThat(agentRequest.getRuntimeContext())
            .containsEntry("currentUserOrdersTruncated", false);
    }

    @Test
    void shouldNormalizeLegacyMallPageContextTypes() throws Exception {
        when(agentClient.chat(any())).thenReturn(objectMapper.readTree("""
            {
              "session_id": "product-session-1",
              "answer": "这件商品可以继续咨询。",
              "citations": [],
              "tool_calls": [],
              "reasoning_summary": [],
              "session_state": {}
            }
            """));

        MockHttpSession userSession = loginSession("zhangsan", "123456");
        mockMvc.perform(post("/api/customer-service/chat")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "message": "这个好用吗？",
                      "sessionId": "product-session-1",
                      "pageContext": {
                        "type": "PRODUCT",
                        "productId": 2
                      }
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.answer").value("这件商品可以继续咨询。"));

        ArgumentCaptor<AgentChatRequest> requestCaptor = ArgumentCaptor.forClass(AgentChatRequest.class);
        verify(agentClient).chat(requestCaptor.capture());
        AgentChatRequest agentRequest = requestCaptor.getValue();
        org.assertj.core.api.Assertions.assertThat(agentRequest.getUserMessage())
            .contains("当前页面=PRODUCT_DETAIL")
            .contains("关联商品ID=2");
        org.assertj.core.api.Assertions.assertThat(agentRequest.getRuntimeContext())
            .containsEntry("currentPage", "PRODUCT_DETAIL")
            .containsEntry("relatedProductId", 2L);
    }

    @Test
    void shouldAttachNeedMoreInfoAfterSaleHintForRelatedOrderContext() throws Exception {
        when(agentClient.chat(any())).thenReturn(objectMapper.readTree("""
            {
              "session_id": "need-more-info-session",
              "answer": "当前订单有售后申请需要补充材料。",
              "session_state": {}
            }
            """));

        MockHttpSession userSession = loginSession("zhangsan", "123456");
        mockMvc.perform(post("/api/customer-service/chat")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "message": "这个订单售后处理到哪了？",
                      "sessionId": "need-more-info-session",
                      "pageContext": {
                        "type": "ORDER_DETAIL",
                        "orderNo": "SO20260418092000003-a1000003"
                      }
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.answer").value("当前订单有售后申请需要补充材料。"));

        ArgumentCaptor<AgentChatRequest> requestCaptor = ArgumentCaptor.forClass(AgentChatRequest.class);
        verify(agentClient).chat(requestCaptor.capture());
        AgentChatRequest agentRequest = requestCaptor.getValue();
        org.assertj.core.api.Assertions.assertThat(agentRequest.getUserMessage())
            .contains("该订单存在待客户补充材料的售后申请=AS-1003")
            .contains("处理意见=请补充商品外观和包装配件照片。");
        org.assertj.core.api.Assertions.assertThat(agentRequest.getRuntimeContext())
            .containsKey("relatedNeedMoreInfoAfterSales");
    }

    @Test
    void shouldRejectOrderAndAfterSaleObjectsThatDoNotBelongToCurrentUser() throws Exception {
        MockHttpSession userSession = loginSession("zhangsan", "123456");

        mockMvc.perform(post("/api/customer-service/chat")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "message": "帮我取消这笔订单",
                      "pageContext": {
                        "type": "ORDER_DETAIL",
                        "orderNo": "SO20260422081500002-a1000002"
                      }
                    }
                    """))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        mockMvc.perform(post("/api/customer-service/chat")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "message": "看一下售后",
                      "pageContext": {
                        "type": "AFTER_SALE",
                        "afterSaleNo": "AS-1002"
                      }
                    }
                    """))
            .andExpect(status().isForbidden())
            .andExpect(jsonPath("$.code").value("FORBIDDEN"));

        verify(agentClient, never()).chat(any());
    }

    @Test
    void shouldContinueOrdinaryChatWithFreshOwnedSessionAfterMemoryFailure() throws Exception {
        sessionStore.getOrCreate("existing-foreign-session", "U1002");
        when(agentClient.chat(any())).thenReturn(
            objectMapper.readTree("""
                {"answer":"本轮会话记忆不可用。","session_state":{"memory_store":{
                    "new_session_required":true,"next_session_id":"existing-foreign-session"}}}
                """),
            objectMapper.readTree("""
                {"answer":"请提供订单号。"}
                """));
        MockHttpSession login = loginSession("zhangsan", "123456");
        MvcResult reset = mockMvc.perform(post("/api/customer-service/chat").session(login)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {"message":"查另一笔订单","sessionId":"original-chat"}
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.confirmRequired").value(false))
            .andExpect(jsonPath("$.data.session_state").doesNotExist())
            .andReturn();
        String nextId = objectMapper.readTree(reset.getResponse().getContentAsByteArray()).at("/data/sessionId").asText();
        org.assertj.core.api.Assertions.assertThat(nextId).startsWith("cs-")
            .isNotEqualTo("original-chat").isNotEqualTo("existing-foreign-session");
        org.assertj.core.api.Assertions.assertThat(sessionStore.find(nextId).orElseThrow().getUserId()).isEqualTo("U1001");

        mockMvc.perform(post("/api/customer-service/chat").session(login)
                .contentType(MediaType.APPLICATION_JSON)
                .content(objectMapper.createObjectNode().put("message", "刚才那个订单到哪了").put("sessionId", nextId).toString()))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.sessionId").value(nextId));
        ArgumentCaptor<AgentChatRequest> requests = ArgumentCaptor.forClass(AgentChatRequest.class);
        verify(agentClient, org.mockito.Mockito.times(2)).chat(requests.capture());
        org.assertj.core.api.Assertions.assertThat(requests.getAllValues())
            .extracting(AgentChatRequest::getSessionId).containsExactly("original-chat", nextId);
    }

    @Test
    void shouldConvertPausedAgentWorkflowToConfirmationCardAndCancelWithFixedWording() throws Exception {
        when(agentClient.chat(any())).thenReturn(objectMapper.readTree("""
            {
              "session_id": "mall-session-2",
              "answer": "订单 SO20260418092000003-a1000003 可以发起退货申请，请您确认是否提交。",
              "session_state": {
                "memory_store": {"new_session_required": true, "next_session_id": "another-chat"},
                "workflow": {
                  "workflow_id": "wf-return-1",
                  "workflow_type": "return_after_delivery",
                  "status": "paused",
                  "pending_action": "require_approval",
                  "resume_token": "resume-wf-return-1",
                  "order_no": "SO20260418092000003-a1000003",
                  "risk_summary": "签收后退货需要二次确认"
                }
              }
            }
            """));
        long beforeCount = afterSaleRequestRepository.count();

        MockHttpSession userSession = loginSession("zhangsan", "123456");
        mockMvc.perform(post("/api/customer-service/chat")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "message": "我要退货",
                      "sessionId": "mall-session-2",
                      "pageContext": {
                        "type": "ORDER_DETAIL",
                        "orderNo": "SO20260418092000003-a1000003"
                      }
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.sessionId").value("mall-session-2"))
            .andExpect(jsonPath("$.data.confirmRequired").value(true))
            .andExpect(jsonPath("$.data.pendingAction").value("CONFIRM_SUBMIT"))
            .andExpect(jsonPath("$.data.confirmationTitle").value("确认提交退货申请"))
            .andExpect(jsonPath("$.data.relatedOrderNo").value("SO20260418092000003-a1000003"))
            .andExpect(jsonPath("$.data.resumeToken").value("resume-wf-return-1"))
            .andExpect(jsonPath("$.data.actions[0].code").value("CONFIRM_SUBMIT"))
            .andExpect(jsonPath("$.data.actions[0].label").value("确认提交申请"))
            .andExpect(jsonPath("$.data.actions[1].code").value("CANCEL_SUBMIT"))
            .andExpect(jsonPath("$.data.actions[1].label").value("暂不提交"));

        MvcResult cancelResult = mockMvc.perform(post("/api/customer-service/resume")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "sessionId": "mall-session-2",
                      "resumeToken": "resume-wf-return-1",
                      "decision": "CANCEL_SUBMIT",
                      "relatedOrderNo": "SO20260418092000003-a1000003"
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.answer")
                .value("确认您暂时不打算退货，本次不会提交申请。后续需要帮助时可以继续告诉我。"))
            .andExpect(jsonPath("$.data.confirmRequired").value(false))
            .andReturn();
        String rotatedSessionId = objectMapper.readTree(cancelResult.getResponse().getContentAsByteArray())
            .at("/data/sessionId").asText();
        org.assertj.core.api.Assertions.assertThat(rotatedSessionId)
            .startsWith("cs-")
            .isNotEqualTo("mall-session-2")
            .isNotEqualTo("another-chat");
        org.assertj.core.api.Assertions.assertThat(sessionStore.find(rotatedSessionId).orElseThrow().getUserId())
            .isEqualTo("U1001");

        org.assertj.core.api.Assertions.assertThat(afterSaleRequestRepository.count()).isEqualTo(beforeCount);
        verify(agentClient, never()).resume(any());
    }

    @Test
    void shouldResumeConfirmedActionThroughAgentWithApprovedDecision() throws Exception {
        when(agentClient.chat(any())).thenReturn(objectMapper.readTree("""
            {
              "session_id": "mall-session-3",
              "answer": "订单 SO20260422081500002-a1000002 可以发起退款申请，请确认。",
              "session_state": {
                "workflow": {
                  "workflow_id": "wf-refund-1",
                  "workflow_type": "refund_before_shipping",
                  "status": "paused",
                  "pending_action": "require_approval",
                  "resume_token": "resume-wf-refund-1",
                  "order_no": "SO20260422081500002-a1000002"
                }
              }
            }
            """));
        when(agentClient.resume(any())).thenReturn(objectMapper.readTree("""
            {
              "session_id": "mall-session-3",
              "workflow_id": "wf-refund-1",
              "status": "approval_resumed",
              "answer": "已为您提交退款申请，请等待小哲电商公司后台审核。"
            }
            """));

        MockHttpSession userSession = loginSession("lisi", "123456");
        mockMvc.perform(post("/api/customer-service/chat")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "message": "我要退款",
                      "sessionId": "mall-session-3",
                      "pageContext": {
                        "type": "ORDER_DETAIL",
                        "orderNo": "SO20260422081500002-a1000002"
                      }
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.confirmRequired").value(true));

        mockMvc.perform(post("/api/customer-service/resume")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "sessionId": "mall-session-3",
                      "resumeToken": "resume-wf-refund-1",
                      "decision": "CONFIRM_SUBMIT",
                      "relatedOrderNo": "SO20260422081500002-a1000002"
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.answer").value("已为您提交退款申请，请等待小哲电商公司后台审核。"))
            .andExpect(jsonPath("$.data.confirmRequired").value(false));

        ArgumentCaptor<AgentResumeRequest> requestCaptor = ArgumentCaptor.forClass(AgentResumeRequest.class);
        verify(agentClient).resume(requestCaptor.capture());
        AgentResumeRequest agentRequest = requestCaptor.getValue();
        org.assertj.core.api.Assertions.assertThat(agentRequest.getSessionId()).isEqualTo("mall-session-3");
        org.assertj.core.api.Assertions.assertThat(agentRequest.getWorkflowId()).isEqualTo("wf-refund-1");
        org.assertj.core.api.Assertions.assertThat(agentRequest.getResumeToken()).isEqualTo("resume-wf-refund-1");
        org.assertj.core.api.Assertions.assertThat(agentRequest.getDecision()).isEqualTo("approved");
    }

    @Test
    void shouldKeepConfirmationRetryableWhenAgentResumeReturnsFailClosedError() throws Exception {
        when(agentClient.chat(any())).thenReturn(objectMapper.readTree("""
            {
              "session_id": "mall-session-retry",
              "answer": "订单 SO20260422081500002-a1000002 可以发起退款申请，请确认。",
              "session_state": {
                "memory_store": {"new_session_required": true, "next_session_id": "rotated-after-done"},
                "workflow": {
                  "workflow_id": "wf-refund-retry",
                  "workflow_type": "refund_before_shipping",
                  "status": "paused",
                  "pending_action": "require_approval",
                  "resume_token": "resume-wf-refund-retry",
                  "order_no": "SO20260422081500002-a1000002"
                }
              }
            }
            """));
        when(agentClient.resume(any())).thenReturn(
            objectMapper.readTree("""
                {
                  "session_id": "mall-session-retry",
                  "workflow_id": "wf-refund-retry",
                  "status": "resume_failed"
                }
                """),
            objectMapper.readTree("""
                {
                  "session_id": "mall-session-retry",
                  "workflow_id": "wf-refund-retry",
                  "status": "approval_resumed",
                  "answer": "存储恢复后已成功提交退款申请。"
                }
                """)
        );

        MockHttpSession userSession = loginSession("lisi", "123456");
        mockMvc.perform(post("/api/customer-service/chat")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "message": "我要退款",
                      "sessionId": "mall-session-retry",
                      "pageContext": {
                        "type": "ORDER_DETAIL",
                        "orderNo": "SO20260422081500002-a1000002"
                      }
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.confirmRequired").value(true));

        // 第一次恢复遇到 Agent Fail-Closed：返回中性失败文案、保留原会话且不置 handled
        mockMvc.perform(post("/api/customer-service/resume")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "sessionId": "mall-session-retry",
                      "resumeToken": "resume-wf-refund-retry",
                      "decision": "CONFIRM_SUBMIT",
                      "relatedOrderNo": "SO20260422081500002-a1000002"
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.sessionId").value("mall-session-retry"))
            .andExpect(jsonPath("$.data.answer").value("当前暂时无法完成本次确认处理，请稍后重试或联系人工客服核实。"));
        org.assertj.core.api.Assertions.assertThat(sessionStore.find("mall-session-retry").orElseThrow().isHandled())
            .isFalse();

        // 第二次重试不再被 409 CONFLICT 误拦截，成功后才置 handled 并完成延后换会话
        MvcResult secondResume = mockMvc.perform(post("/api/customer-service/resume")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "sessionId": "mall-session-retry",
                      "resumeToken": "resume-wf-refund-retry",
                      "decision": "CONFIRM_SUBMIT",
                      "relatedOrderNo": "SO20260422081500002-a1000002"
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.answer").value("存储恢复后已成功提交退款申请。"))
            .andReturn();
        String finalSessionId = objectMapper.readTree(secondResume.getResponse().getContentAsByteArray())
            .at("/data/sessionId").asText();
        org.assertj.core.api.Assertions.assertThat(finalSessionId).startsWith("cs-").isNotEqualTo("mall-session-retry");
        org.assertj.core.api.Assertions.assertThat(sessionStore.find("mall-session-retry").orElseThrow().isHandled())
            .isTrue();
    }

    @Test
    void shouldReturnFixedGatewayFallbackWhenAgentFails() throws Exception {
        when(agentClient.chat(any())).thenThrow(new RuntimeException("connect refused"));

        MockHttpSession userSession = loginSession("zhangsan", "123456");
        mockMvc.perform(post("/api/customer-service/chat")
                .session(userSession)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"message\":\"客服在吗\",\"sessionId\":\"mall-session-fallback\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.data.answer").value(CustomerServiceGatewayService.FALLBACK_ANSWER))
            .andExpect(jsonPath("$.data.fallback").value(true))
            .andExpect(jsonPath("$.data.confirmRequired").value(false));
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
