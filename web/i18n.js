// All on-screen text in one place. Add a language by adding a table with the same keys.
export const STR = {
  ja: {
    title: 'miru3D — 回して見て、印を打つ',
    version: '版', latest: 'いつも最新', compare: '並べる', none: 'なし', prev: '前の版',
    front: '正面', left: '左', right: '右', below: '下から',
    ortho: '正投影', hair: '髪', gray: '灰の形', mark: '印を付ける', snap: '絵を残す', snapTip: '今の画面の絵を data/marks/ へ残す',
    overlay: '重ねる', overlayTip: '今の向きに近い手本の絵を、同じ枠で重ねる', overlayOp: '重ねる絵の濃さ',
    blink: '瞬き', bg: '背景', black: '黒', grayBg: '灰', white: '白',
    notePh: 'ひとこと(なくてよい)', cancel: 'やめる', keep: '残す',
    look: '見てほしい所', marks: '印', otherMarks: 'ほかの版の印も', tasks: '動いている手',
    auto: '自動',
    hud: '向き 左右 {az}°・上下 {el}°  {proj}  見えている縦 {cm} cm', persp: '遠近',
    loading: '読み込み中…', exporting: '書き出し中: {name}', waiting: '待ち {n}', failed: '失敗: {name}(server.log を見てください)',
    noVersions: 'まだ版がありません(見張りの .blend が来るのを待っています)', noServer: '鯖とつながらない',
    noMarks: 'この版の印はまだありません。形の上を押すと付きます。', noNote: '(ひとことなし)', vertex: '頂点',
    vertexEval: '頂点(モディファイア後の番号)',
    goView: 'この向きで見る', copy: 'AI 用にコピー', copied: 'コピーしました', del: '消す',
    delConfirm: 'この印を消しますか?(絵と行は data/marks/deleted と marks_deleted.jsonl へ移します)',
    saveFail: '印を残せませんでした', snapped: '残した: {path}', snapFail: '残せませんでした',
    noTasks: '今、動いている手はありません。', done: '済', goal: '狙い', now: '今', result: '結果', since: '{t} から {d}', until: '({t} まで)',
    sec: '{n}秒', min: '{n}分',
    goLook: 'ここを見る', seen: '見た', seenOk: '見た ✓', cmpWith: '比べる: {v}', notYet: '版がまだ出ていない', notExported: 'その版は、まだ書き出されていません',
    copyHead: '次の印の所を見てください。part は Blender のオブジェクト名、vertex はその網の頂点番号、point_blender は Blender の世界座標(m)、view は見ていた向き、blink は瞬きの値(0 開き〜1 閉じ)です。',
    copyImg: '画面の絵: {path}',
    lang: 'English',
    aiTitle: 'AI の指摘', aiRun: 'AI に見せる', aiAgain: 'もう一度見せる', aiShooting: '撮っています…',
    aiRunning: '聞いています {n}/{m}', aiSummary: '{n} 枚を見て、あやしい絵 {k} 枚', aiNone: 'あやしい所は出ませんでした(見落としはありえます)',
    aiIdle: 'この版はまだ見せていません', aiFail: 'AI に見せられませんでした',
    aiStop_auth: '鍵が通りませんでした(401)。残りは聞いていません', aiStop_payment: '支払いか枠の問題で止まりました(402)。残りは聞いていません',
    aiStop_denied: '使う権利がありません(403)。残りは聞いていません', aiStop_quota: '呼ぶ回数の枠を越えました(429)。残りは聞いていません',
    aiStop_limit: '1回に聞く数の上限で止めました', aiStop_day_limit: '今日の上限に届いたので止めました', aiStop_network: 'つながらないので止めました',
    aiStop_http: 'AI の返事がエラーでした', aiStop_error: 'AI に聞く途中で失敗しました',
  },
  en: {
    title: 'miru3D — turn it, look, mark it',
    version: 'Version', latest: 'Follow latest', compare: 'Compare', none: 'none', prev: 'previous',
    front: 'Front', left: 'L', right: 'R', below: 'Below',
    ortho: 'Ortho', hair: 'Hair', gray: 'Clay', mark: 'Marking', snap: 'Save image', snapTip: 'Save the current view to data/marks/',
    overlay: 'Overlay', overlayTip: 'Overlay the reference picture closest to this angle, in the same frame', overlayOp: 'Overlay opacity',
    blink: 'Blink', bg: 'BG', black: 'black', grayBg: 'grey', white: 'white',
    notePh: 'comment (optional)', cancel: 'Cancel', keep: 'Save',
    look: 'Please look here', marks: 'Marks', otherMarks: 'marks of other versions', tasks: 'Running tasks',
    auto: 'auto',
    hud: 'yaw {az}° · pitch {el}°  {proj}  visible height {cm} cm', persp: 'persp',
    loading: 'Loading…', exporting: 'Exporting: {name}', waiting: 'queued {n}', failed: 'Failed: {name} (see server.log)',
    noVersions: 'No versions yet (waiting for a watched .blend)', noServer: 'Cannot reach the server',
    noMarks: 'No marks on this version yet. Click the model to add one.', noNote: '(no comment)', vertex: 'vertex',
    vertexEval: 'vertex (after modifiers)',
    goView: 'View from here', copy: 'Copy for AI', copied: 'Copied', del: 'Delete',
    delConfirm: 'Delete this mark? (the picture and the row are moved to data/marks/deleted and marks_deleted.jsonl)',
    saveFail: 'Could not save the mark', snapped: 'Saved: {path}', snapFail: 'Could not save',
    noTasks: 'Nothing is running.', done: 'done', goal: 'Goal', now: 'Now', result: 'Result', since: 'since {t}, {d}', until: ' (until {t})',
    sec: '{n}s', min: '{n} min',
    goLook: 'Look', seen: 'Seen', seenOk: 'Seen ✓', cmpWith: 'compare: {v}', notYet: 'version not exported yet', notExported: 'That version has not been exported yet',
    copyHead: 'Please look at the spot in this mark. part = Blender object name, vertex = vertex index in that mesh, point_blender = Blender world coordinates (m), view = the viewing angle, blink = blink value (0 open .. 1 closed).',
    copyImg: 'Screenshot: {path}',
    lang: '日本語',
    aiTitle: 'AI check', aiRun: 'Show it to the AI', aiAgain: 'Check again', aiShooting: 'Rendering…',
    aiRunning: 'Asking {n}/{m}', aiSummary: 'Looked at {n} views, {k} look suspicious', aiNone: 'Nothing suspicious found (it can still miss things)',
    aiIdle: 'This version has not been checked', aiFail: 'Could not run the AI check',
    aiStop_auth: 'The API key was rejected (401). The rest was not asked', aiStop_payment: 'Stopped by billing or quota (402). The rest was not asked',
    aiStop_denied: 'Not allowed to use the API (403). The rest was not asked', aiStop_quota: 'Rate or quota limit reached (429). The rest was not asked',
    aiStop_limit: 'Stopped at the per-check call limit', aiStop_day_limit: 'Stopped: daily call limit reached', aiStop_network: 'Stopped: cannot reach the API',
    aiStop_http: 'The API returned an error', aiStop_error: 'The AI check failed',
  },
};

function pickLang() {
  const q = new URLSearchParams(location.search).get('lang');
  if (q && STR[q]) return q;
  try { const s = localStorage.getItem('miru_lang'); if (s && STR[s]) return s; } catch (e) { /* ignore */ }
  return (navigator.language || '').startsWith('ja') ? 'ja' : 'en';
}
export const LANG = pickLang();

export function t(key, vars = {}) {
  const s = (STR[LANG] && STR[LANG][key]) ?? STR.en[key] ?? key;
  return s.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ''));
}

export function applyStatic(root = document) {
  document.documentElement.lang = LANG;
  root.querySelectorAll('[data-i18n]').forEach((el) => { el.textContent = t(el.dataset.i18n); });
  root.querySelectorAll('[data-i18n-title]').forEach((el) => { el.title = t(el.dataset.i18nTitle); });
  root.querySelectorAll('[data-i18n-ph]').forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
  document.title = t('title');
}

export function switchLang() {
  const next = LANG === 'ja' ? 'en' : 'ja';
  try { localStorage.setItem('miru_lang', next); } catch (e) { /* ignore */ }
  const u = new URL(location.href); u.searchParams.delete('lang'); location.href = u.toString();
}
