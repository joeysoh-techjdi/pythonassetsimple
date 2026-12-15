/* Alpine components for the admin lists: categories, employees, locations. */
import { api, errorsOf, errorText } from "./api.js";

/* A list's table with its Add form (admin/list.html). label: "Employee". */
export function adminList(slug, label) {
  return {
    loaded: false,
    items: [],
    name: "", // the Add form's field
    errors: {},

    init() {
      this.load();
    },

    async load() {
      const result = await api("GET", `/api/lists/${slug}`);
      if (!result.ok) {
        this.$store.flash.show(errorText(result), "error");
        return;
      }
      this.items = result.data.items;
      this.loaded = true;
    },

    async add() {
      const result = await api("POST", `/api/lists/${slug}`, { name: this.name });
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
    missing: false,

    async init() {
      const result = await api("GET", url);
      if (!result.ok) {
        this.errors = errorsOf(result);
        this.missing = true;
        return;
      }
      this.oldName = this.name = result.data.name;
    },

    async save() {
      const result = await api("PUT", url, { name: this.name });
      if (!result.ok) {
        this.errors = errorsOf(result);
        return;
      }
      this.$store.flash.next(`${label} '${this.oldName}' renamed to '${result.data.name}'.`);
      location.href = `/admin/${slug}`;
    },
  };
}
