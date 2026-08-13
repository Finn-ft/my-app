/* 数据分析工具 — 共享 JS 模块
 * 提供：全局状态、工具函数、MT 方法配置表、渲染函数、session 管理、预设管理
 * 被 home.js 和 method.js 共用
 */

// ── 全局状态 ──
var g = { sid: null, fields: [], fname: '', rowCount: 0 };
var _charts = {};

// ── 工具函数 ──
function $(id) { return document.getElementById(id); }
function esc(s) { var d = document.createElement('div'); d.textContent = String(s || ''); return d.innerHTML; }
function show(el, on) { el.style.display = on ? '' : 'none'; }
function fmtPct(v) { var n = parseFloat(v); if (isNaN(n)) return '-'; return (n >= 0 ? '+' : '') + n.toFixed(2) + '%'; }
function fmtNum(v) { var n = parseFloat(v); if (isNaN(n)) return '-'; return n.toFixed(2); }
function clr(v) { return v >= 0 ? 'up' : 'down'; }
function toast(msg, ok) { var t = document.createElement('div'); t.className = 'toast toast-' + (ok ? 'ok' : 'er'); t.textContent = msg; document.body.appendChild(t); setTimeout(function () { t.remove(); }, 2500); }
function gv(id) { var e = $(id); return e ? e.value : ''; }
function nf() { return g.fields.filter(function (f) { return f.kind === 'numeric'; }); }
function cf() { return g.fields.filter(function (f) { return f.kind === 'categorical'; }); }
function af() { return g.fields.map(function (f) { return f.name; }); }

// ── 退出登录 ──
function doLogout() {
  fetch('/api/logout', { method: 'POST' }).then(function (r) { return r.json(); }).then(function (d) {
    window.location.href = d.redirect || '/login';
  }).catch(function () { window.location.href = '/login'; });
}

// ── 表单生成器 ──
function sel(label, id, opts) {
  var h = '<div class="pg"><label>' + esc(label) + '</label><select id="' + id + '"><option value="">-- 选择 --</option>';
  opts.forEach(function (o) { h += '<option value="' + esc(o) + '">' + esc(o) + '</option>'; });
  return h + '</select></div>';
}
function inp(label, id, dv, hlp) {
  var h = '<div class="pg"><label>' + esc(label) + '</label><input type="number" id="' + id + '" value="' + dv + '" step="any">';
  if (hlp) h += '<div style="font-size:11px;color:var(--mu);margin-top:2px">' + hlp + '</div>';
  return h + '</div>';
}
function msel(label, id, opts) {
  var h = '<div class="pg"><label>' + esc(label) + '</label><div class="tl" id="' + id + '_t"></div><select id="' + id + '_s" data-msel="' + id + '"><option value="">-- 添加 --</option>';
  opts.forEach(function (o) { h += '<option value="' + esc(o) + '">' + esc(o) + '</option>'; });
  h += '</select></div>';
  setTimeout(function () {
    var s = document.getElementById(id + '_s');
    if (s && !s._mselBound) { s._mselBound = true; s.onchange = function () { addT(id, this.value); this.value = ''; }; }
  }, 50);
  return h;
}
function addT(cid, v) {
  if (!v) return; var c = $(cid + '_t'); if (!c || c.querySelector('[data-v="' + v + '"]')) return;
  var t = document.createElement('span'); t.className = 'tg'; t.setAttribute('data-v', v);
  t.innerHTML = esc(v) + ' <span class="rm" onclick="this.parentElement.remove()">x</span>'; c.appendChild(t);
}
function getT(id) { var r = []; document.querySelectorAll('#' + id + '_t .tg').forEach(function (t) { r.push(t.getAttribute('data-v')); }); return r; }

// ── Session 管理 ──
function initSession() {
  return fetch('/api/check-session').then(function (r) { return r.json(); }).then(function (d) {
    if (d.hasData) { g.sid = d.sessionId; g.fname = d.fileName; g.rowCount = d.rowCount; }
    return d;
  });
}
function loadSession() {
  return fetch('/api/session').then(function (r) { return r.json(); }).then(function (d) {
    if (d.success) { g.sid = d.sessionId; g.fname = d.fileName; g.rowCount = d.rowCount; g.fields = d.fields; }
    return d;
  });
}

