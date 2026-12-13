package org.valuecompass.research;

import org.json.JSONArray;
import org.json.JSONObject;

import java.net.URI;
import java.net.URL;
import java.net.URLDecoder;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.net.ssl.HttpsURLConnection;

final class StockGroupImport {
    private static final String PAGE = "eq.10jqka.com.cn";
    private static final String ROUTE = "/operation/function/selfstock-share/webpage/index.html";
    private static final String API = "https://ugc.10jqka.com.cn/optdata/selfgroup/noauth/api/share/v1/query";
    private static final Pattern LINK = Pattern.compile("https://eq\\.10jqka\\.com\\.cn/[^\\s<>，。]+", Pattern.CASE_INSENSITIVE);
    private static final Pattern CODE = Pattern.compile(
        "(?<![A-Z0-9])(?:(SH|SZ|BJ)[.:-]?)?([0-9]{6})(?:[.:-](SH|SZ|BJ))?(?![A-Z0-9])",
        Pattern.CASE_INSENSITIVE);

    static JSONObject preview(String text) throws Exception {
        if (text.length() > 160_000) throw new MobileResearch.Failure("导入内容过长");
        Matcher matches = LINK.matcher(text);
        if (matches.find()) {
            String link = matches.group();
            if (matches.find()) throw new MobileResearch.Failure("请一次导入一个同花顺分组");
            return remote(shareId(link));
        }
        if (text.contains("://")) throw new MobileResearch.Failure("请粘贴同花顺公开分组链接或 A 股代码");
        Matcher codes = CODE.matcher(text);
        Set<String> identities = new LinkedHashSet<>();
        int rejected = 0;
        int sourceCount = 0;
        while (codes.find()) {
            if (++sourceCount > 500) throw new MobileResearch.Failure("每次最多导入 500 项");
            String code = codes.group(2);
            String prefix = market(code);
            if (prefix == null || !agrees(prefix, codes.group(1)) || !agrees(prefix, codes.group(3))) rejected++;
            else identities.add(prefix + "." + code);
        }
        return result("", sourceCount, rejected, identities);
    }

    private static String shareId(String value) throws Exception {
        if (value.length() > 4096) throw invalidLink();
        URI link = URI.create(value);
        String fragment = link.getRawFragment();
        if (!PAGE.equalsIgnoreCase(link.getRawAuthority()) || !ROUTE.equals(link.getRawPath())
                || fragment == null || !fragment.startsWith("/index?")) throw invalidLink();
        Map<String, String> values = new HashMap<>();
        String[] parts = fragment.substring(7).split("&");
        if (parts.length > 16) throw invalidLink();
        for (String part : parts) {
            String[] field = part.split("=", 2);
            String key = URLDecoder.decode(field[0], "UTF-8");
            String content = field.length == 2 ? URLDecoder.decode(field[1], "UTF-8") : "";
            if (values.put(key, content) != null) throw invalidLink();
        }
        String id = values.getOrDefault("id", "");
        if (!id.matches("[A-Za-z0-9]{6,64}") || !"2".equals(values.get("st"))
                || !"share".equals(values.getOrDefault("id_type", "share"))
                || !"UGC_SELF_GROUP".equals(values.getOrDefault("source_type", "UGC_SELF_GROUP"))) {
            throw invalidLink();
        }
        return id;
    }

    private static JSONObject remote(String id) throws Exception {
        URL url = new URL(API + "?id_type=share&id=" + id + "&support_all=1&from=sjcg_web");
        HttpsURLConnection request = (HttpsURLConnection) url.openConnection();
        try {
            request.setConnectTimeout(10_000);
            request.setReadTimeout(12_000);
            request.setInstanceFollowRedirects(false);
            request.setRequestProperty("Origin", "https://" + PAGE);
            request.setRequestProperty("Referer", "https://" + PAGE + "/");
            int status = request.getResponseCode();
            if (status == 401 || status == 403 || status == 404) throw unavailable();
            if (status != 200) throw new MobileResearch.Failure("同花顺暂不可用（HTTP " + status + "）");
            JSONObject payload = MobileResearch.readJson(request, 256_000);
            int apiStatus = payload.getInt("status_code");
            if ((apiStatus >= 30001 && apiStatus <= 30004) || apiStatus == -10006) throw unavailable();
            if (apiStatus != 0) throw new MobileResearch.Failure("同花顺分享暂时无法读取");
            JSONObject data = payload.getJSONObject("data");
            JSONArray rows = data.getJSONArray("selfstock");
            if (rows.length() != data.getInt("num") || rows.length() > 500) {
                throw new MobileResearch.Failure("同花顺分享数量不完整或超过 500 项");
            }
            Set<String> identities = new LinkedHashSet<>();
            int rejected = 0;
            for (int i = 0; i < rows.length(); i++) {
                JSONObject row = rows.optJSONObject(i);
                String code = row == null ? "" : row.optString("code");
                String prefix = market(code);
                String sourceMarket = row == null ? "" : row.optString("market");
                if (("17".equals(sourceMarket) && "SH".equals(prefix))
                        || ("33".equals(sourceMarket) && "SZ".equals(prefix))
                        || ("151".equals(sourceMarket) && "BJ".equals(prefix))) {
                    identities.add(prefix + "." + code);
                } else {
                    rejected++;
                }
            }
            return result(data.optString("group_name", ""), rows.length(), rejected, identities);
        } finally {
            request.disconnect();
        }
    }

    private static JSONObject result(String name, int count, int rejected, Set<String> identities) throws Exception {
        if (identities.isEmpty()) throw new MobileResearch.Failure("没有识别到可导入的 A 股");
        String label = name.trim();
        return new JSONObject().put("name", label.substring(0, Math.min(80, label.length())))
            .put("count", count).put("skipped", rejected).put("symbols", new JSONArray(identities));
    }

    private static boolean agrees(String market, String prefix) {
        return prefix == null || market.equals(prefix.toUpperCase(Locale.ROOT));
    }

    private static String market(String code) {
        if (!code.matches("[0-9]{6}")) return null;
        if (code.matches("(60|68).*")) return "SH";
        if (code.matches("(00|30).*")) return "SZ";
        return code.matches("(4|8|92).*") ? "BJ" : null;
    }

    private static MobileResearch.Failure invalidLink() {
        return new MobileResearch.Failure("请粘贴含完整参数的同花顺公开分组链接");
    }

    private static MobileResearch.Failure unavailable() {
        return new MobileResearch.Failure("同花顺分享已过期、删除或限制访问");
    }

    private StockGroupImport() {}
}
