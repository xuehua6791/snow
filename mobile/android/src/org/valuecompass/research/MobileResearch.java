package org.valuecompass.research;

import org.json.JSONArray;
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

    static JSONObject selections(String origin, String token) throws Exception {
        return request(origin, token, "/selections", false);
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

    static JSONObject startBatch(String origin, String token, JSONArray symbols) throws Exception {
        return request(origin, token, "/rating-batches", true, new JSONObject().put("symbols", symbols).toString());
    }

    static JSONObject batch(String origin, String token, String id, boolean advance) throws Exception {
        if (!id.matches("[a-f0-9]{32}")) throw new Failure("批量任务标识无效");
        return request(origin, token, "/rating-batches/" + id + (advance ? "/run?count=10" : ""), advance);
    }

    static JSONObject details(String origin, String token, String id) throws Exception {
        if (!id.matches("[a-f0-9]{64}")) throw new Failure("评测快照标识无效");
        return request(origin, token, "/rating-details/" + id, false);
    }

    private static JSONObject request(String origin, String token, String path, boolean post) throws Exception {
        return request(origin, token, path, post, "");
    }

    private static JSONObject request(String origin, String token, String path, boolean post, String body)
            throws Exception {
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
                byte[] payload = body.getBytes(StandardCharsets.UTF_8);
                request.setFixedLengthStreamingMode(payload.length);
                if (payload.length > 0) request.setRequestProperty("Content-Type", "application/json");
                try (java.io.OutputStream output = request.getOutputStream()) {
                    output.write(payload);
                }
            }
            int status = request.getResponseCode();
            if (status == 401) throw new Failure("配对密钥无效，请检查连接设置。");
            if (status == 404) throw new Failure("研究服务的最新上市名单中没有这个证券。");
            if (status == 409) throw new Failure("研究服务正在更新另一只股票，请稍后重试。");
            if (status != 200 && status != 201) throw new Failure("研究服务暂不可用（HTTP " + status + "）。");
            return readJson(request, 1_048_576);
        } finally {
            request.disconnect();
        }
    }

    static JSONObject readJson(HttpsURLConnection request, int limit) throws Exception {
        try (InputStream input = request.getInputStream();
             ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
            byte[] block = new byte[8192];
            for (int read; (read = input.read(block)) != -1;) {
                if (bytes.size() + read > limit) throw new Failure("服务返回了过大的结果。");
                bytes.write(block, 0, read);
            }
            return new JSONObject(new String(bytes.toByteArray(), StandardCharsets.UTF_8));
        }
    }

    private MobileResearch() {}
}
