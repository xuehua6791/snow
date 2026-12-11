package org.valuecompass.research;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;

import javax.net.ssl.HttpsURLConnection;

final class MobileResearch {
    static final class Failure extends IOException {
        Failure(String message) { super(message); }
    }

    static String origin(String input) {
        URI uri = URI.create(input.trim());
        if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getHost() == null
                || uri.getUserInfo() != null || uri.getQuery() != null || uri.getFragment() != null
                || !uri.getRawPath().matches("/?") || uri.getPort() == 0 || uri.getPort() > 65535) {
            throw new IllegalArgumentException("请输入 HTTPS 服务地址，例如 https://research.example.com");
        }
        return "https://" + uri.getRawAuthority();
    }

    static JSONObject rate(String origin, String token, String security) throws Exception {
        if (!security.matches("(?:SH|SZ|BJ)\\.[0-9]{6}")) throw new Failure("证券代码无效");
        JSONObject result = request(origin, token, "/securities/" + security + "/rate", true);
        if (!security.equals(result.getJSONObject("rating").getString("security"))) {
            throw new Failure("评测结果与所选证券不一致。");
        }
        return result;
    }

    static JSONObject directory(String origin, String token, String query) throws Exception {
        return request(origin, token, "/directory?query=" + URLEncoder.encode(query, "UTF-8"), false);
    }

    private static JSONObject request(String origin, String token, String path, boolean post) throws Exception {
        URL url = new URL(origin + "/api/v1/mobile" + path);
        HttpsURLConnection request = (HttpsURLConnection) url.openConnection();
        try {
            request.setInstanceFollowRedirects(false);
            request.setConnectTimeout(10_000);
            request.setReadTimeout(post ? 165_000 : 15_000);
            request.setRequestProperty("Authorization", "Bearer " + token);
            request.setRequestProperty("Accept", "application/json");
            if (post) {
                request.setRequestMethod("POST");
                request.setDoOutput(true);
                request.setFixedLengthStreamingMode(0);
                request.getOutputStream().close();
            }
            int status = request.getResponseCode();
            if (status == 401) throw new Failure("配对密钥无效，请检查连接设置。");
            if (status == 404) throw new Failure("研究服务的最新上市名单中没有这个证券。");
            if (status == 409) throw new Failure("研究服务正在更新另一只股票，请稍后重试。");
            if (status != 200) throw new Failure("研究服务暂不可用（HTTP " + status + "）。");
            try (InputStream input = request.getInputStream();
                 ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
                byte[] block = new byte[8192];
                for (int read; (read = input.read(block)) != -1;) {
                    if (bytes.size() + read > 1_048_576) throw new Failure("研究服务返回了过大的结果。");
                    bytes.write(block, 0, read);
                }
                return new JSONObject(new String(bytes.toByteArray(), StandardCharsets.UTF_8));
            }
        } finally {
            request.disconnect();
        }
    }

    private MobileResearch() {}
}
