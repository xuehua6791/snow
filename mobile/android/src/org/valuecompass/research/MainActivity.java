package org.valuecompass.research;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.util.Iterator;
import java.util.Locale;

public final class MainActivity extends Activity {
    private static final int INK = Color.rgb(20, 40, 35);
    private static final int MUTED = Color.rgb(74, 91, 85);
    private static final int ACCENT = Color.rgb(17, 92, 75);
    private static final int PAPER = Color.rgb(244, 247, 243);

    private JSONObject endpoints;
    private JSONArray companies;
    private String tradeDate;
    private LinearLayout body;
    private Runnable back;
    private String tab = "board";

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(ACCENT);
        getWindow().setNavigationBarColor(ACCENT);
        layout("正在读取离线档案");
        new Thread(this::loadArchive, "valuecompass-archive").start();
    }

    private void loadArchive() {
        try (InputStream input = getAssets().open("snapshot.json");
             ByteArrayOutputStream buffer = new ByteArrayOutputStream()) {
            byte[] bytes = new byte[16384];
            for (int read; (read = input.read(bytes)) != -1;) {
                buffer.write(bytes, 0, read);
            }
            JSONObject archive = new JSONObject(new String(buffer.toByteArray(), StandardCharsets.UTF_8));
            if (archive.getInt("schema") != 1) {
                throw new IllegalArgumentException("Unsupported archive");
            }
            JSONObject views = archive.getJSONObject("endpoints");
            JSONArray directory = archive.getJSONArray("directory");
            String date = archive.getJSONObject("metadata").getString("quote_trade_day");
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                endpoints = views;
                companies = directory;
                tradeDate = date;
                showBoard();
            });
        } catch (Exception error) {
            runOnUiThread(() -> {
                if (!isFinishing() && !isDestroyed()) {
                    layout("离线档案无法打开");
                    note("安装包的数据损坏或版本不兼容。");
                }
            });
        }
    }

    private void layout(String title) {
        View focused = getCurrentFocus();
        if (focused instanceof EditText) {
            getSystemService(InputMethodManager.class).hideSoftInputFromWindow(focused.getWindowToken(), 0);
        }
        LinearLayout root = column();
        root.setBackgroundColor(PAPER);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        LinearLayout header = column();
        header.setPadding(dp(16), dp(10), dp(16), dp(8));
        header.setBackgroundColor(ACCENT);
        header.addView(text("价值罗盘", 21, Color.WHITE, true));
        if (endpoints != null) {
            LinearLayout nav = new LinearLayout(this);
            nav.setGravity(Gravity.CENTER_VERTICAL);
            nav.addView(tabButton("价值榜", "board", this::showBoard), navWidth());
            nav.addView(tabButton("公司数据", "companies", this::showCompanies), navWidth());
            nav.addView(tabButton("已存评测", "ratings", this::showRatings), navWidth());
            header.addView(nav);
        }
        root.addView(header);
        ScrollView scroll = new ScrollView(this);
        body = column();
        body.setPadding(dp(16), dp(14), dp(16), dp(30));
        scroll.addView(body);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
        if (tradeDate != null) note("离线档案 · 行情日 " + tradeDate);
        if (back != null) action(body, "返回列表", back);
        body.addView(text(title, 25, INK, true));
    }

    private void showBoard() {
        tab = "board";
        back = null;
        layout("市场 PE 观察");
        JSONObject market = endpoints.optJSONObject("/market-pe");
        if (market == null) {
            note("档案中没有市场 PE 数据。");
            return;
        }
        note("盘中快照 · 研究排序 · 财报截至 " + value(market, "period"));
        JSONArray entries = market.optJSONArray("entries");
        if (entries == null) return;
        note("可比候选 " + value(market, "ranked") + " 只 · 收录前 " + entries.length() + " 名");
        for (int i = 0; i < entries.length(); i++) {
            JSONObject row = entries.optJSONObject(i);
            if (row != null) {
                action(body, value(row, "rank") + " · " + value(row, "name") + "  " + value(row, "security")
                    + "\n" + value(row, "industry") + " · PE " + amount(row, "pe_ttm", "multiple"),
                    () -> showMarketDetail(row, market));
            }
        }
    }

    private void showMarketDetail(JSONObject row, JSONObject market) {
        back = this::showBoard;
        layout(value(row, "name") + " · 市场观察");
        note(value(row, "security") + " · " + value(row, "industry"));
        line("可比候选排名", value(row, "rank"));
        line("PE（TTM）", amount(row, "pe_ttm", "multiple"));
        line("总市值", amount(row, "market_cap_cny", "CNY"));
        line("归母净利 TTM", amount(row, "net_income_ttm_cny", "CNY"));
        line("同业估值样本", value(row, "valuation_peers"));
        line("研究分", value(row, "score"));
        line("行情时间", value(row, "quote_timestamp_shanghai"));
        note("行情来源：腾讯证券。归母净利 TTM 使用下列三个报告期计算。");
        for (JSONObject earning : objects(market.optJSONArray("earnings"))) {
            note(value(earning, "period") + " · " + value(earning, "source"));
        }
        for (JSONObject company : objects(companies)) {
            if (value(company, "id").equals(value(row, "security"))) {
                action(body, "查看公司资料与财报", () -> showCompany(company));
                break;
            }
        }
    }

    private void showCompanies() {
        tab = "companies";
        back = null;
        layout("公司数据");
        EditText query = new EditText(this);
        query.setSingleLine(true);
        query.setHint("输入证券代码或公司名称");
        query.setTextSize(16);
        body.addView(query);
        LinearLayout results = column();
        body.addView(results);
        body.setFocusableInTouchMode(true);
        body.requestFocus();
        listCompanies(results, "", false);
        query.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence text, int start, int count, int after) {}
            public void onTextChanged(CharSequence text, int start, int before, int count) {
                listCompanies(results, text.toString().trim().toUpperCase(Locale.ROOT), false);
            }
            public void afterTextChanged(Editable text) {}
        });
    }

    private void showRatings() {
        tab = "ratings";
        back = null;
        layout("已存评测");
        listCompanies(body, "", true);
    }

    private void listCompanies(LinearLayout target, String query, boolean ratings) {
        if (!ratings) target.removeAllViews();
        for (JSONObject company : objects(companies)) {
            String name = value(company, "name");
            String id = value(company, "id");
            if (ratings && company.isNull("rating_id")) continue;
            if (!(name.contains(query) || id.contains(query))) continue;
            action(target, name + " · " + id,
                ratings ? () -> showRating(company, this::showRatings) : () -> showCompany(company));
        }
        if (target.getChildCount() == 0) {
            target.addView(text("离线档案中没有匹配的公司。", 15, MUTED, false));
        }
    }

    private void showCompany(JSONObject company) {
        tab = "companies";
        back = this::showCompanies;
        String id = value(company, "id");
        String path = "/securities/" + id;
        JSONObject details = endpoints.optJSONObject(path);
        layout(value(company, "name"));
        note(id);
        JSONObject profile = details == null ? null : details.optJSONObject("profile");
        if (profile != null) {
            JSONObject values = profile.optJSONObject("values");
            line("行业", value(values, "industry"));
            line("上市日期", value(values, "listed_on"));
            line("主营业务", value(values, "principal_business"));
            note("资料来源：" + value(profile, "source") + " · 入库时间 " + value(profile, "retrieved_utc"));
        }
        if (!company.isNull("rating_id")) {
            action(body, "查看已存评测", () -> showRating(company, () -> showCompany(company)));
        }
        JSONObject quality = endpoints.optJSONObject(path + "/quality");
        if (quality != null) {
            section("数据覆盖");
            line("已收录", labels(quality.optJSONArray("datasets_present")));
            line("缺失", labels(quality.optJSONArray("datasets_missing")));
        }
        section("财报与指标");
        JSONObject metrics = endpoints.optJSONObject(path + "/metrics");
        if (metrics == null) return;
        JSONArray periods = metrics.optJSONArray("available_periods");
        if (periods == null) return;
        for (int i = 0; i < periods.length(); i++) {
            String period = periods.optString(i);
            action(body, period + " · 财报与指标", () -> showPeriod(company, path, period));
        }
    }

    private void showPeriod(JSONObject company, String path, String period) {
        back = () -> showCompany(company);
        layout(value(company, "name") + " · " + period);
        JSONObject report = endpoints.optJSONObject(path + "/metrics?period=" + period);
        if (report != null) {
            section("主要财务指标");
            JSONObject metrics = report.optJSONObject("metrics");
            if (metrics != null) {
                for (Iterator<String> keys = metrics.keys(); keys.hasNext();) {
                    String key = keys.next();
                    JSONObject metric = metrics.optJSONObject(key);
                    if (metric != null) {
                        String shown = metric.isNull("value")
                            ? "缺失 · " + label(value(metric, "status"))
                            : amount(metric, "value", value(metric, "unit"));
                        line(label(key), shown);
                    }
                }
            }
        }
        for (JSONObject statement : objects(endpoints.optJSONArray(path + "/statements"))) {
            if (!period.equals(value(statement, "period"))) continue;
            section(label(value(statement, "dataset")));
            note("披露 " + value(statement, "disclosed") + " · " + label(value(statement, "kind")));
            note("来源：" + value(statement, "source") + " · 版本 " + value(statement, "revision"));
            JSONObject values = statement.optJSONObject("values");
            if (values == null) continue;
            for (Iterator<String> keys = values.keys(); keys.hasNext();) {
                String key = keys.next();
                JSONObject amount = values.optJSONObject(key);
                if (amount != null) line(label(key), amount(amount, "value", value(amount, "unit")));
            }
        }
    }

    private void showRating(JSONObject company, Runnable previous) {
        back = previous;
        layout(value(company, "name") + " · 评测详情");
        String path = "/ratings/" + value(company, "rating_id");
        JSONObject rating = endpoints.optJSONObject(path);
        if (rating == null) return;
        note("评测日期 " + value(rating, "as_of") + " · 规则 " + value(rating, "rules_version"));
        line("综合分", value(rating, "overall"));
        line("置信状态", label(value(rating, "confidence")));
        JSONObject groups = rating.optJSONObject("groups");
        line("企业质量", score(groups, "quality"));
        line("股票估值", score(groups, "valuation"));
        JSONObject summary = endpoints.optJSONObject(path + "/explanation");
        section("研究简评");
        if (summary != null) note(label(value(summary, "assessment")));
        for (JSONObject risk : objects(rating.optJSONArray("risks"))) {
            note("风险提示：" + label(value(risk, "code")));
        }
        section("分项依据");
        for (JSONObject factor : objects(rating.optJSONArray("factors"))) {
            line(label(value(factor, "metric")), value(factor, "points") + " 分 · 权重 " + value(factor, "weight")
                + " · 值 " + amount(factor, "input", value(factor, "unit")));
            if (!"ok".equals(value(factor, "status"))) note(label(value(factor, "status")));
        }
    }

    private String score(JSONObject groups, String name) {
        JSONObject group = groups == null ? null : groups.optJSONObject(name);
        return value(group, "score") + " · 覆盖 " + amount(group, "coverage", "ratio");
    }

    private static java.util.List<JSONObject> objects(JSONArray array) {
        java.util.List<JSONObject> items = new java.util.ArrayList<>();
        if (array == null) return items;
        for (int i = 0; i < array.length(); i++) {
            JSONObject item = array.optJSONObject(i);
            if (item != null) items.add(item);
        }
        return items;
    }

    private String labels(JSONArray values) {
        if (values == null || values.length() == 0) return "—";
        java.util.List<String> names = new java.util.ArrayList<>();
        for (int i = 0; i < values.length(); i++) names.add(label(values.optString(i)));
        return android.text.TextUtils.join("、", names);
    }

    private String value(JSONObject entry, String key) {
        return entry == null || entry.isNull(key) ? "—" : entry.optString(key);
    }

    private String amount(JSONObject entry, String key, String unit) {
        String raw = value(entry, key);
        if ("—".equals(raw)) return raw;
        try {
            BigDecimal number = new BigDecimal(raw);
            if ("ratio".equals(unit)) return trim(number.movePointRight(2)) + "%";
            if ("CNY".equals(unit)) return trim(number) + " 元";
            if ("multiple".equals(unit)) return trim(number) + " 倍";
            return trim(number) + ("—".equals(unit) ? "" : " " + unit);
        } catch (NumberFormatException ignored) {
            return raw;
        }
    }

    private String trim(BigDecimal value) {
        return value.setScale(4, RoundingMode.HALF_UP).stripTrailingZeros().toPlainString();
    }

    private String label(String key) {
        int index = getResources().getIdentifier("field_" + key, "string", getPackageName());
        return index == 0 ? key : getString(index);
    }

    private LinearLayout column() {
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(LinearLayout.VERTICAL);
        return view;
    }

    private TextView text(String value, int size, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setLineSpacing(dp(2), 1);
        if (bold) view.setTypeface(null, Typeface.BOLD);
        view.setPadding(0, dp(3), 0, dp(3));
        return view;
    }

    private void note(String value) { body.addView(text(value, 14, MUTED, false)); }

    private void line(String name, String value) { body.addView(text(name + "  " + value, 16, INK, false)); }

    private void section(String name) {
        TextView view = text(name, 19, INK, true);
        view.setPadding(0, dp(16), 0, dp(4));
        body.addView(view);
    }

    private LinearLayout.LayoutParams navWidth() {
        return new LinearLayout.LayoutParams(0, -2, 1);
    }

    private Button tabButton(String title, String key, Runnable click) {
        Button button = new Button(this, null, android.R.attr.borderlessButtonStyle);
        button.setAllCaps(false);
        button.setText(title);
        button.setTextColor(Color.WHITE);
        button.setTextSize(15);
        button.setSelected(key.equals(tab));
        if (key.equals(tab)) button.setTypeface(null, Typeface.BOLD);
        button.setOnClickListener(view -> click.run());
        return button;
    }

    private void action(LinearLayout target, String title, Runnable click) {
        Button button = new Button(this, null, android.R.attr.borderlessButtonStyle);
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(Color.WHITE);
        shape.setCornerRadius(dp(9));
        shape.setStroke(dp(1), Color.rgb(218, 229, 222));
        button.setBackground(shape);
        button.setText(title);
        button.setTextSize(16);
        button.setTextColor(ACCENT);
        button.setAllCaps(false);
        button.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        button.setPadding(dp(13), dp(10), dp(10), dp(10));
        button.setMinimumHeight(dp(48));
        button.setOnClickListener(view -> click.run());
        LinearLayout.LayoutParams spacing = new LinearLayout.LayoutParams(-1, -2);
        spacing.setMargins(0, dp(5), 0, dp(4));
        target.addView(button, spacing);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    public void onBackPressed() {
        if (back != null) back.run();
        else if (!"board".equals(tab)) showBoard();
        else super.onBackPressed();
    }
}