// ── 字段渲染 ──
function renderFields(containerId) {
  var h = '', nc = 0, cc = 0;
  g.fields.forEach(function (f) {
    f.kind === 'numeric' ? nc++ : cc++;
    var dotClass = f.kind === 'numeric' ? 'nu' : f.kind === 'datetime' ? 'dt2' : f.kind === 'derived' ? 'dt2' : 'ca';
    var lb = f.kind === 'numeric' ? '数值' : f.kind === 'datetime' ? '日期' : f.kind === 'derived' ? '派生' : '分类';
    var missPct = f.missingCount > 0 && g.rowCount ? Math.round(f.missingCount / g.rowCount * 100) : 0;
    var quaBadge = '', quaCls = '';
    if (f.missingCount === 0) { quaBadge = '完整'; quaCls = 'fi-ok'; }
    else if (missPct <= 5) { quaBadge = '缺' + missPct + '%'; quaCls = 'fi-wn'; }
    else { quaBadge = '缺' + missPct + '%'; quaCls = 'fi-er'; }
    var en = '';
    if (f.encodedFrom) { en = ' <span style="font-size:10px;color:var(--ok)">(自 ' + esc(f.encodedFrom) + ')</span>'; }
    h += '<div class="fi"><span class="dt ' + dotClass + '"></span><span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + esc(f.name) + en + '</span><span class="fi-qua ' + quaCls + '">' + quaBadge + '</span><span style="font-size:10px;color:var(--mu);margin-left:3px">' + lb + '</span></div>';
  });
  $(containerId || 'fl').innerHTML = h || '<div style="padding:8px;color:var(--mu)">无字段</div>';
}

// ── 显著性检测辅助 ──
function _sigMark(p) { if (p < 0.001) return '***'; if (p < 0.01) return '**'; if (p < 0.05) return '*'; if (p < 0.1) return '.'; return 'ns'; }
function _isPvalueKey(k) { return /(^|_)p_?(val|value)?$/i.test(k) || k === 'F_p' || k === 'f_pvalue' || k === 'logrank_p' || /_p_value$/.test(k) || /^p_/i.test(k) || /_p_/i.test(k); }
function _isEffectKey(k) { return /^(cohens_d|eta_squared|cramer_v|kendall_w|rank_biserial_r|r$|rho$|tau$|R2|Adj_R2|r_squared|r_squared_adj|pseudo_R2|auc)$/i.test(k) || /explained_variance/.test(k); }
function _effectLabel(k) { var m = { cohens_d: "Cohen's d", eta_squared: "η²", cramer_v: "Cramér's V", kendall_w: "Kendall W", rank_biserial_r: "秩双列r", r: "r", rho: "ρ", tau: "τ", R2: "R²", Adj_R2: "Adj.R²", r_squared: "R²", r_squared_adj: "Adj.R²", pseudo_R2: "Pseudo R²", auc: "AUC" }; return m[k] || k; }
function _collectSignificant(stats, tables) {
  var findings = [];
  if (stats) for (var k in stats) { var v = stats[k];
    if (typeof v === 'object' && v !== null) { for (var sk in v) { if (_isPvalueKey(sk) && typeof v[sk] === 'number' && v[sk] < 0.05 && !/intercept/i.test(k + '.' + sk)) findings.push({ label: k + '.' + sk, value: v[sk], mark: _sigMark(v[sk]) }); } }
    else if (_isPvalueKey(k) && typeof v === 'number' && v < 0.05 && !/intercept/i.test(k)) findings.push({ label: k, value: v, mark: _sigMark(v) });
  }
  if (tables) for (var ti = 0; ti < tables.length; ti++) { var t = tables[ti]; if (!t.headers || !t.rows) continue;
    var pCol = -1; for (var hi = 0; hi < t.headers.length; hi++) { var hh = String(t.headers[hi]).toLowerCase(); if (/p[-\s]?(val|value)?/i.test(hh) || /pr\(>f\)/i.test(hh) || /显著性/.test(hh) || /signif/i.test(hh) || /reject/i.test(hh)) { pCol = hi; break; } }
    if (pCol < 0) continue;
    for (var ri = 0; ri < t.rows.length; ri++) { var row = t.rows[ri]; var pv = parseFloat(row[pCol]); if (!isNaN(pv) && pv < 0.05) { var rl = String(row[0] || '').slice(0, 30); findings.push({ label: t.title + ': ' + rl, value: pv, mark: _sigMark(pv) }); } }
  }
  findings.sort(function (a, b) { return a.value - b.value; }); return findings;
}

