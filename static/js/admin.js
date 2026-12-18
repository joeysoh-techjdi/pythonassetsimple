/* Alpine components for the admin lists: categories, employees, locations. */
import { api, errorsOf, errorText } from "./api.js";

/* A list's table with its Add form (admin/list.html). label: "Employee". */
export function adminList(slug, label) {
  return {
    loaded: false,
    items: [],
    filter: "", // the Name filter box
    exact: false, // its exact toggle: the whole name, not part of it
    filtered: false, // true when the table on screen is filtered
    requests: 0, // counts the loads, so an answer to an older one is ignored
    name: "", // the Add form's field
    errors: {},
    saving: false, // true while an Add is on its way, so a double click sends one

    init() {
      this.load();
    },

    /* The list, filtered by the Name box. URLSearchParams encodes the text,
     * so a name with & or spaces reaches the API as typed. */
    async load() {
      const request = ++this.requests;
      const query = new URLSearchParams({ name: this.filter, exact: this.exact });
      const result = await api("GET", `/api/lists/${slug}?${query}`);
      if (request !== this.requests) return; // a newer load is on its way
      if (!result.ok) {
        this.$store.flash.show(errorText(result), "error");
        return;
      }
      this.items = result.data.items;
      this.filtered = Boolean(result.data.name); // the API's name is stripped
      this.loaded = true;
    },

    async add() {
      if (this.saving) return;
      this.saving = true;
      const result = await api("POST", `/api/lists/${slug}`, { name: this.name });
      this.saving = false;
      this.$store.flash.clear();
      if (!result.ok) {
        this.errors = errorsOf(result);
        return;
      }
      this.errors = {};
      this.name = "";
      this.$store.flash.show(`${label} '${result.data.name}' added.`);
      await this.load();
    },

    async remove(item) {
      if (!confirm(`Delete ${label.toLowerCase()} ${item.name}?`)) return;
      const result = await api("DELETE", `/api/lists/${slug}/${item.id}`);
      if (result.ok) this.$store.flash.show(`${label} '${item.name}' deleted.`);
      else this.$store.flash.show(errorText(result), "error");
      await this.load();
    },
  };
}

/* Rename one item (admin/form.html). */
export function renameForm(slug, itemId, label) {
  const url = `/api/lists/${slug}/${itemId}`;
  return {
    oldName: "",
    name: "",
    errors: {},
    ready: false, // false until the item has loaded
    failed: false, // the item does not exist, or it could not be loaded
    saving: false, // true while a save is on its way

    async init() {
      const result = await api("GET", url);
      if (!result.ok) {
        this.errors = errorsOf(result);
        this.failed = true;
        return;
      }
      this.oldName = this.name = result.data.name;
      this.ready = true;
    },

    async save() {
      if (this.saving) return;
      this.saving = true;
      const result = await api("PUT", url, { name: this.name });
      if (!result.ok) {
        this.saving = false;
        this.errors = errorsOf(result);
        return;
      }
      // saving stays true: the button stays disabled while the list loads.
      this.$store.flash.next(`${label} '${this.oldName}' renamed to '${result.data.name}'.`);
      location.href = `/admin/${slug}`;
    },
  };
}
