package org.valuecompass.research;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import android.util.Base64;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.time.LocalDate;
import java.time.ZoneId;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.spec.GCMParameterSpec;
import org.json.JSONArray;
import org.json.JSONObject;

final class PickSync {
    private static final String KEY = "vc-pair-v1";
    private static final String[] LABELS = {"长期", "价值", "成长", "短期"};

    static void remember(Context app, String origin, String token) throws Exception {
        forget(app);
        KeyGenerator keys = KeyGenerator.getInstance("AES", "AndroidKeyStore");
        keys.init(new KeyGenParameterSpec.Builder(KEY, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes("GCM").setEncryptionPaddings("NoPadding").build());
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, keys.generateKey());
        byte[] secret = cipher.doFinal(new JSONArray().put(origin).put(token).toString().getBytes(StandardCharsets.UTF_8));
        app.getSharedPreferences(KEY, 0).edit()
            .putString("iv", Base64.encodeToString(cipher.getIV(), Base64.NO_WRAP))
            .putString("data", Base64.encodeToString(secret, Base64.NO_WRAP)).apply();
    }

    static void forget(Context app) {
        app.getSharedPreferences(KEY, 0).edit().clear().apply();
    }

    static String[] restore(Context app) {
        android.content.SharedPreferences prefs = app.getSharedPreferences(KEY, 0);
        if (!prefs.contains("data")) return null;
        try {
            KeyStore store = KeyStore.getInstance("AndroidKeyStore");
            store.load(null);
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, store.getKey(KEY, null),
                new GCMParameterSpec(128, Base64.decode(prefs.getString("iv", ""), 0)));
            JSONArray pair = new JSONArray(new String(cipher.doFinal(Base64.decode(prefs.getString("data", ""), 0)),
                StandardCharsets.UTF_8));
            return new String[]{MobileResearch.origin(pair.getString(0)), pair.getString(1)};
        } catch (Exception invalid) { return null; }
    }

    private static AtomicFile cache(Context context) {
        return new AtomicFile(new File(context.getFilesDir(), "picks-v1.json"));
    }

    static synchronized JSONObject load(Context context, String baseline) {
        try {
            JSONObject data = new JSONObject(new String(cache(context).readFully(), StandardCharsets.UTF_8));
            validate(data, baseline);
            return data;
        } catch (Exception missing) { return null; }
    }

    static synchronized boolean save(Context context, JSONObject data, String baseline) throws Exception {
        validate(data, baseline);
        JSONObject prior = load(context, baseline);
        if (prior != null && data.getString("trade_day").compareTo(prior.getString("trade_day")) <= 0) return false;
        AtomicFile file = cache(context);
        FileOutputStream stream = file.startWrite();
        try {
            stream.write(data.toString().getBytes(StandardCharsets.UTF_8));
            file.finishWrite(stream);
            return true;
        } catch (Exception error) {
            file.failWrite(stream);
            throw error;
        }
    }

    static void validate(JSONObject data, String baseline) throws Exception {
        JSONObject capture = data.getJSONObject("captures");
        String source = capture.getString("source");
        LocalDate day = LocalDate.parse(data.getString("trade_day"));
        JSONObject selection = data.getJSONObject("selection");
        JSONArray groups = selection.getJSONArray("groups");
        JSONObject rows = data.getJSONObject("rows");
        if (!(source.equals("ths-export:paired-cny-v1") || source.equals("ifind:date_sequence:close-shares-v1"))
            || !day.isAfter(LocalDate.parse(baseline)) || day.isAfter(LocalDate.now(ZoneId.of("Asia/Shanghai")))
            || capture.getInt("linked") != capture.getInt("requested") || capture.getInt("linked") <= 0
            || !selection.getString("version").equals("research-picks-v1")
            || !data.getString("id").equals(selection.getString("board_id")) || groups.length() != LABELS.length)
            throw new IllegalArgumentException();
        int count = 0;
        for (int i = 0; i < groups.length(); i++) {
            JSONObject group = groups.getJSONObject(i);
            JSONArray picks = group.getJSONArray("picks");
            if (!LABELS[i].equals(group.getString("label")) || picks.length() > 5) throw new IllegalArgumentException();
            for (int j = 0; j < picks.length(); j++) {
                JSONObject pick = picks.getJSONObject(j);
                String id = pick.getString("security");
                JSONObject row = rows.getJSONObject(id);
                double score = row.getDouble("score");
                if (!id.equals(row.getString("security")) || !Double.isFinite(score) || score < 0 || score > 1000
                    || pick.getString("why").isEmpty() || row.getString("name").isEmpty()) throw new IllegalArgumentException();
                count++;
            }
        }
        if (count == 0) throw new IllegalArgumentException();
    }

    static String review(JSONObject board, int index) {
        if (board == null) return "等待同花顺收盘档案。原离线榜不参与跨来源比较。";
        JSONObject group = board.optJSONObject("selection").optJSONArray("groups").optJSONObject(index);
        StringBuilder text = new StringBuilder();
        JSONArray review = group.optJSONArray("review");
        if (review == null) text.append("暂无相邻交易日可比记录。\n");
        else {
            text.append(group.optString("previous_day")).append(" 入选股至本期收盘\n");
            for (int i = 0; i < review.length(); i++) {
                JSONObject row = review.optJSONObject(i);
                text.append(row.optString("name")).append(row.optBoolean("exit") ? "  移出  " : "  保留  ")
                    .append(row.isNull("pct") ? "缺报价" : row.optString("pct") + "%").append("\n");
            }
        }
        int up = 0, total = 0;
        JSONArray history = board.optJSONArray("history");
        for (int i = 0; history != null && i < history.length(); i++) {
            JSONObject day = history.optJSONObject(i);
            JSONObject item = day.optJSONArray("groups").optJSONObject(index);
            text.append("\n").append(day.optString("day")).append("\n");
            JSONArray names = item.optJSONArray("names");
            if (!item.optBoolean("available", true)) text.append("缺盘中数据");
            else if (names.length() == 0) text.append("无候选");
            for (int j = 0; j < names.length(); j++) text.append(names.optString(j)).append("  ");
            JSONArray changes = item.optJSONArray("returns");
            for (int j = 0; j < changes.length(); j++) {
                total++;
                if (changes.optDouble(j) > 0) up++;
            }
            text.append("\n");
        }
        String headline = total == 0 ? "暂无次日统计" : "次日上涨 " + up + "/" + total + " 次";
        return headline + " · 最近至多 21 期\n未复权收盘价比较，受除权影响，未计交易成本，不代表策略收益。\n\n" + text;
    }
}
