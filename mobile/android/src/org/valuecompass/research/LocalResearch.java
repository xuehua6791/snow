package org.valuecompass.research;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDate;
import java.time.ZonedDateTime;
import java.util.Map;
import java.util.TreeMap;
import org.json.JSONArray;
import org.json.JSONObject;

final class LocalResearch {
    static final String[] LABELS = {"研究分 ≥", "质量分位 ≥", "低市盈率分位 ≥", "ROE % ≥", "净利率 % ≥", "最多展示"};
    static final String[] KEYS = {"score", "quality_percentile", "value_percentile", "roe", "net_margin"};
    private final BigDecimal[] minimum = new BigDecimal[KEYS.length];
    final int limit;

    LocalResearch(String[] values) {
        for (int i = 0; i < values.length; i++) {
            String raw = values[i].trim();
            if (i < KEYS.length && raw.isEmpty()) continue;
            if (!raw.matches(i == 5 ? "[0-9]{1,3}" : "[0-9]{1,4}(\\.[0-9]{1,2})?"))
                throw new IllegalArgumentException(LABELS[i] + " 请填写非负数，数量为整数");
            BigDecimal value = new BigDecimal(raw);
            int max = i == 0 ? 1000 : (i == 3 || i == 4 ? 9999 : 100);
            if (value.compareTo(BigDecimal.valueOf(max)) > 0 || (i == 5 && value.signum() == 0))
                throw new IllegalArgumentException(LABELS[i] + " 范围 " + (i == 5 ? 1 : 0) + "–" + max);
            if (i < KEYS.length) minimum[i] = i >= 3 ? value.movePointLeft(2) : value;
        }
        limit = Integer.parseInt(values[5].trim());
    }

    boolean eligible(JSONObject row, JSONObject company, JSONObject rating) {
        if (company == null || company.optBoolean("st") || row.isNull("score")) return false;
        JSONArray risks = rating == null ? null : rating.optJSONArray("risks");
        for (int i = 0; risks != null && i < risks.length(); i++)
            if ("veto".equals(risks.optJSONObject(i).optString("severity"))) return false;
        for (int i = 0; i < minimum.length; i++) {
            if (minimum[i] == null) continue;
            try {
                if (new BigDecimal(row.optString(KEYS[i])).compareTo(minimum[i]) < 0) return false;
            } catch (NumberFormatException missing) { return false; }
        }
        return true;
    }

    static Map<String, String> parse(String raw, JSONArray symbols, LocalDate day, ZonedDateTime now) {
        if (day.isAfter(now.toLocalDate()) || day.getDayOfWeek().getValue() > 5
            || (day.equals(now.toLocalDate()) && now.getHour() < 17))
            throw new IllegalArgumentException("请核对交易日，当日收盘价须在北京时间 17 点后录入");
        if (raw.length() > 30000) throw new IllegalArgumentException("内容过长，请只粘贴分组代码和价格");
        Map<String, String> codes = new TreeMap<>(), prices = new TreeMap<>();
        for (int i = 0; i < symbols.length(); i++) {
            String id = symbols.optString(i);
            codes.put(id.substring(3), id);
        }
        int line = 0;
        for (String record : raw.split("\\r?\\n")) {
            line++;
            if (record.trim().isEmpty()) continue;
            String[] fields = record.trim().split("(?:\\s*[,，]\\s*|\\s+)", -1);
            String id = codes.get(fields[0]);
            if (fields.length != 2 || id == null || !fields[1].matches("[0-9]{1,6}(\\.[0-9]{1,4})?")
                || new BigDecimal(fields[1]).signum() <= 0 || prices.put(id, fields[1]) != null)
                throw new IllegalArgumentException("第 " + line + " 行有误，检查组内六位代码、重复项和正数价格");
        }
        if (prices.isEmpty()) throw new IllegalArgumentException("请先填写收盘价");
        return prices;
    }

    static String change(String start, String end) {
        if (start.isEmpty() || end.isEmpty()) return "缺少对照";
        BigDecimal a = new BigDecimal(start);
        BigDecimal pct = new BigDecimal(end).subtract(a).movePointRight(2).divide(a, 2, RoundingMode.HALF_UP);
        return (pct.signum() > 0 ? "+" : "") + pct.toPlainString() + "%";
    }
}
