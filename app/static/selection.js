(() => {
  const codeOf = item => typeof item === 'string' ? item : item.code;

  class Selection {
    constructor(items, maximum) {
      this.maximum = maximum;
      this.items = items;
    }
    set items(values) {
      const seen = new Set();
      this._items = values.filter(item => {
        const code = codeOf(item);
        if (typeof code !== 'string' || !code || seen.has(code)) return false;
        seen.add(code);
        return true;
      }).slice(0, this.maximum);
    }
    get items() { return this._items; }
    get codes() { return this._items.map(codeOf); }
    has(code) { return this.codes.includes(code); }
    toggle(item) {
      const code = codeOf(item);
      if (this.has(code)) { this.items = this.items.filter(value => codeOf(value) !== code); return true; }
      if (this.items.length >= this.maximum) return false;
      this.items = [...this.items, item];
      return true;
    }
    url(url, values = this.items) { return Selection.url(url, values); }
    static url(url, values) {
      const target = new URL(url, location.href);
      target.searchParams.delete('item_seq');
      values.forEach(item => target.searchParams.append('item_seq', codeOf(item)));
      return target.pathname + target.search + target.hash;
    }
    updateLinks(selector) {
      document.querySelectorAll(selector).forEach(link => {
        const target = new URL(link.href, location.href);
        if (target.origin === location.origin && (['/', '/photo', '/compare'].includes(target.pathname) || target.pathname.startsWith('/drug/'))) {
          link.href = this.url(link.href);
        }
      });
    }
    savePhotoReturn() { sessionStorage.setItem('photo-return-selection', JSON.stringify(this.codes)); }
    restorePhotoReturn() {
      const saved = sessionStorage.getItem('photo-return-selection');
      if (saved === null) return;
      const values = JSON.parse(saved);
      if (Array.isArray(values)) this.items = values;
      sessionStorage.removeItem('photo-return-selection');
    }
  }
  window.MedicineSelection = Selection;
})();