// ── 结果渲染 ──
function renderResult(d, containerId) {
  var h = '', dd = d.data;
  var sigFindings = _collectSignificant(dd.stats, dd.tables);
  if (sigFindings.length) {
    h += '<div class="rb" style="border-left:3px solid var(--ok);background:#f6fdf9"><h3 style="color:var(--ok)">显著发现汇总 (' + sigFindings.length + ')</h3>';
    h += '<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:4px">';
    sigFindings.forEach(function (f) {
      h += '<span style="display:inline-flex;align-items:center;gap:3px;background:#e8f5e9;color:#2e7d32;padding:3px 9px;border-radius:12px;font-size:11px;font-weight:600">' + esc(f.label) + ': p=' + f.value.toFixed(4) + ' <b>' + f.mark + '</b></span>';
    });
    h += '</div></div>';
  }
  h += '<div class="rb"><div style="display:flex;justify-content:space-between;align-items:center"><h3 style="margin:0">' + esc(d.methodLabel) + ' 结果</h3>';
  if (window.__lastRid) h += '<a href="/api/export/' + esc(window.__lastRid) + '" target="_blank" class="btn-sm" style="text-decoration:none">导出报告</a>';
  h += '</div><p style="font-size:12px;color:var(--sub);margin-top:8px">样本量: ' + (d.sampleSize || '-') + '</p>';
  if (dd.stats && Object.keys(dd.stats).length) { h += '<div class="sg">';
    for (var k in dd.stats) { var v = dd.stats[k];
      if (k === 'sampleSize' || k === '_derived_columns') continue;
      if (typeof v === 'object' && v !== null) { for (var sk in v) { if (typeof v[sk] === 'number') {
        var fv = Number.isInteger(v[sk]) ? v[sk] : v[sk].toFixed(4);
        var isPv = _isPvalueKey(sk), pvVal = isPv ? v[sk] : 1;
        var star = isPv ? _sigMark(pvVal) : '', isSig = isPv && pvVal < 0.05;
        h += '<div class="sc' + (isSig ? ' sc-sig' : '') + '"><div class="v">' + fv + (star ? '<sup style="font-size:12px;margin-left:2px;color:' + (isSig ? 'var(--ok)' : 'var(--mu)') + '">' + star + '</sup>' : '') + '</div><div class="l">' + esc(k + '.' + sk) + '</div></div>';
      }}}
      else if (typeof v === 'number') {
        var sv = Number.isInteger(v) ? v : v.toFixed(4);
        var isPv2 = _isPvalueKey(k), pvVal2 = isPv2 ? v : 1;
        var star2 = isPv2 ? _sigMark(pvVal2) : '', isSig2 = isPv2 && pvVal2 < 0.05;
        h += '<div class="sc' + (isSig2 ? ' sc-sig' : '') + '"><div class="v">' + sv + (star2 ? '<sup style="font-size:12px;margin-left:2px;color:' + (isSig2 ? 'var(--ok)' : 'var(--mu)') + '">' + star2 + '</sup>' : '') + '</div><div class="l">' + esc(k) + '</div></div>';
      }
    } h += '</div>'; }
  (function () { var eff = []; if (dd.stats) for (var ek in dd.stats) { var ev = dd.stats[ek]; if (typeof ev === 'number' && _isEffectKey(ek)) eff.push({ label: _effectLabel(ek), value: ev }); else if (typeof ev === 'object' && ev !== null) for (var esk in ev) { if (_isEffectKey(esk) && typeof ev[esk] === 'number') eff.push({ label: _effectLabel(esk), value: ev[esk] }); } }
    if (eff.length) { h += '<div style="margin-top:6px;display:flex;flex-wrap:wrap;gap:4px;font-size:11px;color:var(--sub)"><b style="font-size:10px;color:var(--mu)">效应量: </b>'; eff.forEach(function (e) { var v2 = Number.isInteger(e.value) ? e.value : e.value.toFixed(3); h += '<span style="background:#f0f3ff;padding:1px 7px;border-radius:8px">' + esc(e.label) + ' = ' + v2 + '</span>'; }); h += '</div>'; }
  })();
  if (dd.text) h += '<pre>' + esc(dd.text) + '</pre>'; h += '</div>';
  if (dd.tables && dd.tables.length) dd.tables.forEach(function (t) { h += '<div class="rb"><h3>' + esc(t.title || '') + '</h3>'; if (t.headers && t.rows) { h += '<div class="rt"><table><thead><tr>'; t.headers.forEach(function (c) { h += '<th>' + esc(String(c)) + '</th>'; }); h += '</tr></thead><tbody>'; t.rows.forEach(function (r) { h += '<tr>'; r.forEach(function (c, i) { var v = String(c ?? ''), isNum = !isNaN(parseFloat(v)) && isFinite(v) && v.trim() !== ''; h += '<td' + (isNum ? ' class="num"' : '') + '>' + esc(v) + '</td>'; }); h += '</tr>'; }); h += '</tbody></table></div>'; } h += '</div>'; });
  if (dd.charts && dd.charts.length) dd.charts.forEach(function (c) { h += '<div class="rb"><h3>' + esc(c.name) + '</h3><div class="cw"><img src="' + c.base64 + '" alt="' + esc(c.name) + '"></div></div>'; });
  if (d.warnings && d.warnings.length) { h += '<div class="rb" style="border-left:4px solid var(--wn)"><h3>警告</h3>'; d.warnings.forEach(function (w) { h += '<div class="wr">- ' + esc(w) + '</div>'; }); h += '</div>'; }
  var dcols = dd.stats && dd.stats._derived_columns;
  if (dcols && Object.keys(dcols).length > 0) {
    window.__pendingDerived = dcols;
    h += '<div class="rb" style="border-left:4px solid var(--ok);background:#f0fdf4" id="derivedPrompt">';
    h += '<h3 style="margin:0;color:var(--ok)">可复用的中间结果</h3>';
    h += '<p style="font-size:12px;color:var(--sub);margin:8px 0">以下列可用于后续分析：</p>';
    h += '<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px">';
    for (var cn in dcols) {
      h += '<label style="display:flex;align-items:center;gap:4px;font-size:12px;cursor:pointer;padding:4px 8px;background:#fff;border:1px solid var(--bd);border-radius:6px">';
      h += '<input type="checkbox" class="derivedColCb" value="' + esc(cn) + '" checked> ' + esc(cn);
      h += ' <small style="color:var(--mu)">(' + esc(dcols[cn].origin) + ')</small></label>';
    }
    h += '</div><button class="btn-sm" onclick="saveDerivedColumns()" style="background:var(--ok)">保存为新列</button></div>';
  }
  if (containerId) { $(containerId).innerHTML = h; } else { return h; }
  return h;
}

