package course.text2sql;

import java.util.Map;
import org.redisson.Redisson;
import org.redisson.api.RedissonClient;
import org.redisson.config.Config;
import org.springframework.ai.chat.model.ChatModel;
import org.springframework.ai.openai.*;
import org.springframework.ai.openai.api.OpenAiApi;
import org.springframework.context.annotation.*;
import org.springframework.retry.support.RetryTemplate;

@Configuration
public class AiConfiguration {
    @Bean(destroyMethod = "shutdown")
    public RedissonClient redisClient() {
        Config config = new Config();
        config.useSingleServer().setAddress(System.getenv().getOrDefault("REDIS_URL", "redis://redis:6379"));
        return Redisson.create(config);
    }
    @Bean
    public ChatModel chatModel() {
        var api = OpenAiApi.builder().baseUrl("https://api.siliconflow.cn")
                .apiKey(System.getenv("SILICONFLOW_API_KEY")).build();
        var options = OpenAiChatOptions.builder().model("deepseek-ai/DeepSeek-V4.1-Flash")
                .temperature(0.0).maxTokens(1800).extraBody(Map.of("enable_thinking", false))
                .internalToolExecutionEnabled(false).build();
        return OpenAiChatModel.builder().openAiApi(api).defaultOptions(options)
                .retryTemplate(RetryTemplate.builder().maxAttempts(1).fixedBackoff(1).build()).build();
    }
}
