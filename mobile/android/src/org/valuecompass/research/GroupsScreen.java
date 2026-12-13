package org.valuecompass.research;

import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.text.InputType;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

final class GroupsScreen {
    private static final String GROUPS = "stock_groups";
    private static final String PENDING = "pending_batch";
    private static final String PENDING_ORIGIN = "pending_batch_origin";
    private static final String BATCH_FINISHED = "batch_finished";
    private final MainActivity host;
    private final SharedPreferences storage;
    private boolean busy;

    GroupsScreen(MainActivity host, SharedPreferences storage) {
        this.host = host;
        this.storage = storage;
    }

    void show() {
        LinearLayout page = host.groupsPage("股票分组", null);
        host.action(page, "导入分组", this::importGroup);
        if (!storage.getString(PENDING, "").isEmpty()) {
            String resume = storage.getBoolean(BATCH_FINISHED, false) ? "查看上次批量评测" : "继续上次批量评测";
            host.action(page, resume, () -> runBatch(null));
        }
        JSONArray saved = saved();
        if (saved.length() == 0) host.note("支持同花顺公开分享链接和 A 股代码。");
        for (int i = 0; i < saved.length(); i++) {
            JSONObject group = saved.optJSONObject(i);
            if (group == null) continue;
            JSONArray symbols = group.optJSONArray("symbols");
            host.action(page, group.optString("name") + " · " + symbols.length() + " 只", () -> open(group));
        }
    }

    private JSONArray saved() {
        try { return new JSONArray(storage.getString(GROUPS, "[]")); }
        catch (JSONException damaged) { return new JSONArray(); }
    }

    private void importGroup() {
        LinearLayout page = host.groupsPage("导入分组", this::show);
        EditText source = new EditText(host);
        source.setHint("粘贴同花顺分组链接或股票代码");
        source.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        source.setMinLines(3);
        source.setMaxLines(7);
        host.addInput(page, source);
        host.action(page, "读取并预览", () -> {
            if (busy) return;
            busy = true;
            String input = source.getText().toString();
            TextView feedback = status(page, "正在读取分组…");
            new Thread(() -> {
                try {
                    JSONObject preview = StockGroupImport.preview(input);
                    host.runOnUiThread(() -> {
                        busy = false;
                        if (host.isCurrent(page)) preview(preview);
                    });
                } catch (Exception failure) {
                    host.runOnUiThread(() -> {
                        busy = false;
                        if (host.isCurrent(page)) feedback.setText(message(failure, "无法读取分组，请检查链接或网络。"));
                    });
                }
            }, "valuecompass-group-import").start();
        });
    }

    void saveSelection(JSONArray symbols, String tradeDate, Runnable restore) {
        try {
            JSONObject selection = new JSONObject().put("symbols", symbols).put("count", symbols.length())
                .put("name", "条件选股 " + tradeDate);
            preview(selection, restore, true);
        } catch (JSONException invalid) { host.note("名单无法保存"); }
    }

    private void preview(JSONObject imported) {
        preview(imported, this::importGroup, false);
    }

    private void preview(JSONObject imported, Runnable previous, boolean local) {
        LinearLayout page = host.groupsPage(local ? "保存选股" : "导入预览", previous);
        JSONArray symbols = imported.optJSONArray("symbols");
        host.note("识别 " + symbols.length() + " 只 · 原始 " + imported.optInt("count")
            + " 项 · 跳过或去重 " + (imported.optInt("count") - symbols.length()) + " 项");
        EditText name = new EditText(host);
        name.setSingleLine(true);
        name.setHint("分组名称");
        name.setText(imported.optString("name"));
        host.addInput(page, name);
        host.action(page, "保存到本机", () -> {
            String label = name.getText().toString().trim();
            if (label.isEmpty() || label.length() > 80) {
                name.setError("请输入 1–80 字的分组名称");
                return;
            }
            JSONArray groups = saved();
            if (groups.length() >= 50) {
                host.note("本机最多保存 50 个分组。");
                return;
            }
            try {
                JSONObject group = new JSONObject().put("groupId", java.util.UUID.randomUUID().toString()).put("name", label).put("symbols", symbols);
                groups.put(group);
                storage.edit().putString(GROUPS, groups.toString()).apply();
                open(group);
            } catch (JSONException broken) {
                host.note("无法保存分组。");
            }
        });
        for (int i = 0; i < symbols.length(); i++) host.note(host.companyName(symbols.optString(i)));
    }

    private void open(JSONObject group) {
        LinearLayout page = host.groupsPage(group.optString("name"), this::show);
        JSONArray symbols = group.optJSONArray("symbols");
        host.note(symbols.length() + " 只 · 按导入顺序保留");
        host.action(page, "组内条件选股", () -> host.localScreen(group, () -> open(group)));
        host.action(page, "同花顺收盘复盘", () -> new CloseReview(host, storage, group, () -> open(group)).show());
        host.note("评测数量 · 从分组首只开始");
        EditText count = new EditText(host);
        count.setHint("从分组前多少只开始评测");
        count.setInputType(InputType.TYPE_CLASS_NUMBER);
        count.setText(String.valueOf(symbols.length()));
        host.addInput(page, count);
        host.action(page, "使用快照批量初评", () -> {
            JSONArray picked = first(symbols, count);
            if (picked != null) quick(group, picked);
        });
        host.action(page, "使用研究服务批量评测", () -> {
            JSONArray picked = first(symbols, count);
            if (picked != null) runBatch(picked);
        });
        for (int i = 0; i < symbols.length(); i++) host.note(host.companyName(symbols.optString(i)));
    }

