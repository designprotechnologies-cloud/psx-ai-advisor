from pathlib import Path

p = Path("app.py")
lines = p.read_text(encoding="utf-8").splitlines()
patched = False
for i, ln in enumerate(lines):
    if "u_obj['username']" in ln or 'u_obj["username"]' in ln:
        indent = ln[: len(ln) - len(ln.lstrip())]
        lines[i] = f'{indent}if isinstance(u_obj, dict):\n{indent}    st.success(f"Logged in: **{{u_obj.get(\'username\', \'User\')}}** ({{u_obj.get(\'plan\', \'Standard\')}})")'
        patched = True
        print(f"Patched line {i + 1}")
        break

if patched:
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
else:
    print("Target line not found; printing lines 288-296:")
    for j in range(287, min(len(lines), 296)):
        print(f"{j + 1}: {lines[j]}")

for py_file in Path(".").rglob("*.py"):
    if py_file.name in {"fix_syntax.py", "upgrade_tabs.py", "add_scan_alerts.py", "debug_scan.py", "fix_working_tabs.py", "check_data_source.py", "debug_35.py", "patch_u_obj.py"}:
        continue
    src = py_file.read_text(encoding="utf-8", errors="ignore")
    if "def load_symbol_df" in src or "PSX_ALL_UNIVERSE =" in src:
        print("Found in:", py_file)
