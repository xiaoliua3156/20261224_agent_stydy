package com.teachdemo.ecommerce.session;

import java.time.LocalDateTime;

public class CustomerServiceSession {

    private final String sessionId;

    private final String userId;

    private String workflowId;

    private String resumeToken;

    private String pendingAction;

    private String actionType;

    private String relatedOrderNo;

    private String relatedAfterSaleNo;

    private LocalDateTime expiresAt;

    private boolean handled;

    // 标记本会话在生成审批卡期间遇到过 Agent 会话记忆存储故障；审批确认/取消完成后需轮换到新会话。
    private boolean memoryResetRequired;

    private LocalDateTime updatedAt;

    public CustomerServiceSession(String sessionId, String userId) {
        this.sessionId = sessionId;
        this.userId = userId;
        this.updatedAt = LocalDateTime.now();
    }

    public String getSessionId() {
        return sessionId;
    }

    public String getUserId() {
        return userId;
    }

    public String getWorkflowId() {
        return workflowId;
    }

    public void setWorkflowId(String workflowId) {
        this.workflowId = workflowId;
    }

    public String getResumeToken() {
        return resumeToken;
    }

    public void setResumeToken(String resumeToken) {
        this.resumeToken = resumeToken;
    }

    public String getPendingAction() {
        return pendingAction;
    }

    public void setPendingAction(String pendingAction) {
        this.pendingAction = pendingAction;
    }

    public String getActionType() {
        return actionType;
    }

    public void setActionType(String actionType) {
        this.actionType = actionType;
    }

    public String getRelatedOrderNo() {
        return relatedOrderNo;
    }

    public void setRelatedOrderNo(String relatedOrderNo) {
        this.relatedOrderNo = relatedOrderNo;
    }

    public String getRelatedAfterSaleNo() {
        return relatedAfterSaleNo;
    }

    public void setRelatedAfterSaleNo(String relatedAfterSaleNo) {
        this.relatedAfterSaleNo = relatedAfterSaleNo;
    }

    public LocalDateTime getExpiresAt() {
        return expiresAt;
    }

    public void setExpiresAt(LocalDateTime expiresAt) {
        this.expiresAt = expiresAt;
    }

    public boolean isHandled() {
        return handled;
    }

    public void setHandled(boolean handled) {
        this.handled = handled;
    }

    public boolean isMemoryResetRequired() {
        return memoryResetRequired;
    }

    public void setMemoryResetRequired(boolean memoryResetRequired) {
        this.memoryResetRequired = memoryResetRequired;
    }

    public LocalDateTime getUpdatedAt() {
        return updatedAt;
    }

    public void touch() {
        this.updatedAt = LocalDateTime.now();
    }

    public boolean isExpired(LocalDateTime now) {
        return expiresAt != null && expiresAt.isBefore(now);
    }
}