function saveDerivedColumns() {
  var toSave = {};
  document.querySelectorAll('.derivedColCb:checked').forEach(function (cb) {
    var cn = cb.value;
    if (window.__pendingDerived && window.__pendingDerived[cn]) toSave[cn] = window.__pendingDerived[cn];
  });
  if (!Object.keys(toSave).length) return;
  fetch('/api/columns/append', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sessionId: g.sid, columns: toSave })
  }).then(function (r) { return r.json(); }).then(function (d) {
    if (d.success) {
      g.fields = d.fields; alert('已保存 ' + Object.keys(toSave).length + ' 个派生列');
      var p = document.getElementById('derivedPrompt'); if (p) p.style.display = 'none';
    } else { alert('保存失败: ' + (d.error || '未知错误')); }
  });
}

// ── R 脚本渲染 ──
function renderRScript(d) {
  var h = '<div class="rb"><h3>' + esc(d.methodLabel) + ' — R 脚本</h3>';
  h += '<p style="font-size:12px;color:var(--sub);margin-bottom:12px">复制代码到 RStudio 中运行，或下载为 .R 文件</p>';
  h += '<pre style="max-height:500px;overflow:auto;background:#1e1e1e;color:#d4d4d4;padding:16px;border-radius:8px;font-size:12px;line-height:1.5;white-space:pre-wrap">' + esc(d.script) + '</pre>';
  h += '<div style="margin-top:12px;display:flex;gap:8px">';
  h += '<button onclick="downloadRScript()" style="padding:10px 20px;background:var(--pr);color:#fff;border:none;border-radius:8px;font-size:14px;font-weight:600;cursor:pointer">下载 .R 脚本</button>';
  h += '<button onclick="copyRScript()" style="padding:10px 20px;background:#f0f0f0;color:var(--tx);border:1px solid var(--bd);border-radius:8px;font-size:14px;cursor:pointer">复制脚本</button>';
  h += '</div></div>';
  window.__rscript = d.script;
  return h;
}
function downloadRScript() {
  var blob = new Blob([window.__rscript || ''], { type: 'text/plain;charset=utf-8' });
  var url = URL.createObjectURL(blob); var a = document.createElement('a'); a.href = url;
  a.download = 'analysis_' + new Date().toISOString().slice(0, 10) + '.R';
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  setTimeout(function () { URL.revokeObjectURL(url); }, 100);
}
function copyRScript() {
  navigator.clipboard.writeText(window.__rscript || '').then(function () { alert('已复制到剪贴板'); }).catch(function () { alert('复制失败，请手动选择脚本内容'); });
}

