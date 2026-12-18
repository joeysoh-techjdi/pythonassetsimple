/* Alpine components for the asset pages. */
import { api, errorsOf, errorText } from "./api.js";

/* The filter boxes, named as the API's query string names them. */
const FILTERS = { serial_number: "", category: "", brand: "", holder_name: "", description: "" };
const DEFAULTS = { sort: "id", order: "asc", page: 1, page_size: 20, ...FILTERS };

/* The values of object for the keys of keys. */
function pick(object, keys) {
  return Object.fromEntries(Object.keys(keys).map((key) => [key, object[key]]));
}

/* The asset table (assets/list.html): GET /api/assets, DELETE /api/assets/<id>.
 * Sort, page and filters live in the address bar's query string, so links and
 * the Back button work; leaving out the defaults keeps the address short. */
export function assetTable() {
  return {
    loaded: false,
    query: { ...DEFAULTS }, // the table as the API last sent it
    filters: { ...FILTERS }, // what the filter boxes hold, as the user types
    items: [],
    total: 0,
    pages: 1,
    requests: 0, // counts the loads, so an answer to an older one is ignored

    init() {
      this.load(); // Alpine calls init() when it sets the component up
    },

    async load() {
      const request = ++this.requests;
      const result = await api("GET", `/api/assets${location.search}`);
      // Typing sends a load per pause, and answers can come back out of
      // order: only the newest load may fill the table.
      if (request !== this.requests) return;
      if (!result.ok) {
        this.$store.flash.show(errorText(result), "error");
        return;
      }
      const { items, total, pages } = result.data;
      // The first answer fills the boxes from the address. After that they
      // keep what the user typed, which the API has stripped of spaces.
      if (!this.loaded) this.filters = pick(result.data, FILTERS);
      Object.assign(this, { items, total, pages, loaded: true });
      this.query = pick(result.data, DEFAULTS);
      // The API fixes a bad or too-high page: show the address of what it sent.
      history.replaceState(null, "", this.url());
    },

    /* A filter box changed: show page 1 of the new filters. replaceState
     * changes the address without loading the page again, so the box keeps
     * the focus, and the Back button skips each typed letter. */
    applyFilters() {
      history.replaceState(null, "", this.url({ page: 1 }));
      this.load();
    },

    clearFilters() {
      this.filters = { ...FILTERS };
      this.applyFilters();
    },

    /* True when a filter box holds text. */
    get hasFilters() {
      return Object.values(this.filters).some((text) => text.trim());
    },

    /* True when the table on screen is filtered. */
    get filtered() {
      return Object.keys(FILTERS).some((name) => this.query[name]);
    },

    /* The table's address with some values changed. */
    url(changes = {}) {
      const values = { ...this.query, ...this.filters, ...changes };
      const params = new URLSearchParams();
      for (const key of Object.keys(DEFAULTS)) {
        if (String(values[key]) !== String(DEFAULTS[key])) params.set(key, values[key]);
      }
      const search = params.toString();
      return search ? `?${search}` : location.pathname;
    },

    /* A column header cycles: A to Z, then Z to A, then back to ID order. */
    sortUrl(column) {
      if (this.query.sort !== column) return this.url({ sort: column, order: "asc", page: 1 });
      if (this.query.order === "asc") return this.url({ sort: column, order: "desc", page: 1 });
      return this.url({ sort: "id", order: "asc", page: 1 });
    },

    ariaSort(column) {
      if (this.query.sort !== column) return null; // null leaves the attribute out
      return this.query.order === "asc" ? "ascending" : "descending";
    },

    get first() {
      return (this.query.page - 1) * this.query.page_size + 1;
    },

    get last() {
      return this.first + this.items.length - 1;
    },

    holderText(asset) {
      if (!asset.holder_name) return "";
      return asset.holder_name + (asset.holder_type === "employee" ? " (on loan)" : "");
    },

    async remove(asset) {
      if (!confirm(`Delete asset ${asset.serial_number}?`)) return;
      const result = await api("DELETE", `/api/assets/${asset.id}?version=${asset.version}`);
      if (result.ok) this.$store.flash.show(`Asset ${asset.serial_number} deleted.`);
      else this.$store.flash.show(errorText(result), "error");
      await this.load();
    },
  };
}

/* The add and edit asset form (assets/form.html). assetId is null for a new asset. */
export function assetForm(assetId) {
  return {
    assetId,
    ready: false, // false until the choices (and the asset) have loaded
    values: { serial_number: "", category_id: "", brand: "", holder: "", description: "" },
    version: null, // the version the user opened, sent back with the edit
    options: { categories: [], locations: [], employees: [], brands: [] },
    errors: {}, // {field: [messages]} from the API
    conflict: false, // someone else saved the asset after we opened it
    failed: false, // the form cannot be shown: the asset does not exist, or a load failed
    saving: false, // true while a save is on its way, so a double click sends one

    async init() {
      const result = await api("GET", "/api/assets/options");
      if (!result.ok) return this.fail(result);
      this.options = result.data;
      // Let Alpine add the <option>s first, so the selects can show the asset's values.
      await this.$nextTick();
      if (assetId && !(await this.loadAsset())) return;
      this.ready = true;
    },

    fail(result) {
      this.errors = errorsOf(result);
      this.failed = true;
    },

    /* Fills the form with the asset. False if it could not be loaded. */
    async loadAsset() {
      const result = await api("GET", `/api/assets/${assetId}`);
      if (!result.ok) {
        this.fail(result);
        return false;
      }
      const asset = result.data;
      for (const name of Object.keys(this.values)) this.values[name] = String(asset[name] ?? "");
      this.version = asset.version;
      return true;
    },

    async save() {
      if (this.saving) return;
      this.saving = true;
      const result = assetId
        ? await api("PUT", `/api/assets/${assetId}`, { ...this.values, version: this.version })
        : await api("POST", "/api/assets", this.values);
      if (result.ok) {
        // saving stays true: the button stays disabled while the table loads.
        this.$store.flash.next(`Asset ${result.data.serial_number} ${assetId ? "saved" : "added"}.`);
        location.href = "/";
        return;
      }
      this.saving = false;
      this.errors = errorsOf(result);
      this.conflict = Boolean(result.data?.conflict);
    },
  };
}