    private JSONArray first(JSONArray symbols, EditText count) {
        try {
            int number = Integer.parseInt(count.getText().toString());
            if (number >= 1 && number <= symbols.length()) {
                JSONArray selected = new JSONArray();
                for (int i = 0; i < number; i++) selected.put(symbols.optString(i));
                return selected;
            }
        } catch (NumberFormatException ignored) {
            // The input hint below covers invalid and out-of-range counts.
        }
        count.setError("数量须为 1–" + symbols.length());
        return null;
    }

    private void quick(JSONObject group, JSONArray symbols) {
        LinearLayout page = host.groupsPage("分组快照初评", () -> open(group));
        host.note("研究分 / 1000 · 仅供筛选研究，不代表买入建议");
        List<String> order = new ArrayList<>();
        for (int i = 0; i < symbols.length(); i++) order.add(symbols.optString(i));
        order.sort((left, right) -> Double.compare(host.researchScore(right), host.researchScore(left)));
        long available = order.stream().filter(code -> host.researchScore(code) >= 0).count();
        host.note("共 " + symbols.length() + " 只 · " + available + " 只有研究分");
        for (String code : order) {
            double score = host.researchScore(code);
            host.action(page, host.companyName(code) + " · " + (score >= 0 ? score + " 分" : "未评分"),
                () -> host.openGroupSecurity(code, () -> quick(group, symbols)));
        }
    }

    private void runBatch(JSONArray picked) {
        if (busy) return;
        String origin = host.researchUrl();
        String token = host.researchToken();
        LinearLayout page = host.groupsPage("分组详细评测", this::show);
        if (origin.isEmpty()) {
            host.note("配对私有研究服务后，可对分组运行详细评测。");
            host.action(page, "连接研究服务", host::connectionSettings);
            return;
        }
        String id = storage.getString(PENDING, "");
        if (picked == null && !origin.equals(storage.getString(PENDING_ORIGIN, ""))) {
            host.note("上次任务属于另一台研究服务，请连接原地址后继续。");
            return;
        }
        if (picked != null && !id.isEmpty() && !storage.getBoolean(BATCH_FINISHED, false)) {
            new AlertDialog.Builder(host).setTitle("已有待处理的任务")
                .setMessage("可以先继续上次任务，或开始新的分组批量评测。")
                .setNegativeButton("返回", null)
                .setNeutralButton("继续上次", (dialog, which) -> runBatch(null))
                .setPositiveButton("开始新任务", (dialog, which) -> startBatch(picked, page, origin, token, ""))
                .show();
            return;
        }
        startBatch(picked, page, origin, token, id);
    }

    private void startBatch(JSONArray picked, LinearLayout page, String origin, String token, String prior) {
        busy = true;
        TextView feedback = status(page, "正在读取研究服务已入库的数据…");
        new Thread(() -> {
            try {
                JSONObject batch = picked != null ? MobileResearch.startBatch(origin, token, picked)
                    : MobileResearch.batch(origin, token, prior, false);
                String id = batch.getString("id");
                storage.edit().putString(PENDING, id).putString(PENDING_ORIGIN, origin)
                    .putBoolean(BATCH_FINISHED, batch.getBoolean("finished")).apply();
                while (!batch.getBoolean("finished")) {
                    batch = MobileResearch.batch(origin, token, id, true);
                    String label = "已评测 " + batch.getJSONArray("results").length() + "/" + batch.getInt("total");
                    host.runOnUiThread(() -> feedback.setText(label));
                }
                JSONObject result = batch;
                storage.edit().putBoolean(BATCH_FINISHED, true).apply();
                host.runOnUiThread(() -> {
                    busy = false;
                    if (host.isCurrent(page)) showResults(result);
                });
            } catch (Exception failure) {
                host.runOnUiThread(() -> {
                    busy = false;
                    if (!host.isCurrent(page)) return;
                    feedback.setText(message(failure, "评测连接中断，可从分组页继续。"));
                });
            }
        }, "valuecompass-group-rating").start();
    }

    private void showResults(JSONObject result) {
        LinearLayout page = host.groupsPage("分组评测结果", this::show);
        JSONArray rows = result.optJSONArray("results");
        host.note("已完成 " + rows.length() + " 只 · 使用服务端已入库数据");
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            String title = host.companyName(row.optString("security"));
            String score = row.isNull("overall") ? "未评分" : host.detailedScore(row, "overall") + " / 1000";
            String id = row.optString("id");
            if (id.isEmpty()) host.note(title + " · " + score);
            else host.action(page, title + " · " + score, () -> details(id, title, result));
        }
    }

    private void details(String id, String title, JSONObject batch) {
        LinearLayout page = host.groupsPage("读取评测详情", () -> showResults(batch));
        String origin = host.researchUrl();
        String token = host.researchToken();
        new Thread(() -> {
            try {
                JSONObject detail = MobileResearch.details(origin, token, id);
                host.runOnUiThread(() -> {
                    if (host.isCurrent(page)) host.showRemoteGroupRating(title, detail, () -> showResults(batch));
                });
            } catch (Exception error) {
                host.runOnUiThread(() -> {
                    if (host.isCurrent(page)) host.note(message(error, "无法读取评测详情。"));
                });
            }
        }, "valuecompass-group-details").start();
    }

    private TextView status(LinearLayout page, String label) {
        TextView view = new TextView(host);
        view.setPadding(0, 8, 0, 8);
        view.setText(label);
        page.addView(view);
        return view;
    }

    private static String message(Exception error, String fallback) {
        return error instanceof MobileResearch.Failure ? error.getMessage() : fallback;
    }
}
