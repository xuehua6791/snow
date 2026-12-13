package org.valuecompass.research;

import java.time.LocalDate;
import java.time.ZonedDateTime;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;

/** Synthetic fixtures only. No network or writes to user preferences. */
public final class LocalResearchTest {
    interface Trial { void run() throws Exception; }

    static void invalid(Trial trial) throws Exception {
        try { trial.run(); }
        catch (IllegalArgumentException expected) { return; }
        throw new AssertionError("invalid input accepted");
    }

    public static void main(String[] args) throws Exception {
        LocalResearch rules = new LocalResearch(new String[]{"700","70","60","10","","10"});
        JSONObject row = new JSONObject().put("score", 700).put("quality_percentile", 70)
            .put("value_percentile", 60).put("roe", "0.10");
        JSONObject company = new JSONObject().put("st", false);
        if (!rules.eligible(row, company, null) || rules.limit != 10) throw new AssertionError();
        JSONObject veto = new JSONObject().put("risks", new JSONArray().put(new JSONObject().put("severity", "veto")));
        if (rules.eligible(row, company, veto) || rules.eligible(row, company.put("st", true), null))
            throw new AssertionError();
        company.put("st", false);
        for (Object value : new Object[]{JSONObject.NULL, "0.0999", "NaN", "-1", "0"})
            if (rules.eligible(row.put("roe", value), company, null)) throw new AssertionError();
        invalid(() -> new LocalResearch(new String[]{"","101","","","","10"}));
        invalid(() -> new LocalResearch(new String[]{"","","","","","0"}));
        JSONArray ids = new JSONArray().put("SZ.000001").put("BJ.920000");
        LocalDate day = LocalDate.parse("2026-12-10");
        ZonedDateTime now = ZonedDateTime.parse("2026-12-11T17:00:00+08:00");
        Map<String,String> prices = LocalResearch.parse("000001，10.01\n920000\t12", ids, day, now);
        if (prices.size() != 2 || !"10.01".equals(prices.get("SZ.000001"))) throw new AssertionError();
        for (String bad : new String[]{"", "000001,0", "000001 -1", "000002 1", "000001 1\n000001 2", "000001 2 3"})
            invalid(() -> LocalResearch.parse(bad, ids, day, now));
        invalid(() -> LocalResearch.parse("000001 1", ids, day.plusDays(1), now.minusMinutes(1)));
        invalid(() -> LocalResearch.parse("000001 1", ids, day.plusDays(2), now.plusDays(3)));
        invalid(() -> LocalResearch.parse("000001 1", ids, day.plusDays(5), now));
        JSONArray history = CloseReview.append(new JSONArray(), day.minusDays(1), prices);
        history = CloseReview.append(history, day, prices);
        JSONArray pair = CloseReview.append(history, day.plusDays(1), prices);
        if (pair.length() != 2 || !pair.getJSONObject(0).getString("day").equals(day.toString())) throw new AssertionError();
        invalid(() -> CloseReview.append(pair, day, prices));
        if (!LocalResearch.change("10","11").equals("+10.00%") || !LocalResearch.change("10","8").equals("-20.00%")
            || !LocalResearch.change("10","").equals("缺少对照")) throw new AssertionError();
        System.out.println("PASS eligibility, veto, limits, import, dates, rolling pair and returns");
    }
}
