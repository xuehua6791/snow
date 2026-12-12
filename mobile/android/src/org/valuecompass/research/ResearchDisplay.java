package org.valuecompass.research;

import org.json.JSONObject;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.Locale;

final class ResearchDisplay {
    private ResearchDisplay() {}

    static String source(JSONObject capture) {
        String source = capture == null ? "" : capture.optString("source");
        if (source.startsWith("tencent:")) return "腾讯证券";
        if (source.startsWith("ifind:")) return "同花顺 iFinD";
        if (source.startsWith("ths-export:")) return "同花顺导入";
        return "来源待核实";
    }

    static String time(JSONObject row) {
        try {
            return OffsetDateTime.parse(row.optString("quote_timestamp_shanghai"))
                .atZoneSameInstant(ZoneId.of("Asia/Shanghai"))
                .format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss", Locale.CHINA));
        } catch (DateTimeParseException ex) {
            return "时间暂缺";
        }
    }

    static String number(JSONObject row, String key, String unit) {
        try {
            BigDecimal amount = new BigDecimal(row.optString(key));
            if ("%".equals(unit)) amount = amount.movePointRight(2);
            return rounded(amount, " 元".equals(unit) ? 4 : 2) + unit;
        } catch (NumberFormatException ex) {
            return "暂缺";
        }
    }

    private static String rounded(BigDecimal amount, int places) {
        BigDecimal result = amount.setScale(places, RoundingMode.HALF_UP);
        if (amount.signum() != 0 && result.signum() == 0) {
            return (amount.signum() > 0 ? "< " : "> −") + BigDecimal.ONE.movePointLeft(places).toPlainString();
        }
        return result.stripTrailingZeros().toPlainString();
    }

    static String money(JSONObject row, String key) {
        try {
            BigDecimal amount = new BigDecimal(row.optString(key));
            if (amount.abs().compareTo(BigDecimal.TEN.pow(8)) >= 0) return rounded(amount.movePointLeft(8), 2) + " 亿元";
            if (amount.abs().compareTo(BigDecimal.TEN.pow(4)) >= 0) return rounded(amount.movePointLeft(4), 2) + " 万元";
            return rounded(amount, 2) + " 元";
        } catch (NumberFormatException ex) {
            return "暂缺";
        }
    }
}
