from pathlib import Path

p = Path("app.py")
txt = p.read_text(encoding="utf-8")
old_line = 'st.success(f"Logged in: **{u_obj[\'username\']}** ({u_obj[\'plan\']}")'
new_line = 'if isinstance(u_obj, dict):\n        st.success(f"Logged in: **{u_obj.get(\'username\', \'User\')}** ({u_obj.get(\'plan\', \'Standard\')})")'
if old_line in txt:
    txt = txt.replace(old_line, new_line)
    p.write_text(txt, encoding="utf-8")
    print("Patched u_obj guard on app.py")

for py_file in Path(".").rglob("*.py"):
    if py_file.name in {"fix_syntax.py", "upgrade_tabs.py", "add_scan_alerts.py", "debug_scan.py", "fix_working_tabs.py", "check_data_source.py", "inspect_core.py"}:
        continue
    src = py_file.read_text(encoding="utf-8", errors="ignore")
    if "def load_symbol_df" in src or "PSX_ALL_UNIVERSE =" in src:
        print("Found in:", py_file)
