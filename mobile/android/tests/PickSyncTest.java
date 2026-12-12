package org.valuecompass.research;

import org.json.JSONArray;
import org.json.JSONObject;

// Synthetic contract test for an isolated Android runtime. Does not touch installed app storage.
public final class PickSyncTest {
    public static void main(String[] args) throws Exception {
        JSONObject capture = new JSONObject().put("source", "ths-export:paired-cny-v1")
            .put("linked", 1).put("requested", 1);
        JSONArray groups = new JSONArray();
        for (String label : new String[]{"长期", "价值", "成长", "短期"}) {
            groups.put(new JSONObject().put("label", label).put("picks", new JSONArray()));
        }
        groups.getJSONObject(0).getJSONArray("picks").put(new JSONObject().put("security", "TEST").put("why", "模拟"));
        JSONObject selection = new JSONObject().put("version", "research-picks-v1")
            .put("board_id", "test").put("groups", groups);
        JSONObject row = new JSONObject().put("name", "模拟").put("score", 500).put("security", "TEST");
        JSONObject feed = new JSONObject().put("captures", capture).put("trade_day", "2025-01-03")
            .put("id", "test").put("selection", selection).put("rows", new JSONObject().put("TEST", row));
        PickSync.validate(feed, "2025-01-02");
        if (!PickSync.review(feed, 0).contains("暂无次日统计")) throw new AssertionError();
        reject(feed, "2025-01-03");
        capture.put("linked", 0);
        reject(feed, "2025-01-02");
        capture.put("linked", 1).put("source", "tencent:test");
        reject(feed, "2025-01-02");
        capture.put("source", "ifind:date_sequence:close-shares-v1");
        PickSync.validate(feed, "2025-01-02");
        row.put("score", JSONObject.NULL);
        reject(feed, "2025-01-02");
        System.out.println("PASS source, age, coverage, score, empty review");
    }

    private static void reject(JSONObject feed, String baseline) throws Exception {
        try { PickSync.validate(feed, baseline); }
        catch (Exception expected) { return; }
        throw new AssertionError("accepted invalid fixture");
    }
}
