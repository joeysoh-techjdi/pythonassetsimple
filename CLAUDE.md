# CLAUDE.md

## Keep changes.md up to date

`changes.md` is a log of every change made to this project. It only grows. It
records each change with the changed code lines, why the change was made, and
how it works. After every code change (Python, JavaScript, templates, CSS,
tests or scripts), update `changes.md` in the same turn, before you finish.

### Which section a change goes in

The sections are commits. A change goes in the section of the commit that was
current just before the change was made: the commit `HEAD` points to.

1. Run `git log -1 --format="%h %s"` to get that commit's short hash and
   subject.
2. Find the section headed `## <short hash> <subject>`, with the subject
   written exactly as git gives it.
3. If the section exists, add the entry at its end. If it does not exist, add
   a new section at the end of the file. Sections stay in commit order, oldest
   first.

Changes that are not committed yet stay in the section of the commit before
them. When the user commits, the next change starts a new section for that
new commit.

### Adding or editing an entry

- Write one entry for each change that has its own purpose, not one for each
  file.
- If you change something again before it is committed, edit its entry so the
  entry describes the code as it is now. Do not add a second entry that
  contradicts the first one.
- Do not rewrite the sections of older commits, except to fix a mistake. If a
  later change undoes or alters an earlier one, add a new entry that says so,
  and name the earlier entry.
- A change only to docs (`README.md`, `mermaid.md`) needs a short entry
  without a diff. Do not log changes to `changes.md` itself.

### What an entry holds

````markdown
### <short title of the change>

**Files:** `path/one.py`, `path/two.js`

**Why:** the problem, or what the user asked for.

**How:** what changed, and how the code works now.

```diff
<the changed lines, from git diff, trimmed to the lines that matter>
```
````

- Take the code lines from `git diff`. Leave out lines that did not change
  and are not needed to understand the change, but keep the function or block
  name so the reader can find the code.
- The project is for learning Flask, SQLAlchemy, Pydantic and Alpine.js. In
  **Why** and **How**, explain the idea behind the change, not only which
  lines moved.
