package org.valuecompass.research;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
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
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

public final class MainActivity extends Activity {
    private static final int HERO = 0xff17283c;
    private static final int HERO_MUTED = 0xffc0cedd;
    private static final int HERO_ACCENT = 0xff91dccb;
    private static final String[] SCOPES = {"上证指数成分", "沪市主板", "深市主板", "科创板", "创业板", "北交所"};
    private static final int PAGE_SIZE = 40;

    private JSONObject endpoints;
    private JSONArray companies;
    private JSONObject metadata;
    private JSONObject market;
    private List<JSONObject> ranked = new ArrayList<>();
    private final Map<String, JSONObject> directory = new HashMap<>();
    private final Map<String, JSONObject> marketRows = new HashMap<>();
    private final Set<String> boardScopes = new HashSet<>();
    private JSONObject liveResults = new JSONObject();
    private boolean stOnly;
    private String boardView = "全部";
    private int boardPage;
    private String searchText = "";
    private JSONObject synced;
    private boolean syncing;
    private String syncState = "仅同步同花顺 · 未配对，保留离线档案";
    private long checked;
    private String serverUrl = "";
    private String serverToken = "";
    private boolean ratingInProgress;
    private GroupsScreen groups;
    private String tradeDate;
    private LinearLayout body;
    private Runnable back;
    private String tab = "board";
    private int ink, muted, accent, paper, surface, border, soft, warning, warningSurface, danger, dangerSurface;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        applyPalette();
        boardScopes.addAll(getPreferences(MODE_PRIVATE).getStringSet("boardScopes", new HashSet<>()));
        stOnly = getPreferences(MODE_PRIVATE).getBoolean("stOnly", false);
        groups = new GroupsScreen(this, getPreferences(MODE_PRIVATE));
        try { liveResults = new JSONObject(getPreferences(MODE_PRIVATE).getString("ratings", "{}")); }
        catch (org.json.JSONException ignored) { liveResults = new JSONObject(); }
        layout("正在读取离线档案");
        new Thread(this::loadArchive, "valuecompass-archive").start();
    }

    private void applyPalette() {
        boolean dark = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
            == Configuration.UI_MODE_NIGHT_YES;
        ink = dark ? 0xffedf4fa : 0xff172539;
        muted = dark ? 0xffadbed0 : 0xff4c5f76;
        accent = dark ? HERO_ACCENT : 0xff00675e;
        paper = dark ? 0xff111923 : 0xffeef2f6;
        surface = dark ? 0xff17222f : Color.WHITE;
        border = dark ? 0xff35495f : 0xffd7e0ea;
        soft = dark ? 0xff1f3c3b : 0xffe0f0ed;
        warning = dark ? 0xfff4ce89 : 0xff70490b;
        warningSurface = dark ? 0xff3c3020 : 0xfffff2d5;
        danger = dark ? 0xffffb4ab : 0xff8c2923;
        dangerSurface = dark ? 0xff492825 : 0xffffe7e4;
        getWindow().setStatusBarColor(surface);
        getWindow().setNavigationBarColor(surface);
        getWindow().getDecorView().setSystemUiVisibility(dark ? 0 : View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
            | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
    }

    private void loadArchive() {
        try (InputStream input = getAssets().open("snapshot.json");
             ByteArrayOutputStream buffer = new ByteArrayOutputStream()) {
            byte[] bytes = new byte[16384];
            for (int read; (read = input.read(bytes)) != -1;) {
                buffer.write(bytes, 0, read);
            }
            JSONObject archive = new JSONObject(new String(buffer.toByteArray(), StandardCharsets.UTF_8));
            if (archive.getInt("schema") != 2) {
                throw new IllegalArgumentException("Unsupported archive");
            }
            JSONObject views = archive.getJSONObject("endpoints");
            JSONArray directory = archive.getJSONArray("directory");
            JSONObject info = archive.getJSONObject("metadata");
            JSONObject board = views.getJSONObject("/market-pe");
            List<JSONObject> sorted = objects(board.optJSONArray("entries"));
            sorted.sort(java.util.Comparator
                .comparingDouble((JSONObject row) -> row.optDouble("score", -1)).reversed()
                .thenComparing(row -> row.optString("security")));
            Map<String, JSONObject> byIdentity = new HashMap<>();
            for (JSONObject item : objects(directory)) byIdentity.put(item.getString("id"), item);
            Map<String, JSONObject> byScore = new HashMap<>();
            for (JSONObject item : sorted) byScore.put(item.getString("security"), item);
            JSONObject cached = PickSync.load(this, info.optString("quote_trade_day"));
            String[] pair = PickSync.restore(this);
            runOnUiThread(() -> {
                if (isFinishing() || isDestroyed()) return;
                synced = cached;
                if (pair != null) {
                    serverUrl = pair[0];
                    serverToken = pair[1];
                    syncState = "已记住配对 · 仅同步同花顺";
                } else if (cached != null) syncState = "未配对 · 显示上次同步";
                endpoints = views;
                companies = directory;
                metadata = info;
                market = board;
                ranked = sorted;
                this.directory.putAll(byIdentity);
                marketRows.putAll(byScore);
                tradeDate = info.optString("quote_trade_day");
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
        layout(title, false);
    }

    private void layout(String title, boolean compactBack) {
        View focused = getCurrentFocus();
        if (focused instanceof EditText) {
            getSystemService(InputMethodManager.class).hideSoftInputFromWindow(focused.getWindowToken(), 0);
        }
        LinearLayout root = column();
        root.setBackgroundColor(surface);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(bars.left, 0, bars.right, bars.bottom);
                headerInset(view, bars.top);
                return WindowInsets.CONSUMED;
            });
        }
        LinearLayout header = column();
        header.setPadding(dp(16), dp(10), dp(16), dp(8));
        header.setBackgroundColor(surface);
        LinearLayout brand = new LinearLayout(this);
        brand.setGravity(Gravity.CENTER_VERTICAL);
        ImageView mark = new ImageView(this);
        mark.setImageResource(R.drawable.compass_mark);
        LinearLayout.LayoutParams iconSize = new LinearLayout.LayoutParams(dp(32), dp(32));
        iconSize.setMargins(0, 0, dp(9), 0);
        brand.addView(mark, iconSize);
        LinearLayout brandName = column();
        brandName.addView(text("价值罗盘", 18, ink, true));
        brandName.addView(text("VALUECOMPASS", 10, muted, true));
        brand.addView(brandName);
        if (compactBack && back != null) {
            brandName.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1));
            Button goBack = compactButton("返回列表", false);
            goBack.setOnClickListener(view -> back.run());
            brand.addView(goBack, new LinearLayout.LayoutParams(dp(92), -2));
        }
        header.addView(brand);
        root.addView(header);
        divider(root);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(paper);
        body = column();
        body.setPadding(dp(16), dp(14), dp(16), dp(30));
        scroll.addView(body);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        if (endpoints != null) {
            divider(root);
            LinearLayout nav = new LinearLayout(this);
            nav.setPadding(dp(8), dp(4), dp(8), dp(4));
            nav.addView(tabButton("价值榜", "board", R.drawable.nav_board, this::showBoard), navWidth());
            nav.addView(tabButton("选股", "picks", R.drawable.nav_picks, this::enterPicks), navWidth());
            nav.addView(tabButton("公司数据", "companies", R.drawable.nav_companies, this::showCompanies), navWidth());
            nav.addView(tabButton("分组", "groups", R.drawable.nav_groups, groups::show), navWidth());
            nav.addView(tabButton("已存评测", "ratings", R.drawable.nav_ratings, this::showRatings), navWidth());
            root.addView(nav);
        }
        setContentView(root);
        if (!compactBack && back != null) action(body, "返回列表", back);
        TextView heading = text(title, 25, ink, true);
        if (android.os.Build.VERSION.SDK_INT >= 28) heading.setAccessibilityHeading(true);
        body.addView(heading);
    }

    private void headerInset(View root, int top) {
        View header = ((LinearLayout) root).getChildAt(0);
        header.setPadding(dp(16), top + dp(10), dp(16), dp(8));
    }

    private int pickIndex;

    private void enterPicks() {
        if (!serverUrl.isEmpty() && !syncing && (checked == 0 || android.os.SystemClock.elapsedRealtime() - checked > 900000))
            refreshPicks();
        else showPicks();
    }

    private void refreshPicks() {
        if (syncing) return;
        if (serverUrl.isEmpty()) { connectionSettings(); return; }
        String origin = serverUrl, secret = serverToken;
        syncing = true;
        checked = android.os.SystemClock.elapsedRealtime();
        syncState = "正在检查同花顺收盘选股…";
        showPicks();
        new Thread(() -> {
            JSONObject result = null;
            String message;
            try {
                JSONObject data = MobileResearch.selections(origin, secret);
                boolean saved = PickSync.save(this, data, tradeDate);
                result = PickSync.load(this, tradeDate);
                message = saved ? "同花顺收盘选股已同步" : "暂无更新 · 保留上次结果";
            } catch (MobileResearch.Failure error) {
                message = error.getMessage().contains("配对密钥") ? "配对失效 · 保留上次结果" : "暂无可用同花顺更新 · 保留上次结果";
            } catch (Exception error) {
                message = "网络或档案校验失败 · 保留上次结果";
            }
            JSONObject fresh = result;
            String state = message;
            runOnUiThread(() -> {
                if (isDestroyed() || isFinishing()) return;
                syncing = false;
                if (fresh != null) synced = fresh;
                syncState = state;
                if ("picks".equals(tab) && back == null) showPicks();
            });
        }, "pick-sync").start();
    }

    private void showPicks() {
        tab = "picks";
        back = null;
        layout("推荐选股");
        JSONObject market = synced == null ? this.market : synced;
        JSONObject selection = synced == null ? endpoints.optJSONObject("/selection") : synced.optJSONObject("selection");
        if (selection == null || !value(market, "id").equals(value(selection, "board_id"))) {
            note("当前档案没有匹配的选股结果。");
            return;
        }
        List<JSONObject> groups = objects(selection.optJSONArray("groups"));
        if (groups.isEmpty()) {
            note("本期没有可用策略。");
            return;
        }
        note(value(market, "trade_day") + "  ·  " + ResearchDisplay.source(market.optJSONObject("captures"))
            + (synced == null ? "  ·  离线档案" : "  ·  收盘选股"));
        LinearLayout controls = new LinearLayout(this);
        Button refresh = compactButton("刷新", false);
        refresh.setOnClickListener(v -> refreshPicks());
        refresh.setEnabled(!syncing);
        Button connect = compactButton("配对", false);
        connect.setOnClickListener(v -> connectionSettings());
        connect.setEnabled(!syncing);
        Button history = compactButton("复盘", false);
        history.setOnClickListener(v -> new AlertDialog.Builder(this).setTitle("入选变化与历史")
            .setMessage(PickSync.review(synced, pickIndex)).setPositiveButton("关闭", null).show());
        for (Button button : new Button[]{refresh, history, connect}) controls.addView(button, navWidth());
        body.addView(controls, rowSpacing());
        note(syncState);
        LinearLayout tabs = new LinearLayout(this);
        for (int i = 0; i < groups.size(); i++) {
            int index = i;
            Button choice = compactButton(value(groups.get(i), "label"), i == pickIndex);
            choice.setOnClickListener(v -> {
                pickIndex = index;
                showPicks();
            });
            tabs.addView(choice, navWidth());
        }
        body.addView(tabs, rowSpacing());
        JSONObject group = groups.get(pickIndex);
        LinearLayout intro = column();
        intro.setBackground(shape(HERO, HERO, 14));
        pad(intro, 14);
        intro.addView(text(value(group, "title") + "  ·  " + value(group, "duration"), 18, Color.WHITE, true));
        intro.addView(text(value(group, "rule"), 14, HERO_MUTED, false));
        String scope = pickIndex == 0 ? (synced == null ? value(metadata, "company_archives") + " 家详评档案" : value(market, "archives") + " 家利润表档案")
            : value(market, "ranked") + " 只可比股票";
        intro.addView(text(scope + "  ·  符合 " + value(group, "matched") + " 只", 13, HERO_ACCENT, true));
        body.addView(intro, rowSpacing());
        note("每个行业取 1 只，最多 5 只。周期仅供跟踪，不代表买入指令。");
        List<JSONObject> picks = objects(group.optJSONArray("picks"));
        if (!group.optBoolean("available", true)) note("缺少同日同源盘中报价，短期策略暂停。");
        else if (picks.isEmpty()) note("本期缺少可比数据或未达到条件，暂不推荐。");
        for (JSONObject pick : picks) {
            String code = value(pick, "security");
            JSONObject row = synced == null ? marketRows.get(code) : market.optJSONObject("rows").optJSONObject(code);
            if (row == null) continue;
            String change = !pick.has("new") ? "" : pick.optBoolean("new") ? " · 新入选" : " · 连续 " + pick.optInt("streak") + " 期";
            rowCard(body, value(row, "name"), code + "  ·  " + value(row, "industry") + change,
                value(pick, "badge"), () -> showPickDetail(group, pick, row, market));
        }
        pickRisk(group);
        action(body, "自定义条件选股 · 价值榜离线档案", () -> localScreen(null, this::showPicks));
        note("规则筛选尚未经过收益回测。交易状态、公告及最新价格需另行核实。");
    }

    private void pickRisk(JSONObject group) {
        TextView risk = text("复核重点  ·  " + value(group, "warning"), 14, warning, false);
        risk.setBackground(shape(warningSurface, warningSurface, 10));
        pad(risk, 12);
        body.addView(risk, rowSpacing());
    }

    private void showPickDetail(JSONObject group, JSONObject pick, JSONObject row, JSONObject board) {
        back = this::showPicks;
        layout(value(row, "name") + " · " + value(group, "title"), true);
        note("跟踪周期  " + value(group, "duration") + "  ·  " + value(board, "trade_day"));
        LinearLayout why = column();
        why.setBackground(shape(soft, soft, 12));
        pad(why, 14);
        why.addView(text("入选理由", 15, accent, true));
        why.addView(text(value(pick, "why"), 15, ink, false));
        body.addView(why, rowSpacing());
        pickRisk(group);
        researchReason(row, board);
        JSONObject company = directory.get(value(row, "security"));
        if (company != null) action(body, "查看离线公司档案 · " + tradeDate, () -> showCompany(company));
    }

    void localScreen(JSONObject group, Runnable previous) {
        back = previous;
        layout("条件选股", true);
        String scope = group == null ? (boardScopes.isEmpty() ? "全市场" : android.text.TextUtils.join("、", boardScopes))
            : group.optString("name");
        note(scope + " · " + tradeDate + " · " + ResearchDisplay.source(market.optJSONObject("captures")));
        if (group == null && stOnly) {
            note("ST 仅供风险观察，请返回筛选范围取消「仅看 ST」。");
            return;
        }
        note("财报期 " + value(market, "period") + " · 条件同时满足，留空不限");
        String[] defaults = {"700", "70", "60", "", "", "10"};
        EditText[] inputs = new EditText[6];
        LinearLayout presets = new LinearLayout(this);
        String[][] templates = {defaults, {"", "80", "", "10", "10", "10"},
            {"", "70", "80", "", "", "10"}, {"", "", "", "", "", "20"}};
        String[] titles = {"均衡", "盈利", "低估值", "清空"};
        for (int i = 0; i < titles.length; i++) {
            final int preset = i;
            Button button = compactButton(titles[i], false);
            button.setOnClickListener(v -> {
                for (int j = 0; j < inputs.length; j++) inputs[j].setText(templates[preset][j]);
            });
            presets.addView(button, navWidth());
        }
        body.addView(presets, rowSpacing());
        for (int i = 0; i < inputs.length; i += 2) {
            LinearLayout pair = new LinearLayout(this);
            for (int j = i; j <= i + 1; j++) {
                LinearLayout field = column();
                field.setPadding(dp(3), 0, dp(3), 0);
                field.addView(text(LocalResearch.LABELS[j], 14, ink, true));
                EditText input = inputs[j] = new EditText(this);
                input.setSingleLine(true);
                input.setInputType(InputType.TYPE_CLASS_NUMBER | (j == 5 ? 0 : InputType.TYPE_NUMBER_FLAG_DECIMAL));
                input.setHint(j == 5 ? "1–100" : "不限");
                input.setText(getPreferences(MODE_PRIVATE).getString("localFilter" + j, defaults[j]));
                addInput(field, input);
                pair.addView(field, navWidth());
            }
            body.addView(pair);
        }
        android.widget.CheckBox distinct = new android.widget.CheckBox(this);
        distinct.setText("每个行业只保留最高分");
        distinct.setTextColor(ink);
        distinct.setMinimumHeight(dp(48));
        distinct.setChecked(getPreferences(MODE_PRIVATE).getBoolean("localDistinct", true));
        body.addView(distinct);
        TextView error = text("", 14, warning, false);
        error.setVisibility(View.GONE);
        body.addView(error);
        action(body, "按研究分筛选", () -> {
            String[] values = new String[inputs.length];
            for (int i = 0; i < values.length; i++) values[i] = inputs[i].getText().toString();
            try {
                LocalResearch rules = new LocalResearch(values);
                android.content.SharedPreferences.Editor editor = getPreferences(MODE_PRIVATE).edit();
                for (int i = 0; i < values.length; i++) editor.putString("localFilter" + i, values[i]);
                editor.putBoolean("localDistinct", distinct.isChecked()).apply();
                localMatches(group, scope, rules, values, distinct.isChecked(), previous);
            } catch (IllegalArgumentException bad) {
                error.setText(bad.getMessage());
                error.setVisibility(View.VISIBLE);
            }
        });
        note("研究分上限 1000，分位上限 100。只筛已评分股票，排除 ST 和已知否决项。预设仅用于研究，未验证收益。");
    }

    private void localMatches(JSONObject group, String scope, LocalResearch rules, String[] values,
                              boolean distinct, Runnable previous) {
        back = () -> localScreen(group, previous);
        layout("筛选结果", true);
        Set<String> ids = new HashSet<>(), industries = new HashSet<>();
        if (group != null) {
            JSONArray symbols = group.optJSONArray("symbols");
            for (int i = 0; i < symbols.length(); i++) ids.add(symbols.optString(i));
        }
        List<JSONObject> results = new ArrayList<>();
        int covered = 0, matched = 0;
        for (JSONObject row : ranked) {
            String id = row.optString("security");
            JSONObject company = directory.get(id);
            if (group == null ? !inScope(company) : !ids.contains(id)) continue;
            covered++;
            if (!rules.eligible(row, company, endpoints.optJSONObject("/ratings/" + company.optString("rating_id")))) continue;
            matched++;
            if (distinct && !industries.add(row.optString("industry"))) continue;
            if (results.size() < rules.limit) results.add(row);
        }
        note(scope + " · " + tradeDate + " · " + ResearchDisplay.source(market.optJSONObject("captures")));
        note("已评分 " + covered + (group == null ? "" : "/" + ids.size()) + " · 符合 " + matched + " · 展示 " + results.size());
        List<String> filters = new ArrayList<>();
        for (int i = 0; i < 5; i++) if (!values[i].isEmpty()) filters.add(LocalResearch.LABELS[i] + values[i]);
        if (distinct) filters.add("每行业 1 只");
        if (!filters.isEmpty()) note(android.text.TextUtils.join(" · ", filters));
        if (!results.isEmpty()) {
            JSONArray symbols = new JSONArray();
            for (JSONObject row : results) symbols.put(row.optString("security"));
            action(body, "保存展示名单到分组", () -> groups.saveSelection(symbols, tradeDate, () -> { tab = group == null ? "board" : "groups"; localMatches(group, scope, rules, values, distinct, previous); }));
        }
        note("按原研究分降序 · 点击查看证据，未覆盖全部风险");
        listPage(results, (row, position) -> {
            String id = row.optString("security");
            rowCard(body, position + "  " + row.optString("name"), id + " · " + row.optString("industry")
                + "\n质量 " + value(row, "quality_percentile") + " · 低市盈率 " + value(row, "value_percentile"),
                value(row, "score") + " 分", () -> showQuickRating(directory.get(id), row,
                    () -> localMatches(group, scope, rules, values, distinct, previous)));
        }, 0, body);
    }

    private void showBoard() {
        tab = "board";
        back = null;
        layout("价值榜");
        showMarketSummary();
        String scope = boardScopes.isEmpty() ? "全市场" : android.text.TextUtils.join("、", boardScopes);
        LinearLayout tools = new LinearLayout(this);
        Button range = compactButton("筛选 · " + scope + (stOnly ? " · 仅 ST" : ""), false);
        range.setOnClickListener(v -> filters());
        tools.addView(range, navWidth());
        Button screen = compactButton("条件选股", false);
        screen.setOnClickListener(v -> localScreen(null, this::showBoard));
        tools.addView(screen, navWidth());
        body.addView(tools, rowSpacing());
        List<JSONObject> scored = new ArrayList<>();
        List<JSONObject> pending = new ArrayList<>();
        for (JSONObject row : ranked) {
            JSONObject company = directory.get(row.optString("security"));
            if (!stOnly && inScope(company)) scored.add(company);
        }
        for (JSONObject company : objects(companies)) {
            if (inScope(company) && (!stOnly || company.optBoolean("st"))
                && !marketRows.containsKey(company.optString("id"))) pending.add(company);
        }
        if (stOnly) note("ST 风险观察 · " + pending.size() + " 只 · 未纳入价值榜评分");
        else note("研究分 / 1000 · 按研究优先级排序，不代表买入建议");
        LinearLayout options = new LinearLayout(this);
        addScopeButton(options, "全部", scored.size() + pending.size());
        addScopeButton(options, "已评分", scored.size());
        addScopeButton(options, "未评分", pending.size());
        body.addView(options, rowSpacing());
        List<JSONObject> matches = new ArrayList<>();
        if (!boardView.equals("未评分")) matches.addAll(scored);
        if (!boardView.equals("已评分")) matches.addAll(pending);
        if (matches.isEmpty()) {
            note("当前范围暂无记录，请切换筛选条件。");
            return;
        }
        int last = (matches.size() - 1) / PAGE_SIZE;
        boardPage = Math.min(boardPage, last);
        int start = boardPage * PAGE_SIZE;
        int end = Math.min(start + PAGE_SIZE, matches.size());
        note("第 " + (start + 1) + "–" + end + " 只 · 共 " + matches.size() + " 只 · 按全市场名次");
        for (int i = start; i < end; i++) {
            JSONObject company = matches.get(i);
            String id = value(company, "id");
            JSONObject row = marketRows.get(id);
            if (row != null) {
                rowCard(body, value(row, "rank") + "  " + value(row, "name"),
                    id + " · " + value(row, "industry"), value(row, "score") + " 分",
                    () -> showMarketDetail(row));
            } else {
                rowCard(body, value(company, "name"), id + " · " + marketName(company), "未评分",
                    () -> showUnscored(company));
            }
        }
        if (last > 0) {
            LinearLayout pages = new LinearLayout(this);
            addPageButton(pages, "首页", 0, last);
            addPageButton(pages, "上一页", boardPage - 1, last);
            addPageButton(pages, "下一页", boardPage + 1, last);
            addPageButton(pages, "末页", last, last);
            body.addView(pages, rowSpacing());
        }
    }

    private void addScopeButton(LinearLayout bar, String label, int count) {
        Button option = compactButton(label + "\n" + count, boardView.equals(label));
        option.setOnClickListener(view -> {
            boardView = label;
            boardPage = 0;
            showBoard();
        });
        bar.addView(option, navWidth());
    }

    private void addPageButton(LinearLayout bar, String label, int page, int last) {
        Button button = compactButton(label, false);
        button.setEnabled(page >= 0 && page <= last && page != boardPage);
        if (!button.isEnabled()) button.setAlpha(0.45f);
        button.setOnClickListener(view -> {
            boardPage = page;
            showBoard();
        });
        bar.addView(button, navWidth());
    }

    private Button compactButton(String label, boolean selected) {
        Button button = new Button(this, null, android.R.attr.borderlessButtonStyle);
        button.setText(label);
        button.setTextSize(14);
        button.setMinWidth(0);
        button.setMinimumHeight(dp(48));
        button.setPadding(dp(2), dp(6), dp(2), dp(6));
        button.setTextColor(selected ? accent : ink);
        button.setSelected(selected);
        button.setBackground(ripple(shape(selected ? soft : surface, selected ? accent : border, 10)));
        return button;
    }

    private String unscoredReason(JSONObject company) {
        if (company == null) return "当期证券名单未收录";
        String reason = company.optString("unscored_reason", "当期缺少可比输入");
        return company.optBoolean("st") ? "ST 风险警示 · " + reason : reason;
    }

    private void showUnscored(JSONObject company) {
        back = this::showBoard;
        layout(value(company, "name") + " · 未评分");
        note(value(company, "id") + " · " + tradeDate);
        section("未评分原因");
        note(unscoredReason(company));
        note("无可比分数不等于零分。请先核对最新公告和财报。");
        action(body, "打开公司数据", () -> showCompany(company));
    }

    private void showMarketSummary() {
        LinearLayout hero = column();
        pad(hero, 14);
        hero.setBackground(shape(HERO, HERO, 14));
        hero.addView(text("市场研究快照", 13, HERO_ACCENT, true));
        hero.addView(text("沪深京 A 股", 20, Color.WHITE, true));
        hero.addView(text(tradeDate + " · " + ("close".equals(market.optString("mode")) ? "收盘后" : "盘中")
            + " · 财报期 " + value(market, "period"), 13, HERO_MUTED, false));
        LinearLayout stats = new LinearLayout(this);
        stats.setPadding(0, dp(9), 0, 0);
        addMarketStat(stats, "可比候选", market, "ranked");
        addMarketStat(stats, "行情覆盖", market.optJSONObject("captures"), "accepted");
        addMarketStat(stats, "匹配利润", market, "matched_financials");
        hero.addView(stats);
        body.addView(hero, rowSpacing());
    }

    private void addMarketStat(LinearLayout stats, String name, JSONObject source, String key) {
        LinearLayout stat = column();
        stat.addView(text(name, 12, HERO_MUTED, false));
        String amount = source == null || source.isNull(key) ? "暂缺" : String.format(Locale.CHINA, "%,d", source.optInt(key));
        TextView count = text(amount, 21, HERO_ACCENT, true);
        count.setMaxLines(1);
        count.setAutoSizeTextTypeUniformWithConfiguration(11, 21, 1, android.util.TypedValue.COMPLEX_UNIT_SP);
        stat.addView(count);
        stats.addView(stat, navWidth());
    }

    private boolean inScope(JSONObject company) {
        if (boardScopes.isEmpty()) return true;
        if (company == null) return false;
        return boardScopes.contains(marketName(company))
            || (boardScopes.contains(SCOPES[0]) && company.optBoolean("sse_composite"));
    }

    private String marketName(JSONObject company) {
        String id = value(company, "id");
        if (id.startsWith("BJ.")) return SCOPES[5];
        if (id.startsWith("SH.688") || id.startsWith("SH.689")) return SCOPES[3];
        if (id.startsWith("SZ.30")) return SCOPES[4];
        if (id.startsWith("SH.")) return SCOPES[1];
        return SCOPES[2];
    }

    private void filters() {
        JSONObject index = metadata.optJSONObject("sse_composite");
        boolean verified = index != null && "verified".equals(index.optString("status"));
        List<String> options = new ArrayList<>();
        for (int i = verified ? 0 : 1; i < SCOPES.length; i++) options.add(SCOPES[i]);
        final String st = "仅看 ST";
        options.add(st);
        String[] choices = options.toArray(new String[0]);
        boolean[] selected = new boolean[choices.length];
        for (int i = 0; i < choices.length; i++) {
            selected[i] = st.equals(choices[i]) ? stOnly : boardScopes.contains(choices[i]);
        }
        new AlertDialog.Builder(this).setTitle(verified ? "筛选范围" : "筛选范围 · 上证成分暂缺")
            .setMultiChoiceItems(choices, selected, (dialog, position, enabled) -> selected[position] = enabled)
            .setNegativeButton("取消", null)
            .setNeutralButton("重置", (dialog, which) -> applyFilters(new HashSet<>(), false))
            .setPositiveButton("应用", (dialog, which) -> {
                Set<String> scopes = new HashSet<>();
                for (int i = 0; i < choices.length - 1; i++) if (selected[i]) scopes.add(choices[i]);
                applyFilters(scopes, selected[choices.length - 1]);
            }).show();
    }

    private void applyFilters(Set<String> scopes, boolean st) {
        boardScopes.clear();
        boardScopes.addAll(scopes);
        stOnly = st;
        boardPage = 0;
        boardView = "全部";
        getPreferences(MODE_PRIVATE).edit().putStringSet("boardScopes", scopes).putBoolean("stOnly", st).apply();
        showBoard();
    }

    private interface ListRow { void add(JSONObject row, int position); }

    private void listPage(List<JSONObject> rows, ListRow renderer, int start, LinearLayout target) {
        int end = Math.min(start + PAGE_SIZE, rows.size());
        for (int i = start; i < end; i++) renderer.add(rows.get(i), i + 1);
        if (end < rows.size()) {
            Button[] more = new Button[1];
            more[0] = action(target, "显示更多 · 剩余 " + (rows.size() - end) + " 只", () -> {
                target.removeView(more[0]);
                listPage(rows, renderer, end, target);
            });
        }
        if (rows.isEmpty()) target.addView(text("这个筛选范围暂无记录。", 15, muted, false));
    }

    private void showMarketDetail(JSONObject row) {
        back = this::showBoard;
        layout(value(row, "name"), true);
        researchReason(row);
        JSONObject company = directory.get(value(row, "security"));
        if (company != null) action(body, "打开公司数据", () -> showCompany(company));
    }

    private void showCompanies() {
        tab = "companies";
        back = null;
        layout("公司数据");
        note(companies.length() + " 只沪深京 A 股 · 名单日 " + metadata.optString("universe_observed_utc").split("T")[0]);
        EditText query = new EditText(this);
        query.setSingleLine(true);
        query.setHint("输入证券代码或公司名称");
        query.setTextSize(16);
        query.setText(searchText);
        styleInput(query);
        android.graphics.drawable.Drawable search = getDrawable(R.drawable.nav_search).mutate();
        search.setTint(muted);
        query.setCompoundDrawablesRelativeWithIntrinsicBounds(search, null, null, null);
        query.setCompoundDrawablePadding(dp(9));
        body.addView(query, rowSpacing());
        action(body, serverUrl.isEmpty() ? "连接研究服务" : "研究服务已配对", this::connectionSettings);
        LinearLayout results = column();
        if (!serverUrl.isEmpty()) {
            action(body, "查询服务端最新名单", () -> searchLive(query, results));
        }
        body.addView(results);
        body.setFocusableInTouchMode(true);
        body.requestFocus();
        listCompanies(results, searchText.trim().toUpperCase(Locale.ROOT), false);
        query.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence text, int start, int count, int after) {}
            public void onTextChanged(CharSequence text, int start, int before, int count) {
                searchText = text.toString();
                listCompanies(results, searchText.trim().toUpperCase(Locale.ROOT), false);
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
        List<JSONObject> matches = new ArrayList<>();
        for (JSONObject company : objects(companies)) {
            String name = value(company, "name");
            String id = value(company, "id");
            if ((ratings || query.isEmpty()) && company.isNull("rating_id") && !liveResults.has(id)) continue;
            if (!(name.contains(query) || id.contains(query))) continue;
            matches.add(company);
        }
        if (ratings) {
            for (Iterator<String> ids = liveResults.keys(); ids.hasNext();) {
                String id = ids.next();
                JSONObject stored = liveResults.optJSONObject(id);
                JSONObject company = stored == null ? null : stored.optJSONObject("company");
                if (!directory.containsKey(id) && company != null) matches.add(company);
            }
        }
        if (!query.isEmpty()) {
            matches.sort(java.util.Comparator
                .comparing((JSONObject row) -> !query.equals(row.optString("code")) && !query.equals(row.optString("id")))
                .thenComparing(row -> row.optString("id")));
        }
        if (matches.isEmpty()) {
            target.addView(text("证券档案中没有匹配的公司。", 15, muted, false));
            return;
        }
        listPage(matches, (company, position) -> rowCard(target, value(company, "name"),
            value(company, "id") + " · " + marketName(company),
            company.optBoolean("st") ? "ST" : "", ratings ? () -> showRating(company, this::showRatings)
                : () -> showCompany(company)), 0, target);
    }

    private void searchLive(EditText query, LinearLayout results) {
        String keyword = query.getText().toString().trim();
        if (keyword.isEmpty() || keyword.length() > 60) {
            query.setError("请输入证券代码或公司名称");
            return;
        }
        String origin = serverUrl;
        String token = serverToken;
        LinearLayout requestView = body;
        results.removeAllViews();
        results.addView(text("正在查询研究服务…", 15, muted, false));
        new Thread(() -> {
            try {
                JSONObject response = MobileResearch.directory(origin, token, keyword);
                runOnUiThread(() -> {
                    if (isDestroyed() || body != requestView || !keyword.equals(query.getText().toString().trim())) return;
                    results.removeAllViews();
                    results.addView(text("名单日期 " + response.optString("observed_utc").split("T")[0], 14, muted, false));
                    listPage(objects(response.optJSONArray("matches")), (company, position) ->
                        rowCard(results, value(company, "name"), value(company, "id") + " · " + marketName(company),
                            company.optBoolean("st") ? "ST" : "", () -> showCompany(company)), 0, results);
                });
            } catch (Exception problem) {
                runOnUiThread(() -> {
                    if (isDestroyed() || body != requestView || !keyword.equals(query.getText().toString().trim())) return;
                    listCompanies(results, keyword.toUpperCase(Locale.ROOT), false);
                    results.addView(text(problem instanceof MobileResearch.Failure ? problem.getMessage()
                        : "无法查询最新名单，已显示本机档案。", 14, muted, false));
                });
            }
        }, "valuecompass-directory").start();
    }

    void connectionSettings() {
        LinearLayout form = column();
        form.setPadding(dp(24), dp(4), dp(24), dp(6));
        form.addView(text("输入你自己的 HTTPS 研究服务地址及配对密钥。", 15, muted, false));
        EditText address = new EditText(this);
        address.setSingleLine(true);
        address.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        address.setHint("https://research.example.com");
        address.setText(serverUrl);
        form.addView(address);
        EditText token = new EditText(this);
        token.setSingleLine(true);
        token.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        token.setHint("配对密钥");

        form.addView(token);
        android.widget.CheckBox remember = new android.widget.CheckBox(this);
        remember.setText("加密记住配对，进入选股时自动检查");
        form.addView(remember);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("研究服务")
            .setView(form).setNegativeButton("取消", null).setNeutralButton("解除", (d, which) -> {
                PickSync.forget(this);
                serverUrl = serverToken = "";
                syncState = "已解除配对 · 保留上次结果";
                if ("picks".equals(tab)) showPicks();
                else if ("groups".equals(tab)) groups.show();
                else showCompanies();
            }).setPositiveButton("配对", null).create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(button -> {
            String secret = token.getText().toString().trim();
            try {
                if (secret.isEmpty() || secret.length() > 512 || !secret.matches("[!-~]+")) {
                    token.setError("请输入有效的配对密钥");
                    return;
                }
                serverUrl = MobileResearch.origin(address.getText().toString());
                serverToken = secret;
                checked = 0;
                PickSync.forget(this);
                if (remember.isChecked()) {
                    try { PickSync.remember(this, serverUrl, secret); }
                    catch (Exception error) {
                        android.widget.Toast.makeText(this, "加密存储不可用，仅本次连接", android.widget.Toast.LENGTH_LONG).show();
                    }
                }
                dialog.dismiss();
                if ("picks".equals(tab)) { refreshPicks(); return; }
                if (back != null) back.run();
                else if ("groups".equals(tab)) groups.show();
                else showCompanies();
            } catch (IllegalArgumentException problem) {
                address.setError("请输入 HTTPS 服务地址，不含路径");
            }
        }));
        dialog.show();
    }

    private void activeRating(JSONObject company) {
        String identity = value(company, "id");
        if (serverUrl.isEmpty()) {
            JSONObject row = marketRows.get(identity);
            if (row != null) {
                showQuickRating(company, row);
            } else {
                back = () -> showCompany(company);
                layout(value(company, "name") + " · 主动评测");
                note(unscoredReason(company));
                action(body, "连接研究服务获取财报", this::connectionSettings);
            }
            return;
        }
        if (ratingInProgress) {
            android.widget.Toast.makeText(this, "已有个股评测正在运行", android.widget.Toast.LENGTH_SHORT).show();
            return;
        }
        ratingInProgress = true;
        final String origin = serverUrl;
        final String token = serverToken;
        back = () -> showCompany(company);
        layout(value(company, "name") + " · 主动评测");
        note("正在获取资料、财报和行情，通常需要几十秒。");
        LinearLayout requestView = body;
        new Thread(() -> {
            try {
                JSONObject result = MobileResearch.rate(origin, token, identity);
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    ratingInProgress = false;
                    try {
                        if (liveResults.length() >= 50 && !liveResults.has(identity)) {
                            liveResults.remove(liveResults.keys().next());
                        }
                        result.put("company", company);
                        liveResults.put(identity, result);
                        getPreferences(MODE_PRIVATE).edit().putString("ratings", liveResults.toString()).apply();
                    } catch (org.json.JSONException impossible) {
                        throw new IllegalStateException(impossible);
                    }
                    if (body == requestView) showRating(company, () -> showCompany(company));
                });
            } catch (Exception failure) {
                runOnUiThread(() -> {
                    ratingInProgress = false;
                    if (isDestroyed() || isFinishing() || body != requestView) return;
                    note(failure instanceof MobileResearch.Failure ? failure.getMessage() : "无法连接研究服务，请检查网络和服务地址。");
                    action(body, "重新评测", () -> activeRating(company));
                });
            }
        }, "valuecompass-live-rating").start();
    }

    private void showQuickRating(JSONObject company, JSONObject row) {
        showQuickRating(company, row, () -> showCompany(company));
    }

    private void showQuickRating(JSONObject company, JSONObject row, Runnable previous) {
        back = previous;
        layout(value(company, "name") + " · 快照初评", true);
        researchReason(row);
        action(body, "连接研究服务获取详细评测", this::connectionSettings);
    }

    private void researchReason(JSONObject row) { researchReason(row, market); }

    private void researchReason(JSONObject row, JSONObject market) {
        String tradeDate = value(market, "trade_day");
        note(value(row, "security") + "  ·  " + value(row, "industry") + "  ·  " + tradeDate);
        LinearLayout summary = column();
        summary.setBackground(shape(HERO, HERO, 14));
        summary.setPadding(dp(16), dp(9), dp(16), dp(12));
        LinearLayout score = new LinearLayout(this);
        score.setGravity(Gravity.CENTER_VERTICAL);
        score.addView(text("快照研究分", 13, HERO_MUTED, true), navWidth());
        score.addView(text("全榜第 " + value(row, "rank") + " 名", 14, HERO_ACCENT, true));
        summary.addView(score);
        TextView points = text(value(row, "score") + " / 1000", 27, Color.WHITE, true);
        android.text.SpannableString styled = new android.text.SpannableString(points.getText());
        styled.setSpan(new android.text.style.RelativeSizeSpan(0.55f),
            styled.toString().indexOf(" /"), styled.length(), 0);
        points.setText(styled);
        summary.addView(points);
        summary.addView(text("仅供研究排序，不代表买入建议", 13, HERO_MUTED, false));
        body.addView(summary, rowSpacing());

        TextView heading = text("入榜原因", 18, ink, true);
        heading.setPadding(0, dp(8), 0, dp(2));
        body.addView(heading);
        body.addView(text(value(row, "reason"), 15, ink, false));
        dimension("财务质量", "60%", row, "quality_percentile", "peer_count",
            "净资产收益率", ResearchDisplay.number(row, "roe", "%"),
            "净利率", ResearchDisplay.number(row, "net_margin", "%"));
        dimension("低市盈率", "40%", row, "value_percentile", "valuation_peers",
            "市盈率 TTM", ResearchDisplay.number(row, "pe_ttm", " 倍"),
            "每股经营现金流", ResearchDisplay.number(row, "operating_cash_per_share", " 元"));
        LinearLayout facts = column();
        facts.setBackground(card());
        facts.setPadding(dp(14), dp(9), dp(14), dp(9));
        LinearLayout amounts = new LinearLayout(this);
        metric(amounts, "总市值", ResearchDisplay.money(row, "market_cap_cny"));
        metric(amounts, "归母净利 TTM", ResearchDisplay.money(row, "net_income_ttm_cny"));
        facts.addView(amounts);
        divider(facts);
        facts.addView(text("报告期  " + value(market, "period") + "    披露  " + value(row, "disclosed"), 13, muted, false));
        JSONObject capture = market.optJSONObject("captures");
        String source = ResearchDisplay.source(capture);
        String timestamp = capture != null && "day".equals(capture.optString("precision"))
            ? tradeDate + " 收盘日线" : ResearchDisplay.time(row);
        facts.addView(text("行情  " + source + "  ·  " + timestamp, 13, muted, false));
        if (capture != null && "close_cny_times_total_shares".equals(capture.optString("capital_method"))) {
            facts.addView(text("市值按收盘价 × 总股本估算", 13, muted, false));
        }
        String financial = value(market.optJSONArray("earnings") == null ? null :
            market.optJSONArray("earnings").optJSONObject(0), "source");
        if (financial.startsWith("akshare:stock_lrb_em")) {
            facts.addView(text("财报  东方财富（AKShare）", 13, muted, false));
        }
        body.addView(facts, rowSpacing());
        note("同行样本越小，极端分位越向中间收敛。初筛未覆盖全部风险。");
        addEvidence(row, market);
    }

    private void dimension(String title, String weight, JSONObject row, String key, String peers,
                           String labelA, String valueA, String labelB, String valueB) {
        LinearLayout panel = column();
        panel.setPadding(dp(14), dp(8), dp(14), dp(10));
        panel.setBackground(card());
        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        titleRow.addView(text(title + "  " + weight, 16, ink, true), navWidth());
        double p = row.optDouble(key, Double.NaN);
        boolean valid = p >= 0 && p <= 100;
        titleRow.addView(text(valid ? trim(BigDecimal.valueOf(p)) + " 分位" : "暂缺", 16, accent, true));
        panel.addView(titleRow);
        if (valid) {
            LinearLayout track = new LinearLayout(this);
            track.setBackground(shape(border, border, 3));
            track.setWeightSum(100);
            View fill = new View(this);
            fill.setBackground(shape(accent, accent, 3));
            track.addView(fill, new LinearLayout.LayoutParams(0, -1, (float) p));
            LinearLayout.LayoutParams bar = new LinearLayout.LayoutParams(-1, dp(5));
            bar.setMargins(0, dp(5), 0, dp(4));
            panel.addView(track, bar);
        }
        panel.addView(text("可比同行  " + value(row, peers) + " 家", 12, muted, false));
        LinearLayout cells = new LinearLayout(this);
        metric(cells, labelA, valueA);
        metric(cells, labelB, valueB);
        panel.addView(cells);
        body.addView(panel, rowSpacing());
    }

    private void metric(LinearLayout parent, String label, String shown) {
        LinearLayout pair = column();
        pair.addView(text(label, 13, muted, false));
        TextView value = text(shown, 17, ink, true);
        value.setPadding(0, 0, dp(4), dp(4));
        pair.addView(value);
        parent.addView(pair, navWidth());
    }

    private void addEvidence(JSONObject row, JSONObject market) {
        LinearLayout details = column();
        details.setVisibility(View.GONE);
        details.setBackground(card());
        pad(details, 14);
        String expand = "展开计算依据与原始来源";
        Button toggle = action(body, expand, null);
        toggle.setOnClickListener(v -> {
            boolean opening = details.getVisibility() != View.VISIBLE;
            toggle.setText(opening ? "收起计算依据与原始来源" : expand);
            details.setVisibility(opening ? View.VISIBLE : View.GONE);
        });
        details.addView(text("市盈率 = 总市值 ÷ 近四季归母净利", 15, ink, true));
        details.addView(text("总市值  " + amount(row, "market_cap_cny", "CNY"), 14, muted, false));
        details.addView(text("归母净利 TTM  " + amount(row, "net_income_ttm_cny", "CNY"), 14, muted, false));
        details.addView(text("每股经营现金流仅供核查，不计入低市盈率分位。", 13, muted, false));
        List<JSONObject> periods = objects(market.optJSONArray("earnings"));
        List<JSONObject> inputs = objects(row.optJSONArray("earnings_inputs"));
        Set<String> sources = new java.util.LinkedHashSet<>();
        if (periods.size() == 3) {
            details.addView(text("当期累计 ＋ 上年全年 − 上年同期累计", 14, ink, true));
        }
        for (int i = 0; i < periods.size(); i++) {
            JSONObject period = periods.get(i);
            sources.add(value(period, "source"));
            JSONObject input = i < inputs.size() ? inputs.get(i) : null;
            divider(details);
            details.addView(text(value(period, "period") + "   " +
                amount(input, "parent_net_income_cny", "CNY"), 14, ink, true));
            details.addView(text("披露  " + value(input, "disclosed"), 13, muted, false));
        }
        details.addView(text("原始来源", 15, ink, true));
        details.addView(text(value(market.optJSONObject("captures"), "source"), 13, muted, false));
        for (String source : sources) details.addView(text(source, 13, muted, false));
        body.addView(details, rowSpacing());
    }

    private void showCompany(JSONObject company) {
        tab = "companies";
        back = this::showCompanies;
        String id = value(company, "id");
        String path = "/securities/" + id;
        JSONObject details = endpoints.optJSONObject(path);
        layout(value(company, "name"));
        note(id + " · " + marketName(company) + (company.optBoolean("st") ? " · ST 风险警示" : ""));
        JSONObject profile = details == null ? null : details.optJSONObject("profile");
        if (profile != null) {
            JSONObject values = profile.optJSONObject("values");
            line("行业", value(values, "industry"));
            line("上市日期", value(values, "listed_on"));
            line("主营业务", value(values, "principal_business"));
            note("资料来源：" + value(profile, "source") + " · 入库时间 " + value(profile, "retrieved_utc"));
        }
        action(body, "主动评测", () -> activeRating(company));
        if (marketRows.containsKey(id)) {
            action(body, "查看入榜原因", () -> showQuickRating(company, marketRows.get(id)));
        } else if (directory.containsKey(id)) {
            note("未评分 · " + unscoredReason(company));
        }
        if (!company.isNull("rating_id") || liveResults.has(id)) {
            action(body, "查看已存评测", () -> showRating(company, () -> showCompany(company)));
        }
        JSONObject quality = endpoints.optJSONObject(path + "/quality");
        if (quality != null) {
            section("数据覆盖");
            line("已收录", labels(quality.optJSONArray("datasets_present")));
            line("缺失", labels(quality.optJSONArray("datasets_missing")));
        }
        JSONObject metrics = endpoints.optJSONObject(path + "/metrics");
        if (metrics == null) {
            note("这只股票未内置完整财报。连接研究服务可获取详细评测。");
            return;
        }
        section("财报与指标");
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

    LinearLayout groupsPage(String title, Runnable previous) {
        tab = "groups";
        back = previous;
        layout(title);
        return body;
    }

    boolean isCurrent(LinearLayout page) {
        return !isDestroyed() && !isFinishing() && body == page;
    }

    String researchUrl() { return serverUrl; }

    String researchToken() { return serverToken; }

    String companyName(String code) {
        JSONObject company = directory.get(code);
        return company == null ? code : value(company, "name") + " · " + code;
    }

    double researchScore(String code) {
        JSONObject row = marketRows.get(code);
        return row == null ? -1 : row.optDouble("score", -1);
    }

    void openGroupSecurity(String code, Runnable previous) {
        JSONObject company = directory.get(code);
        JSONObject row = marketRows.get(code);
        if (company != null && row != null) {
            showQuickRating(company, row, previous);
        } else {
            groupsPage(companyName(code), previous);
            note(unscoredReason(company));
        }
    }

    void showRemoteGroupRating(String title, JSONObject outcome, Runnable previous) {
        groupsPage(title + " · 评测详情", previous);
        renderRating(outcome.optJSONObject("rating"), outcome.optJSONObject("explanation"), null);
    }

    private void showRating(JSONObject company, Runnable previous) {
        back = previous;
        layout(value(company, "name") + " · 评测详情");
        String path = "/ratings/" + value(company, "rating_id");
        JSONObject live = liveResults.optJSONObject(value(company, "id"));
        JSONObject rating = live == null ? endpoints.optJSONObject(path) : live.optJSONObject("rating");
        JSONObject summary = live == null ? endpoints.optJSONObject(path + "/explanation") : live.optJSONObject("explanation");
        renderRating(rating, summary, live == null ? null : live.optJSONArray("acquisitions"));
    }

    private void renderRating(JSONObject rating, JSONObject summary, JSONArray acquisitions) {
        if (rating == null) return;
        note("评测日期 " + value(rating, "as_of") + " · 规则 " + value(rating, "rules_version"));
        JSONObject groups = rating.optJSONObject("groups");
        body.addView(scoreCard("综合评分", detailedScore(rating, "overall"),
            "置信状态 · " + label(value(rating, "confidence")), true), rowSpacing());
        LinearLayout dimensions = new LinearLayout(this);
        for (String dimension : new String[]{"quality", "valuation"}) {
            JSONObject group = groups == null ? null : groups.optJSONObject(dimension);
            LinearLayout.LayoutParams size = navWidth();
            if ("quality".equals(dimension)) size.setMarginEnd(dp(8));
            dimensions.addView(scoreCard("quality".equals(dimension) ? "企业质量" : "估值水平",
                detailedScore(group, "score"), "覆盖 " + amount(group, "coverage", "ratio"), false), size);
        }
        body.addView(dimensions, rowSpacing());
        note("财报期 " + value(rating, "annual_period") + " · 行情日 " + value(rating, "valuation_date"));
        section("风险提示");
        List<JSONObject> risks = objects(rating.optJSONArray("risks"));
        if (risks.isEmpty()) note("此快照没有记录风险提示。");
        for (JSONObject risk : risks) {
            boolean veto = "veto".equals(value(risk, "severity"));
            TextView item = text((veto ? "风险否决" : "提示") + " · " + label(value(risk, "code")),
                14, veto ? danger : warning, true);
            pad(item, 12);
            int riskSurface = veto ? dangerSurface : warningSurface;
            item.setBackground(shape(riskSurface, riskSurface, 10));
            body.addView(item, rowSpacing());
        }
        note("详评按企业质量 75%、估值 25% 计算，风险可独立否决。");
        section("研究简评");
        note(summary == null ? "暂缺" : label(value(summary, "assessment")));
        if (acquisitions != null) {
            section("数据获取");
            for (JSONObject acquisition : objects(acquisitions)) {
                line(label(value(acquisition, "dataset")), label(value(acquisition, "status"))
                    + " · " + value(acquisition, "rows") + " 条");
            }
        }
        section("分项依据 · 单项满分 100");
        for (JSONObject factor : objects(rating.optJSONArray("factors"))) {
            String points = value(factor, "points");
            String status = value(factor, "status");
            line(label(value(factor, "metric")), ("—".equals(points) ? label(status) : points + " 分")
                + " · 权重 " + value(factor, "weight") + " · 值 " + amount(factor, "input", value(factor, "unit")));
        }
        List<JSONObject> evidence = objects(rating.optJSONArray("evidence"));
        if (!evidence.isEmpty()) {
            section("证据来源");
            for (JSONObject entry : evidence) {
                note(value(entry, "period") + " · " + value(entry, "source") + " · 披露 " + value(entry, "disclosed"));
            }
        }
    }

    String detailedScore(JSONObject source, String key) {
        if (source == null || source.isNull(key)) return "—";
        return trim(new BigDecimal(source.optString(key)).movePointRight(1));
    }

    private LinearLayout scoreCard(String name, String value, String detail, boolean primary) {
        LinearLayout card = column();
        pad(card, 12);
        card.setBackground(shape(primary ? soft : surface, border, 12));
        card.addView(text(name, 14, muted, true));
        card.addView(text("—".equals(value) ? "暂缺" : value + " / 1000", primary ? 27 : 16, primary ? accent : ink, true));
        card.addView(text(detail, 12, muted, false));
        return card;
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

    void note(String value) { body.addView(text(value, 14, muted, false)); }

    private void line(String name, String value) { body.addView(text(name + "  " + value, 16, ink, false)); }

    private void section(String name) {
        TextView view = text(name, 19, ink, true);
        view.setPadding(0, dp(16), 0, dp(4));
        body.addView(view);
    }

    private LinearLayout.LayoutParams navWidth() {
        return new LinearLayout.LayoutParams(0, -2, 1);
    }

    private Button tabButton(String title, String key, int icon, Runnable click) {
        Button button = new Button(this, null, android.R.attr.borderlessButtonStyle);
        boolean selected = key.equals(tab);
        int color = selected ? accent : muted;
        android.graphics.drawable.Drawable mark = getDrawable(icon).mutate();
        mark.setTint(color);
        button.setCompoundDrawablesRelativeWithIntrinsicBounds(null, mark, null, null);
        button.setCompoundDrawablePadding(dp(3));
        button.setAllCaps(false);
        button.setText(title);
        button.setTextColor(color);
        button.setTextSize(12);
        button.setMinWidth(0);
        button.setMinimumWidth(0);
        button.setMinimumHeight(dp(48));
        button.setPadding(dp(2), dp(5), dp(2), dp(5));
        button.setSelected(selected);
        button.setBackground(ripple(shape(selected ? soft : surface, selected ? soft : surface, 10)));
        if (selected) button.setTypeface(null, Typeface.BOLD);
        if (click != null) button.setOnClickListener(view -> click.run());
        return button;
    }

    private GradientDrawable card() {
        return shape(surface, border, 12);
    }

    private GradientDrawable shape(int fill, int edge, int corner) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setCornerRadius(dp(corner));
        if (fill != edge) shape.setStroke(dp(1), edge);
        return shape;
    }

    private android.graphics.drawable.RippleDrawable ripple(GradientDrawable background) {
        return new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf((accent & 0x00ffffff) | 0x28000000), background, null);
    }

    private void divider(LinearLayout target) {
        View line = new View(this);
        line.setBackgroundColor(border);
        target.addView(line, new LinearLayout.LayoutParams(-1, dp(1)));
    }

    private void pad(View view, int size) {
        int distance = dp(size);
        view.setPadding(distance, distance, distance, distance);
    }

    void styleInput(EditText input) {
        input.setTextColor(ink);
        input.setHintTextColor(muted);
        input.setMinimumHeight(dp(48));
        pad(input, 12);
        android.graphics.drawable.StateListDrawable states = new android.graphics.drawable.StateListDrawable();
        states.addState(new int[]{android.R.attr.state_focused}, shape(surface, accent, 10));
        states.addState(new int[]{}, card());
        input.setBackground(states);
    }

    void addInput(LinearLayout parent, EditText input) {
        styleInput(input);
        parent.addView(input, rowSpacing());
    }

    private LinearLayout.LayoutParams rowSpacing() {
        LinearLayout.LayoutParams spacing = new LinearLayout.LayoutParams(-1, -2);
        spacing.setMargins(0, dp(5), 0, dp(4));
        return spacing;
    }

    private void rowCard(LinearLayout target, String title, String info, String badge, Runnable click) {
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(14), dp(8), dp(14), dp(8));
        row.setMinimumHeight(dp(62));
        row.setBackground(ripple(card()));
        LinearLayout labels = column();
        labels.addView(text(title, 16, ink, true));
        labels.addView(text(info, 13, muted, false));
        row.addView(labels, new LinearLayout.LayoutParams(0, -2, 1));
        if (!badge.isEmpty()) {
            TextView score = text(badge, 16, accent, true);
            score.setPadding(dp(8), dp(3), 0, dp(3));
            row.addView(score);
        }
        row.setContentDescription(title + " · " + info + (badge.isEmpty() ? "" : " · " + badge));
        row.setOnClickListener(view -> click.run());
        row.setFocusable(true);
        target.addView(row, rowSpacing());
    }

    Button action(LinearLayout target, String title, Runnable click) {
        Button button = new Button(this, null, android.R.attr.borderlessButtonStyle);
        button.setBackground(ripple(card()));
        button.setText(title);
        button.setTextSize(16);
        button.setTextColor(accent);
        button.setAllCaps(false);
        button.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        button.setPadding(dp(13), dp(10), dp(10), dp(10));
        button.setMinimumHeight(dp(48));
        if (click != null) button.setOnClickListener(view -> click.run());
        target.addView(button, rowSpacing());
        return button;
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
