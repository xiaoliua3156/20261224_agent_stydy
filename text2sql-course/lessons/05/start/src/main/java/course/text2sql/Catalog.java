package course.text2sql;
import org.springframework.ai.tool.annotation.Tool;
public final class Catalog {
    public static final Catalog DATA = new Catalog();
    @Tool(name="read_catalog", description="Read the supported business metric before planning.")
    public String readCatalog() {
        return "本阶段只演示paid：支付成功订单实付金额，单位分，按orders.paid_at归属；"
                + "orders每行是一张订单，status=paid才计入。支持day分组，时间须由用户给出。";
    }
}