// ── 导出 ──
function exportData() { if (!g.sid) return; var a = document.createElement('a'); a.href = '/api/export/data?sessionId=' + g.sid; document.body.appendChild(a); a.click(); document.body.removeChild(a); }
function exportDataCSV() { if (!g.sid) return; var a = document.createElement('a'); a.href = '/api/export/data?sessionId=' + g.sid + '&format=csv'; document.body.appendChild(a); a.click(); document.body.removeChild(a); }

// ── 分析历史 ──
function loadHistory(containerId) {
  fetch('/api/history').then(function (r) { return r.json(); }).then(function (items) {
    var h = '';
    if (!items || !items.length) { h = '<div style="padding:8px;color:var(--mu)">暂无历史</div>'; }
    else items.forEach(function (it) {
      h += '<div class="hi-item" onclick="loadHistoryDetail(\'' + esc(it.id) + '\')">';
      h += '<span>' + esc(it.methodLabel) + '<br><small style="color:var(--mu)">' + esc(it.timestamp || '').slice(0, 16) + ' | n=' + (it.sampleSize || '-') + '</small></span>';
      h += '<span class="hi-del" onclick="event.stopPropagation();deleteHistory(\'' + esc(it.id) + '\')">&times;</span></div>';
    });
    $(containerId || 'hl').innerHTML = h;
  });
}
function loadHistoryDetail(rid) {
  fetch('/api/history/' + rid).then(function (r) { return r.json(); }).then(function (d) {
    if (d.data) { window.__lastRid = rid; var h = renderResult({ methodLabel: d.methodLabel, data: d.data, sampleSize: d.sampleSize, warnings: d.warnings || [] }); $('rs').innerHTML = h; show($('es'), false); }
  });
}
function deleteHistory(rid) {
  if (!confirm('删除这条记录？')) return;
  fetch('/api/history/' + rid, { method: 'DELETE' }).then(function () { loadHistory(); });
}
function clearHistory() {
  if (!confirm('确定清空全部分析历史？')) return;
  fetch('/api/history', { method: 'DELETE' }).then(function () { loadHistory(); });
}

// ── 预设管理（服务端存储）──
function _getPresets() { return fetch('/api/presets').then(function (r) { return r.json(); }).then(function (d) { return d.presets || {}; }); }
function refreshPresets(selId) {
  _getPresets().then(function (ps) {
    var h = '<option value="">-- 预设 (' + Object.keys(ps).length + ') --</option>';
    for (var n in ps) h += '<option value="' + esc(n) + '">' + esc(n) + '</option>';
    $(selId || 'presetSel').innerHTML = h;
  });
}
function savePreset(name, method, params) {
  if (!name) return;
  fetch('/api/presets', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: name, method: method, params: params })
  }).then(function (r) { return r.json(); }).then(function (d) {
    if (d.success) { refreshPresets(); alert('已保存预设: ' + name); } else { alert('保存失败'); }
  });
}
function deletePreset(name) {
  if (!confirm('删除预设: ' + name + '?')) return;
  fetch('/api/presets/' + encodeURIComponent(name), { method: 'DELETE' }).then(function (r) { return r.json(); }).then(function (d) {
    if (d.success) refreshPresets();
  });
}

// ── 结果区折叠 ──
function bindResultFold(container) {
  (container || document).addEventListener('click', function (e) {
    var h3 = e.target.closest('.rb h3'); if (!h3) return;
    h3.closest('.rb').classList.toggle('folded');
  });
}

// ── 方法标签映射 ──
var LABELS_MAP = {
  "descriptive": "描述统计", "hypothesis": "假设检验", "correlation": "关联分析",
  "regression": "回归分析", "timeseries": "时间序列分析", "clustering": "聚类与降维",
  "anomaly": "异常检测", "factor": "因子分析", "normality": "正态性检验",
  "profiling": "数据画像", "logistic": "逻辑回归", "chisquare": "卡方检验",
  "friedman": "Friedman检验", "reliability": "信度分析",
  "decision_tree": "决策树", "random_forest": "随机森林", "ancova": "协方差分析",
  "survival": "生存分析", "regularized": "正则化回归", "stepwise": "逐步回归",
  "bootstrap": "Bootstrap", "mediation": "中介效应", "power": "统计功效",
  "visualization": "可视化图表", "comprehensive": "综合报告", "forecasting": "时间序列预测",
  "r_descriptive": "[R] 描述统计", "r_ttest": "[R] t 检验", "r_anova": "[R] 方差分析",
  "r_regression": "[R] 回归分析", "r_lmer": "[R] 混合效应模型",
  "r_survival": "[R] 生存分析", "r_correlation": "[R] 相关分析"
};

