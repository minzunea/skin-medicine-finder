(() => {
  const STORAGE_KEY = 'cabinet_items';
  const SOON_WINDOW_DAYS = 30;
  const STATUS_ORDER = { expired: 0, soon: 1, unset: 2, ok: 3 };
  const STATUS_LABEL = { expired: '만료', soon: '임박', unset: '유효기간 미입력', ok: '정상' };

  function todayString(now = new Date()) {
    const year = now.getFullYear();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
  }

  // expiry_date가 비어 있으면 'unset'. 그 외엔 오늘(today) 기준 날짜 차이로 만료/임박/정상을 가른다.
  function classifyStatus(expiryDate, today = todayString()) {
    if (!expiryDate) return 'unset';
    const diffDays = Math.round((new Date(expiryDate) - new Date(today)) / 86400000);
    if (diffDays < 0) return 'expired';
    if (diffDays <= SOON_WINDOW_DAYS) return 'soon';
    return 'ok';
  }

  function sortItems(items, today = todayString()) {
    return [...items].sort((a, b) => {
      const order = STATUS_ORDER[classifyStatus(a.expiry_date, today)] - STATUS_ORDER[classifyStatus(b.expiry_date, today)];
      if (order !== 0) return order;
      return (a.expiry_date || '').localeCompare(b.expiry_date || '');
    });
  }

  function load() {
    try {
      const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
      return Array.isArray(raw) ? raw : [];
    } catch (_) {
      return [];
    }
  }

  function save(items) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  }

  // 이미 등록된 item_seq는 다시 추가하지 않는다(중복 등록 방지).
  function add(item_seq, item_name, extra = {}) {
    const items = load();
    if (items.some(item => item.item_seq === item_seq)) return false;
    items.push({
      item_seq, item_name, added_date: todayString(),
      expiry_date: extra.expiry_date || '', memo: extra.memo || '',
    });
    save(items);
    return true;
  }

  // 품목기준코드가 없는 수동 등록(사용자가 이름만 적어 넣는 경우)을 위한 임시 식별자.
  function manualId() {
    return `manual-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  }

  function update(item_seq, changes) {
    const items = load();
    const index = items.findIndex(item => item.item_seq === item_seq);
    if (index === -1) return;
    items[index] = { ...items[index], ...changes };
    save(items);
  }

  function remove(item_seq) {
    save(load().filter(item => item.item_seq !== item_seq));
  }

  const Cabinet = { STORAGE_KEY, classifyStatus, STATUS_LABEL, sortItems, load, save, add, update, remove, todayString, manualId };
  if (typeof window !== 'undefined') window.Cabinet = Cabinet;
  // 브라우저 밖(Node 단위 테스트)에서도 순수 로직을 그대로 불러 쓸 수 있게 한다.
  if (typeof module !== 'undefined' && module.exports) module.exports = Cabinet;
})();
