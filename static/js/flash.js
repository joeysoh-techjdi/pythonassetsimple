/* The messages at the top of the page: Alpine.store("flash"), or
 * $store.flash in the HTML (see base.html).
 *
 * show() adds one now. next() keeps one in sessionStorage for the next page,
 * for when a script moves to another page, which starts a new Alpine.
 */
export const flashStore = {
  messages: [],

  init() {
    // Alpine calls this when it starts: show what the last page left.
    const saved = sessionStorage.getItem("flash");
    if (saved) {
      sessionStorage.removeItem("flash");
      this.messages.push(JSON.parse(saved));
    }
  },

  show(message, kind = "success") {
    this.messages = [{ message, kind }];
  },

  next(message, kind = "success") {
    sessionStorage.setItem("flash", JSON.stringify({ message, kind }));
  },

  clear() {
    this.messages = [];
  },
};