// ── MT 方法配置表（33 种方法）──
var MT = {
  descriptive: { f: function (N, C) { return msel('分析字段', 'dv', N) + sel('分组字段(可选)', 'dg', C); }, p: function () { return { fields: getT('dv'), groupField: gv('dg') }; } },
  hypothesis: { f: function (N, C) { return msel('数值字段', 'hv', N) + sel('分组字段1', 'hg', C) + sel('分组字段2', 'hg2', C) + '<div class="pg"><label>检验方法</label><select id="hs"><option value="auto">自动推荐</option><option value="ttest_1sample">单样本t检验</option><option value="ttest_independent">独立样本t检验</option><option value="ttest_paired">配对t检验</option><option value="one_way_anova">单因素ANOVA</option><option value="two_way_anova">双因素ANOVA</option><option value="mannwhitney_u">Mann-Whitney U</option><option value="kruskal_wallis">Kruskal-Wallis</option></select></div>' + inp('显著性水平', 'ha', '0.05') + '<div class="pg"><label>P值校正</label><select id="hcorr"><option value="none">无校正</option><option value="bonferroni">Bonferroni</option><option value="fdr">FDR (BH)</option></select></div>'; }, p: function () { return { fields: getT('hv'), groupField: gv('hg'), groupField2: gv('hg2'), subMethod: gv('hs') || 'auto', alpha: parseFloat(gv('ha')) || 0.05, correction: gv('hcorr') || 'none' }; } },
  correlation: { f: function (N) { return msel('参与变量(>=2)', 'cf2', N) + '<div class="pg"><label>方法</label><select id="cs"><option value="auto">自动推荐</option><option value="pearson">Pearson</option><option value="spearman">Spearman</option><option value="kendall">Kendall</option></select></div>'; }, p: function () { return { fields: getT('cf2'), subMethod: gv('cs') || 'auto', alpha: 0.05 }; } },
  regression: { f: function (N, A) { return '<div class="pg"><label>类型</label><select id="rt"><option value="simple_linear">简单线性回归</option><option value="multiple_linear">多元回归</option></select></div>' + sel('因变量', 'rd', A) + msel('自变量', 'ri', N); }, p: function () { return { subMethod: gv('rt') || 'simple_linear', dependentVar: gv('rd'), independentVars: getT('ri') }; } },
  timeseries: { f: function (N, A) { return sel('日期字段', 'td', A) + msel('数值字段', 'tv', N) + '<div class="pg"><label>方法</label><select id="ts2"><option value="stl_decomposition">趋势分解</option><option value="moving_average">移动平均</option><option value="autocorrelation">自相关</option><option value="seasonality_detect">季节性检测</option></select></div>' + inp('周期/窗口', 'tw', '7'); }, p: function () { return { dateField: gv('td'), fields: getT('tv'), subMethod: gv('ts2') || 'stl_decomposition', window: parseInt(gv('tw')) || 7, period: parseInt(gv('tw')) || 7 }; } },
  clustering: { f: function (N) { return '<div class="pg"><label>方法</label><select id="csu"><option value="kmeans">K-means</option><option value="hierarchical">层次聚类</option><option value="pca">PCA降维</option><option value="dbscan">DBSCAN</option></select></div>' + msel('参与字段(>=2)', 'clf', N) + inp('簇数/主成分数', 'ck', '3'); }, p: function () { return { subMethod: gv('csu') || 'kmeans', fields: getT('clf'), k: parseInt(gv('ck')) || 3 }; } },
  factor: { f: function (N) { return msel('参与字段(>=2)', 'faf', N) + inp('因子数量', 'fk', '3'); }, p: function () { return { fields: getT('faf'), n_factors: parseInt(gv('fk')) || 3 }; } },
  profiling: { f: function () { return '<div class="pg"><label>一键生成数据质量报告</label></div>'; }, p: function () { return {}; } },
  normality: { f: function (N, C) { return msel('检验字段', 'nof', N) + sel('分组字段(可选)', 'nog', C); }, p: function () { return { fields: getT('nof'), groupField: gv('nog') }; } },
  anomaly: { f: function (N) { return '<div class="pg"><label>方法</label><select id="asu"><option value="zscore">Z-score</option><option value="iqr">IQR规则</option><option value="isolation_forest">Isolation Forest</option></select></div>' + msel('检测字段', 'anf', N) + inp('阈值/异常比例', 'ath', '3.0'); }, p: function () { return { subMethod: gv('asu') || 'zscore', fields: getT('anf'), threshold: parseFloat(gv('ath')) || 3.0 }; } },
  logistic: { f: function (N, A) { return sel('因变量(二分类)', 'lg_dep', A) + msel('自变量', 'lg_ind', N); }, p: function () { return { dependentVar: gv('lg_dep'), independentVars: getT('lg_ind') }; } },
  chisquare: { f: function (A) { return '<div class="pg"><label>检验类型</label><select id="chs_type"><option value="independence">独立性检验</option><option value="goodness_of_fit">拟合优度</option></select></div>' + msel('参与变量(>=2)', 'chf', A); }, p: function () { return { subMethod: gv('chs_type') || 'independence', fields: getT('chf') }; } },
  friedman: { f: function (N, C) { return msel('比较字段(>=2)', 'frf', N) + sel('分组字段', 'frg', C); }, p: function () { return { fields: getT('frf'), groupField: gv('frg') }; } },
  reliability: { f: function (N) { return msel('题项字段(>=2)', 'rlf', N); }, p: function () { return { fields: getT('rlf') }; } },
  decision_tree: { f: function (N, A) { return sel('目标变量', 'dt_dep', A) + msel('特征字段', 'dt_ind', N) + inp('最大深度', 'dt_md', '5'); }, p: function () { return { dependentVar: gv('dt_dep'), independentVars: getT('dt_ind'), maxDepth: parseInt(gv('dt_md')) || 5 }; } },
  random_forest: { f: function (N, A) { return sel('目标变量', 'rf_dep', A) + msel('特征字段', 'rf_ind', N) + inp('树数量', 'rf_ne', '100'); }, p: function () { return { dependentVar: gv('rf_dep'), independentVars: getT('rf_ind'), nEstimators: parseInt(gv('rf_ne')) || 100 }; } },
  ancova: { f: function (N, A, C) { return sel('因变量', 'ac_dv', A) + sel('分组因素', 'ac_grp', C) + sel('协变量', 'ac_cv', N); }, p: function () { var cv = gv('ac_cv'); return { dependentVar: gv('ac_dv'), groupField: gv('ac_grp'), independentVars: cv ? [cv] : [], covariate: cv }; } },
  survival: { f: function (N, C) { return sel('时间字段', 'sv_t', N) + sel('事件字段', 'sv_e', C); }, p: function () { return { timeField: gv('sv_t'), eventField: gv('sv_e') }; } },
  regularized: { f: function (N, A) { return sel('因变量', 'rg_dv', A) + msel('自变量', 'rg_iv', N) + '<div class="pg"><label>正则化</label><select id="rg_type"><option value="lasso">Lasso(L1)</option><option value="ridge">Ridge(L2)</option><option value="elastic_net">ElasticNet</option></select></div>'; }, p: function () { return { dependentVar: gv('rg_dv'), independentVars: getT('rg_iv'), subMethod: gv('rg_type') || 'lasso' }; } },
  stepwise: { f: function (N, A) { return sel('因变量', 'sw_dv', A) + msel('自变量', 'sw_iv', N) + '<div class="pg"><label>方向</label><select id="sw_dir"><option value="forward">前向</option><option value="backward">后向</option><option value="both">双向</option></select></div>'; }, p: function () { return { dependentVar: gv('sw_dv'), independentVars: getT('sw_iv'), direction: gv('sw_dir') || 'forward' }; } },
  bootstrap: { f: function (N) { return msel('分析字段', 'bt_f', N) + inp('抽样次数', 'bt_n', '1000') + '<div class="pg"><label>统计量</label><select id="bt_stat"><option value="mean">均值</option><option value="median">中位数</option><option value="std">标准差</option><option value="ci">置信区间</option></select></div>'; }, p: function () { return { fields: getT('bt_f'), nBootstrap: parseInt(gv('bt_n')) || 1000, statistic: gv('bt_stat') || 'mean' }; } },
  visualization: { f: function (N) { return '<div class="pg"><label>图表类型（可多选）</label><div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:4px"><label style="display:flex;align-items:center;gap:4px;font-size:12px;cursor:pointer"><input type="checkbox" class="viz-cb" value="box" checked> 箱线图</label><label style="display:flex;align-items:center;gap:4px;font-size:12px;cursor:pointer"><input type="checkbox" class="viz-cb" value="histogram" checked> 直方图+密度</label><label style="display:flex;align-items:center;gap:4px;font-size:12px;cursor:pointer"><input type="checkbox" class="viz-cb" value="scatter"> 散点图矩阵</label><label style="display:flex;align-items:center;gap:4px;font-size:12px;cursor:pointer"><input type="checkbox" class="viz-cb" value="violin"> 小提琴图</label><label style="display:flex;align-items:center;gap:4px;font-size:12px;cursor:pointer"><input type="checkbox" class="viz-cb" value="missing" checked> 缺失值热图</label></div></div>' + msel('分析字段(留空=自动)', 'viz_f', N); }, p: function () { var types = []; document.querySelectorAll('.viz-cb:checked').forEach(function (cb) { types.push(cb.value); }); return { chartTypes: types.length ? types : ['box', 'histogram'], fields: getT('viz_f') }; } },
  comprehensive: { f: function (N) { return '<div class="pg"><label>一键生成数据概览+描述统计+相关性+正态性+缺失分析的综合报告</label></div>' + msel('分析字段(留空=自动)', 'cr_f', N); }, p: function () { return { fields: getT('cr_f') }; } },
  forecasting: { f: function (N, A) { return sel('数值字段', 'fc_v', A) + sel('日期字段(可选)', 'fc_d', A) + inp('预测步数', 'fc_s', '10') + '<div class="pg"><label>季节性</label><select id="fc_se"><option value="auto">自动检测</option><option value="none">无季节性</option><option value="7">周(7)</option><option value="12">月(12)</option><option value="4">季(4)</option></select></div>'; }, p: function () { var se = gv('fc_se'); return { valueField: gv('fc_v'), dateField: gv('fc_d'), forecastSteps: parseInt(gv('fc_s')) || 10, seasonal: se === 'auto' ? 'auto' : se === 'none' ? 'none' : parseInt(se) }; } },
  mediation: { f: function (N, A) { return sel('自变量(X)', 'md_x', A) + sel('中介变量(M)', 'md_m', A) + sel('因变量(Y)', 'md_y', A) + inp('Bootstrap次数', 'md_boot', '1000'); }, p: function () { return { xVar: gv('md_x'), mVar: gv('md_m'), yVar: gv('md_y'), nBootstrap: parseInt(gv('md_boot')) || 1000 }; } },
  power: { f: function (N, A) { return '<div class="pg"><label>检验类型</label><select id="pw_type"><option value="ttest">t检验</option><option value="anova">ANOVA</option><option value="chisquare">卡方检验</option><option value="correlation">相关分析</option></select></div>' + inp('效应量', 'pw_es', '0.5') + '<div class="pg"><label>样本量</label><input type="number" id="pw_n" placeholder="自动从数据获取" style="width:100%;padding:7px 8px;border:1px solid var(--bd);border-radius:5px;font-size:12px;background:#f9fafb"></div>' + inp('显著性水平', 'pw_a', '0.05'); }, p: function () { return { subMethod: gv('pw_type') || 'ttest', effectSize: parseFloat(gv('pw_es')) || 0.5, sampleSize: parseInt(gv('pw_n')) || 0, alpha: parseFloat(gv('pw_a')) || 0.05 }; } },
  r_descriptive: { f: function (N, C) { return msel('分析字段', 'rdv', N) + sel('分组字段(可选)', 'rdg', C); }, p: function () { return { fields: getT('rdv'), groupField: gv('rdg') }; } },
  r_ttest: { f: function (N, C) { return sel('数值字段', 'rtv', N) + sel('分组字段', 'rtg', C); }, p: function () { return { valueField: gv('rtv'), groupField: gv('rtg') }; } },
  r_anova: { f: function (N, C) { return sel('数值字段', 'rav', N) + sel('分组字段', 'rag', C); }, p: function () { return { valueField: gv('rav'), groupField: gv('rag') }; } },
  r_regression: { f: function (N, A) { return sel('因变量', 'rrd', A) + msel('自变量', 'rri', N); }, p: function () { return { dependentVar: gv('rrd'), independentVars: getT('rri') }; } },
  r_lmer: { f: function (N, A) { return sel('因变量', 'rlv', A) + msel('固定效应', 'rlf', N) + inp('随机截距', 'rlr', 'id'); }, p: function () { return { dependentVar: gv('rlv'), independentVars: getT('rlf'), randomEffect: gv('rlr') }; } },
  r_survival: { f: function (N, C) { return sel('时间字段', 'rst', N) + sel('事件字段', 'rse', N) + sel('分组字段(可选)', 'rsg', C); }, p: function () { return { timeField: gv('rst'), eventField: gv('rse'), groupField: gv('rsg') }; } },
  r_correlation: { f: function (N) { return msel('参与变量(>=2)', 'rcf', N); }, p: function () { return { fields: getT('rcf') }; } }
};
