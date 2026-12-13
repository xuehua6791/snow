package org.valuecompass.research;

import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.text.InputType;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Private, manually transcribed THS prices. Never used as authenticated board inputs. */
final class CloseReview {
    private final MainActivity host;
    private final SharedPreferences prefs;
    private final JSONArray symbols;
    private final String key;
    private final Runnable previous;
    private final String name;

    CloseReview(MainActivity host, SharedPreferences prefs, JSONObject group, Runnable previous) {
        this.host = host;
        this.prefs = prefs;
        this.symbols = group.optJSONArray("symbols");
        this.name = group.optString("name");
        this.key = "thsManual1:" + group.optString("groupId", name + ":" + symbols);
        this.previous = previous;
    }

    void show() {
        LinearLayout page = host.groupsPage("同花顺收盘复盘", previous);
        host.note(name + " · 本机手动记录，不更新研究分");
        JSONArray history;
        try { history = new JSONArray(prefs.getString(key, "[]")); }
        catch (JSONException invalid) { host.note("本机记录无法读取。"); return; }
        host.action(page, "录入同花顺收盘价", () -> edit(history));
        if (history.length() == 0) {
            host.note("先录入两个不同交易日的收盘价，再对比组内涨跌。仅保留最近两次记录。");
            return;
        }
        JSONObject last = history.optJSONObject(history.length() - 1);
        JSONObject first = history.length() == 2 ? history.optJSONObject(0) : null;
        host.note((first == null ? "首期 " : first.optString("day") + " → ") + last.optString("day")
            + " · 不复权，除权除息可能影响结果");
        host.note("本次录入 " + last.optJSONObject("prices").length() + "/" + symbols.length()
            + " 只 · 数据由本人提供，未经接口核验");
        host.action(page, "删除最近一次记录", () -> new AlertDialog.Builder(host)
            .setMessage("确认删除 " + last.optString("day") + " 的手动价格？")
            .setNegativeButton("取消", null).setPositiveButton("删除", (d, w) -> {
                history.remove(history.length() - 1);
                prefs.edit().putString(key, history.toString()).apply();
                show();
            }).show());
        for (int i = 0; i < symbols.length(); i++) {
            String code = symbols.optString(i);
            String a = first == null ? "" : first.optJSONObject("prices").optString(code);
            String b = last.optJSONObject("prices").optString(code);
            String detail = (first == null ? "" : price(a) + " → ") + price(b);
            if (first != null) detail += " · " + LocalResearch.change(a, b);
            host.action(page, host.companyName(code) + "\n" + detail, () -> host.openGroupSecurity(code, this::show));
        }
    }

    static String price(String raw) { return raw.isEmpty() ? "缺价" : raw + " 元"; }

    private void edit(JSONArray history) {
        LinearLayout page = host.groupsPage("录入收盘价", this::show);
        host.note("请从同花顺核对实际交易日及不复权收盘价。支持部分股票，每行六位代码和价格（元），用空格、逗号或制表符分隔。");
        EditText day = new EditText(host);
        day.setHint("交易日期 YYYY-MM-DD");
        day.setSingleLine(true);
        host.addInput(page, day);
        EditText source = new EditText(host);
        source.setHint("六位证券代码  收盘价");
        source.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        source.setMinLines(3);
        source.setMaxLines(6);
        host.addInput(page, source);
        TextView error = new TextView(host);
        page.addView(error);
        host.action(page, "核对并保存", () -> {
            try {
                LocalDate date = LocalDate.parse(day.getText().toString().trim());
                Map<String, String> prices = LocalResearch.parse(source.getText().toString(), symbols, date,
                    ZonedDateTime.now(ZoneId.of("Asia/Shanghai")));
                JSONArray next = append(history, date, prices);
                StringBuilder prompt = new StringBuilder(date + " · " + prices.size() + " 只\n");
                if (history.length() == 2) prompt.append("保存后将移除最早一期。\n");
                for (String id : prices.keySet()) prompt.append(host.companyName(id)).append("  ")
                    .append(price(prices.get(id))).append("\n");
                new AlertDialog.Builder(host).setTitle("确认同花顺手动记录").setMessage(prompt)
                    .setNegativeButton("修改", null).setPositiveButton("保存", (dialog, which) -> {
                        prefs.edit().putString(key, next.toString()).apply();
                        show();
                    }).show();
            } catch (IllegalArgumentException invalid) { error.setText(invalid.getMessage()); }
            catch (Exception invalid) { error.setText("请核对日期格式和记录。"); }
        });
        host.note("不联网校验节假日、停牌或价格真实性。请勿粘贴账号、持仓或其他个人信息。");
        for (int i = 0; i < symbols.length(); i++) host.note(host.companyName(symbols.optString(i)));
    }

    static JSONArray append(JSONArray history, LocalDate date, Map<String, String> prices) throws JSONException {
        JSONArray next = new JSONArray();
        if (history.length() > 0) {
            JSONObject last = history.getJSONObject(history.length() - 1);
            if (!date.isAfter(LocalDate.parse(last.getString("day"))))
                throw new IllegalArgumentException("日期须晚于 " + last.getString("day") + "，更正时请先删除最近记录");
            next.put(last);
        }
        return next.put(new JSONObject().put("day", date.toString()).put("prices", new JSONObject(prices)));
    }
}
